"""Read-only checks for the public frontend, API and browser CORS configuration.

Run with Python 3.13; no application dependencies, credentials or database access
are required. This does not replace testing login, private uploads or workflows.
"""

import argparse
from html.parser import HTMLParser
from ipaddress import ip_address
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class CheckFailure(Exception):
    """An actionable message that contains no response bodies or credentials."""


def normalize_url(value: str, *, api: bool = False) -> str:
    """Accept public HTTPS URLs, with HTTP allowed only for local development."""
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port  # Validate malformed/out-of-range ports.
        if (
            not hostname or parsed.scheme not in {"http", "https"}
            or parsed.username is not None or parsed.password is not None
            or "?" in value or "#" in value
            or any(character.isspace() or ord(character) < 32 for character in value)
            or "\\" in value
        ):
            raise ValueError
        local = hostname.lower() == "localhost"
        try:
            local = local or ip_address(hostname).is_loopback
        except ValueError:
            pass
        if parsed.scheme == "http" and not local:
            raise ValueError
        path = parsed.path.rstrip("/")
        if path != ("/api" if api else ""):
            raise ValueError
        host = f"[{hostname.lower()}]" if ":" in hostname else hostname.lower()
        default_port = 443 if parsed.scheme == "https" else 80
        authority = host if port in (None, default_port) else f"{host}:{port}"
        return urlunsplit((parsed.scheme, authority, path, "", ""))
    except ValueError:
        suffix = " ending in /api" if api else " without a path"
        raise argparse.ArgumentTypeError(
            "Use an HTTPS URL" + suffix
            + "; HTTP is allowed for localhost only. Omit credentials, query strings and fragments."
        ) from None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Redirects can hide a wrong API URL or a hosting authentication page.
        return None


def fetch(url: str, *, timeout: float, method="GET", headers=None):
    request = Request(url, method=method, headers=headers or {})
    try:
        with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            if response.status != 200:
                raise CheckFailure(f"HTTP {response.status}; check the service and configured URL.")
            body = response.read(512 * 1024 + 1)
            if len(body) > 512 * 1024:
                raise CheckFailure("Unexpectedly large response; check the configured URL.")
            return {key.lower(): value for key, value in response.headers.items()}, body
    except HTTPError as exc:
        raise CheckFailure(f"HTTP {exc.code}; check the service URL, access settings and deployment logs.") from None
    except (URLError, TimeoutError, OSError):
        raise CheckFailure("Connection failed; check DNS, HTTPS certificates and service availability.") from None


def read_json(headers, body):
    if headers.get("content-type", "").split(";", 1)[0].strip() != "application/json":
        raise CheckFailure("Expected JSON, not a frontend fallback or hosting page; check the API base URL.")
    try:
        return json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise CheckFailure("Invalid JSON response; inspect API deployment logs.") from None


def require_cors(headers, origin):
    if headers.get("access-control-allow-origin") != origin:
        raise CheckFailure("Set backend CORS_ORIGINS to the exact frontend HTTPS origin and redeploy.")


class AppHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = False
        self.in_title = False
        self.title = ""

    def handle_starttag(self, tag, attrs):
        self.root |= tag == "div" and dict(attrs).get("id") == "root"
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def run_checks(frontend_url: str, api_url: str, *, timeout=15.0) -> bool:
    """Check only public GET/OPTIONS routes; print labels and safe diagnostics."""
    origin_headers = {"Origin": frontend_url}

    def health():
        headers, body = fetch(api_url + "/health", timeout=timeout, headers=origin_headers)
        if read_json(headers, body) != {"status": "ok"}:
            raise CheckFailure("API reports unhealthy; check PostgreSQL connectivity and deployment logs.")
        require_cors(headers, frontend_url)

    def categories():
        headers, body = fetch(api_url + "/categories", timeout=timeout, headers=origin_headers)
        data = read_json(headers, body)
        if not isinstance(data, list) or not data or not all(
            isinstance(item, dict)
            and isinstance(item.get("id"), str) and item["id"]
            and isinstance(item.get("name"), str) and item["name"].strip()
            and item.get("is_active") is True
            for item in data
        ):
            raise CheckFailure("Active category data is missing or invalid; verify Alembic migrations and category setup.")

    def frontend(path):
        headers, body = fetch(frontend_url + path, timeout=timeout)
        if headers.get("content-type", "").split(";", 1)[0].strip() != "text/html":
            raise CheckFailure("Expected the frontend HTML; check Vercel root directory and SPA rewrites.")
        page = AppHTML()
        page.feed(body.decode("utf-8", errors="replace"))
        if not page.root or "Second Serve" not in page.title:
            raise CheckFailure("Second Serve HTML was not found; check Vercel build output and access settings.")

    def preflight():
        headers, _ = fetch(api_url + "/auth/login", method="OPTIONS", timeout=timeout, headers={
            **origin_headers,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        require_cors(headers, frontend_url)
        methods = {part.strip().upper() for part in headers.get("access-control-allow-methods", "").split(",")}
        allowed = {part.strip().lower() for part in headers.get("access-control-allow-headers", "").split(",")}
        if "POST" not in methods or not {"authorization", "content-type"}.issubset(allowed):
            raise CheckFailure("CORS preflight must allow POST, Authorization and Content-Type.")

    passed = True
    for label, check in (
        ("API health and response CORS", health),
        ("Database category data", categories),
        ("Frontend home page", lambda: frontend("/")),
        ("Frontend /login direct route", lambda: frontend("/login")),
        ("Login CORS preflight", preflight),
    ):
        try:
            check()
            print(f"PASS {label}", flush=True)
        except CheckFailure as exc:
            passed = False
            print(f"FAIL {label}: {exc}", flush=True)
    return passed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend-url", required=True, type=normalize_url)
    parser.add_argument("--api-url", required=True, type=lambda value: normalize_url(value, api=True))
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds (1-60; default 15)")
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 60:
        parser.error("--timeout must be between 1 and 60 seconds")
    passed = run_checks(args.frontend_url, args.api_url, timeout=args.timeout)
    print("Public deployment checks passed." if passed else "Deployment checks failed; correct the reported settings and retry.")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
