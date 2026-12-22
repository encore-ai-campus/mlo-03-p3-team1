"""Shared verified HTTPS transport for indexing and read-only search."""
import json
import os
import ssl
from base64 import b64encode
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

def es_request():
    environment = ("ELASTICSEARCH_URL", "ELASTICSEARCH_USERNAME", "ELASTICSEARCH_PASSWORD")
    missing = [name for name in environment if not os.getenv(name)]
    if missing:
        raise ValueError("Missing settings: " + ", ".join(missing))
    url, username, password = (os.environ[name] for name in environment)
    endpoint = urlsplit(url)
    if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None
            or endpoint.query or endpoint.fragment):
        raise ValueError("ELASTICSEARCH_URL must be an HTTPS URL without credentials, query, or fragment")
    context = ssl.create_default_context(cafile=os.getenv("ELASTICSEARCH_CA_CERT") or None)
    authorization = b64encode(f"{username}:{password}".encode()).decode()
    def send(method, path, body=None):
        if isinstance(body, bytes):
            data, content_type = body, "application/x-ndjson"
        else:
            data = json.dumps(body).encode() if body is not None else None
            content_type = "application/json"
        headers = {"Authorization": f"Basic {authorization}", "Content-Type": content_type}
        connection = HTTPSConnection(endpoint.hostname, endpoint.port, context=context, timeout=10)
        try:
            connection.request(method, endpoint.path.rstrip("/") + path, body=data, headers=headers)
            with connection.getresponse() as response:
                if not 200 <= response.status < 300:
                    raise ValueError(f"Elasticsearch {method} {path}: HTTP {response.status}")
                return json.load(response)
        except (OSError, HTTPException) as error:
            raise ValueError(f"Elasticsearch {method} {path}: {type(error).__name__}") from None
        finally:
            connection.close()

    return send
