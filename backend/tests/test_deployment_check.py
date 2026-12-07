"""Exercise deployment checks with an isolated server, never the configured DB."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread

import pytest

from scripts import check_deployment as checker


HTML = b'<html><head><title>Second Serve</title></head><body><div id="root"></div></body></html>'


@pytest.fixture
def deployment():
    routes = {}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self):
            requests.append((self.command, self.path, dict(self.headers)))
            status, headers, body = routes[self.command, self.path]
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        do_GET = respond
        do_OPTIONS = respond

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    origin = f"http://127.0.0.1:{server.server_port}"
    cors = {"Access-Control-Allow-Origin": origin, "Content-Type": "application/json"}
    routes.update({
        ("GET", "/api/health"): (200, cors.copy(), b'{"status":"ok"}'),
        ("GET", "/api/categories"): (200, cors.copy(), json.dumps([
            {"id": "category-id", "name": "Cooked meals", "is_active": True},
        ]).encode()),
        ("GET", "/"): (200, {"Content-Type": "text/html; charset=utf-8"}, HTML),
        ("GET", "/login"): (200, {"Content-Type": "text/html"}, HTML),
        ("OPTIONS", "/api/auth/login"): (200, {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type",
        }, b"OK"),
    })
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield origin, routes, requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_healthy_deployment_only_uses_public_read_routes(deployment, capsys):
    origin, _, requests = deployment
    assert checker.main(["--frontend-url", origin + "/", "--api-url", origin + "/api/"]) == 0
    assert capsys.readouterr().out.count("PASS ") == 5
    assert {method for method, _, _ in requests} == {"GET", "OPTIONS"}
    assert requests[-1][2]["Access-Control-Request-Headers"] == "authorization,content-type"
    assert all("Authorization" not in headers for _, _, headers in requests)


@pytest.mark.parametrize("route,status,headers,body,expected", [
    (("GET", "/api/health"), 200, {"Content-Type": "text/html"}, HTML, "Expected JSON"),
    (("GET", "/api/health"), 200, {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}, b'{"status":"ok"}', "CORS_ORIGINS"),
    (("GET", "/api/health"), 503, {}, b"secret database credentials", "HTTP 503"),
    (("GET", "/api/categories"), 200, {"Content-Type": "application/json"}, b"[]", "category data is missing"),
    (("GET", "/api/categories"), 200, {"Content-Type": "application/json"}, b"invalid secret content", "Invalid JSON"),
    (("GET", "/login"), 200, {"Content-Type": "text/html"}, b"<title>Hosting Login</title>", "Second Serve HTML was not found"),
    (("GET", "/login"), 302, {"Location": "/"}, b"", "HTTP 302"),
])
def test_misconfigured_deployments_fail_without_printing_bodies(deployment, capsys, route, status, headers, body, expected):
    origin, routes, _ = deployment
    routes[route] = status, headers, body
    assert checker.main(["--frontend-url", origin, "--api-url", origin + "/api"]) == 1
    output = capsys.readouterr().out
    assert expected in output
    assert "secret" not in output


def test_preflight_checks_authorized_headers_and_exact_origin(deployment, capsys):
    origin, routes, _ = deployment
    preflight = routes["OPTIONS", "/api/auth/login"][1]
    preflight["Access-Control-Allow-Headers"] = "Content-Type"
    assert not checker.run_checks(origin, origin + "/api")
    assert "must allow POST, Authorization and Content-Type" in capsys.readouterr().out
    preflight["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    preflight["Access-Control-Allow-Origin"] = "https://wrong.example"
    assert not checker.run_checks(origin, origin + "/api")
    assert "CORS_ORIGINS" in capsys.readouterr().out


@pytest.mark.parametrize("url,api", [
    ("https://user:password@example.org", False),
    ("https://example.org?token=private", False),
    ("https://example.org/#private", False),
    ("http://example.org", False),
    ("https://example.org/login", False),
    ("https://example.org", True),
    ("https://example.org:invalid/api", True),
    ("https://example.org/\n", False),
])
def test_invalid_urls_are_rejected_without_echoing_inputs(url, api):
    with pytest.raises(argparse.ArgumentTypeError) as error:
        checker.normalize_url(url, api=api)
    assert url not in str(error.value)
    assert "password" not in str(error.value)
    assert "private" not in str(error.value)


def test_local_ipv6_and_https_default_ports_normalize():
    assert checker.normalize_url("http://[::1]:8000/api/", api=True) == "http://[::1]:8000/api"
    assert checker.normalize_url("https://EXAMPLE.org:443/") == "https://example.org"
