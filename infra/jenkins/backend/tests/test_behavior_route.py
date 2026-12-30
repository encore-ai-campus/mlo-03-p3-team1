"""Collector routing adds one exact path and preserves every existing setting."""
import importlib.util
from pathlib import Path

import unittest
import io
import json
from unittest import mock

spec = importlib.util.spec_from_file_location("behavior_switch", Path(__file__).parents[1] / "switch_backend_traffic.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)

CONFIG = """frontend webserver
    acl is_user path /api/v1/user/auth/login
    use_backend user-server if is_user
    use_backend fastapi-server if is_api
backend user-server
    server User-01 192.168.0.127:8002 check
    server User-02 192.168.0.128:8002 check backup
"""


class BehaviorRouteTests(unittest.TestCase):
    def test_exact_path_and_idempotence(self):
        result = switch.ensure_behavior_route(CONFIG)
        inserted = "    acl is_user path /api/v1/user/auth/behavior\n    acl is_user path /api/v1/user/auth/delivery-addresses\n"
        self.assertEqual(result.replace(inserted, ""), CONFIG)
        self.assertLess(result.index(inserted), result.index("use_backend user-server"))
        self.assertEqual(switch.ensure_behavior_route(result), result)

    def test_unexpected_routing_is_rejected(self):
        for text in [CONFIG.replace("use_backend user-server", "use_backend wrong"),
                     CONFIG.replace("use_backend fastapi-server if is_api", "default_backend fastapi-server"),
                     CONFIG + "    acl wrong path /api/v1/user/auth/behavior\n"]:
            with self.subTest(text=text), self.assertRaises(switch.SwitchError):
                switch.ensure_behavior_route(text)

    def test_non_user_service_cannot_route_collector(self):
        with self.assertRaises(switch.SwitchError):
            switch.parse_args(["--service", "product", "--backend", "product-server", "--port", "8003",
                               "--action", "ensure-behavior-route"])

    def test_both_servers_must_expose_collector(self):
        args, service = switch.parse_args(["--service", "user", "--backend", "user-server", "--port", "8002",
                                          "--action", "ensure-behavior-route"])
        _, servers, active = switch.parse_servers(CONFIG, service)
        def response(url, **kwargs):
            return io.StringIO(json.dumps({"paths": {"/api/v1/user/auth/behavior": {"post": {}},
                                                      "/api/v1/user/auth/delivery-addresses": {"get": {}}}}))
        with mock.patch.object(switch, "require_same_version"), mock.patch.object(switch.urllib.request, "urlopen", side_effect=response) as opener:
            result = switch.plan(args, service, servers, active, {"User-01": "UP", "User-02": "UP"})
            self.assertEqual(result, {"192.168.0.127": "active", "192.168.0.128": "backup"})
            self.assertEqual(opener.call_count, 2)
        with mock.patch.object(switch, "require_same_version"), mock.patch.object(switch.urllib.request, "urlopen", return_value=io.StringIO('{"paths": {}}')):
            with self.assertRaises(switch.SwitchError):
                switch.plan(args, service, servers, active, {"User-01": "UP", "User-02": "UP"})
