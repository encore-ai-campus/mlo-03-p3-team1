"""Regression: another deployment can legitimately hold the lock beyond 120s."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / 'switch_backend_traffic.py'


@unittest.skipUnless(sys.platform.startswith('linux'), 'fcntl requires Linux')
class LockWaitTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('switch_lock_test', SCRIPT)
        self.sw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.sw)

    def test_frontend_sized_wait_does_not_fail_after_120_seconds(self):
        handle = mock.Mock()
        with mock.patch('builtins.open', return_value=handle), \
             mock.patch.object(self.sw.fcntl, 'flock', side_effect=[BlockingIOError(), BlockingIOError(), None]), \
             mock.patch.object(self.sw.time, 'time', side_effect=[0, 121, 181]), \
             mock.patch.object(self.sw.time, 'sleep'):
            self.assertIs(self.sw.acquire_lock(), handle)

    def test_actual_lock_deadline_still_stops(self):
        with mock.patch('builtins.open', return_value=mock.Mock()), \
             mock.patch.object(self.sw.fcntl, 'flock', side_effect=BlockingIOError()), \
             mock.patch.object(self.sw.time, 'time', side_effect=[0, 301]), \
             mock.patch.object(self.sw.time, 'sleep'):
            with self.assertRaisesRegex(self.sw.SwitchError, '다른 백엔드 전환'):
                self.sw.acquire_lock()
