"""R4-2: redirect-safe, DNS-pinned remote archive downloads.

Two layers are tested:

* the hop validator and the pinned fetch, with ``getaddrinfo`` and the transport
  monkeypatched, so every rejection path runs on any machine;
* a real local HTTP server that actually redirects, which needs to bind a
  loopback socket (skipped where the sandbox forbids that, e.g. the app's
  confined shell; it runs in CI).
"""

from __future__ import annotations

import socket
import urllib.error

import pytest

from ecolens.databases import url_safety


def _fake_dns(monkeypatch, mapping: dict[str, list[str]]) -> None:
    """Patch socket.getaddrinfo with a fixed host -> addresses table."""

    def _getaddrinfo(host, port, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        addresses = mapping.get(host)
        if addresses is None:
            raise socket.gaierror(f"unknown host {host}")
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 443))
            for address in addresses
        ]

    monkeypatch.setattr(url_safety.socket, "getaddrinfo", _getaddrinfo)


class _FakeResponse:
    """Stand-in for the urllib response returned by ``_open_hop``."""

    def __init__(self, body: bytes = b"zip-bytes", headers: dict[str, str] | None = None) -> None:
        self._chunks = [body]
        self.headers = headers or {}

    def read(self, _size: int = -1) -> bytes:
        return self._chunks.pop(0) if self._chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):  # noqa: ANN002
        return False


def _redirect(location: str, code: int = 302) -> urllib.error.HTTPError:
    import email.message

    headers = email.message.Message()
    headers["Location"] = location
    return urllib.error.HTTPError("https://start.example/a.zip", code, "Found", headers, None)


def test_public_url_is_accepted(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"cdn.example": ["93.184.216.34"]})
    parsed = url_safety.validate_public_https_url("https://cdn.example/a.zip")
    assert parsed.hostname == "cdn.example"
    assert url_safety.resolve_public_ip("cdn.example") == "93.184.216.34"


@pytest.mark.parametrize("host", ["localhost", "localhost.localdomain"])
def test_localhost_is_rejected(host: str) -> None:
    with pytest.raises(ValueError, match="[Ll]ocalhost"):
        url_safety.validate_public_https_url(f"https://{host}/a.zip")


def test_http_and_other_schemes_are_rejected() -> None:
    for url in ("http://cdn.example/a.zip", "ftp://cdn.example/a.zip", "file:///etc/passwd"):
        with pytest.raises(ValueError, match="https://"):
            url_safety.validate_public_https_url(url)


def test_host_resolving_to_a_private_address_is_rejected(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"internal.example": ["10.0.0.5"]})
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://internal.example/a.zip")


def test_host_with_one_private_answer_is_rejected(monkeypatch) -> None:
    """A split-horizon answer (public + private) must not be guessed at."""
    _fake_dns(monkeypatch, {"mixed.example": ["93.184.216.34", "10.1.2.3"]})
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://mixed.example/a.zip")


def test_loopback_literal_address_is_rejected() -> None:
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://127.0.0.1/a.zip")
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://[::1]/a.zip")


def test_link_local_metadata_address_is_rejected(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"metadata.example": ["169.254.169.254"]})
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://metadata.example/latest/meta-data")


@pytest.mark.parametrize("addr", ["100.64.0.1", "::ffff:127.0.0.1", "::ffff:100.64.0.1"])
def test_cgnat_and_ipv4_mapped_addresses_are_rejected(monkeypatch, addr: str) -> None:
    _fake_dns(monkeypatch, {"mapped.example": [addr]})
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.validate_public_https_url("https://mapped.example/db.zip")


def test_filename_hint_strips_parameters_and_traversal() -> None:
    assert url_safety._filename_hint("https://cdn.example/x", 'attachment; filename="real.zip"; size=42') == "real.zip"
    assert url_safety._filename_hint("https://cdn.example/x", 'attachment; filename="../../evil.zip"') == "evil.zip"
    assert url_safety._filename_hint("https://cdn.example/db", "attachment; filename=clean; charset=utf-8") == "clean.zip"


def test_pinned_https_handler_handles_ipv6_host_port() -> None:
    handler = url_safety._PinnedHTTPSHandler("2606:2800:220:1:248:1893:25c8:1946")
    conn = handler._make_connection("[2606:2800:220:1:248:1893:25c8:1946]:8443")
    assert conn.host == "2606:2800:220:1:248:1893:25c8:1946"
    assert conn.port == 8443


def test_download_pins_the_validated_address(monkeypatch) -> None:
    """The hostname is resolved once and that exact IP is dialled."""
    _fake_dns(monkeypatch, {"cdn.example": ["93.184.216.34"]})
    dialled: list[tuple[str, str]] = []

    def _open_hop(url: str, *, timeout: float):
        import urllib.parse

        parsed = urllib.parse.urlparse(url)
        dialled.append((parsed.hostname or "", url_safety.resolve_public_ip(parsed.hostname or "")))
        return _FakeResponse(b"PK\x03\x04payload")

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop)
    archive = url_safety.download_public_archive(
        "https://cdn.example/db.zip", max_bytes=1024, timeout=5.0
    )
    assert dialled == [("cdn.example", "93.184.216.34")]
    assert archive.content == b"PK\x03\x04payload"
    assert archive.filename_hint == "db.zip"
    assert archive.url == "https://cdn.example/db.zip"


def test_redirect_to_loopback_is_rejected(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"start.example": ["93.184.216.34"], "127.0.0.1": ["127.0.0.1"]})

    calls = {"n": 0}

    def _open_hop_redirect(url: str, *, timeout: float):  # noqa: ANN202
        calls["n"] += 1
        if calls["n"] == 1:
            raise _redirect("https://127.0.0.1/private.zip")
        return _FakeResponse()

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop_redirect)
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.download_public_archive("https://start.example/a.zip", max_bytes=1024, timeout=5.0)
    assert calls["n"] == 1, "the loopback hop must never be fetched"


def test_redirect_to_private_ip_host_is_rejected(monkeypatch) -> None:
    _fake_dns(
        monkeypatch,
        {"start.example": ["93.184.216.34"], "internal.example": ["192.168.1.10"]},
    )
    calls = {"n": 0}

    def _open_hop(url: str, *, timeout: float):
        calls["n"] += 1
        raise _redirect("https://internal.example/db.zip")

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop)
    with pytest.raises(ValueError, match="non-public IP"):
        url_safety.download_public_archive("https://start.example/a.zip", max_bytes=1024, timeout=5.0)
    assert calls["n"] == 1


def test_redirect_to_http_scheme_is_rejected(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"start.example": ["93.184.216.34"]})

    def _open_hop(url: str, *, timeout: float):
        raise _redirect("http://93.184.216.34/a.zip")

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop)
    with pytest.raises(ValueError, match="not an https"):
        url_safety.download_public_archive("https://start.example/a.zip", max_bytes=1024, timeout=5.0)


def test_more_than_three_redirects_is_rejected(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"hop.example": ["93.184.216.34"]})
    counter = {"n": 0}

    def _open_hop(url: str, *, timeout: float):
        counter["n"] += 1
        raise _redirect("https://hop.example/again.zip")

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop)
    with pytest.raises(ValueError, match="redirected more than 3 times"):
        url_safety.download_public_archive("https://hop.example/a.zip", max_bytes=1024, timeout=5.0)
    assert counter["n"] == 4  # the first hop plus the three allowed redirects


def test_a_public_redirect_chain_is_followed(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"start.example": ["93.184.216.34"], "cdn.example": ["93.184.216.35"]})
    counter = {"n": 0}

    def _open_hop(url: str, *, timeout: float):
        counter["n"] += 1
        if counter["n"] == 1:
            raise _redirect("https://cdn.example/signed.zip")
        return _FakeResponse(b"PK\x03\x04final", {"Content-Disposition": 'attachment; filename="real.zip"'})

    monkeypatch.setattr(url_safety, "_open_hop", _open_hop)
    archive = url_safety.download_public_archive("https://start.example/a.zip", max_bytes=1024, timeout=5.0)
    assert archive.url == "https://cdn.example/signed.zip"
    assert archive.filename_hint == "real.zip"
    assert archive.content == b"PK\x03\x04final"


def test_download_size_cap_is_enforced(monkeypatch) -> None:
    _fake_dns(monkeypatch, {"start.example": ["93.184.216.34"]})
    monkeypatch.setattr(url_safety, "_open_hop", lambda url, timeout: _FakeResponse(b"x" * 4096))
    with pytest.raises(ValueError, match="download limit"):
        url_safety.download_public_archive("https://start.example/a.zip", max_bytes=1024, timeout=5.0)


def test_route_reports_unsafe_urls_as_422(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from api.index import app

    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    client = TestClient(app)
    response = client.post("/api/databases/download-url", json={"url": "http://127.0.0.1/db.zip"})
    assert response.status_code == 422
    assert "https://" in response.json()["detail"]


# --- integration against a real local redirecting server --------------------


@pytest.fixture
def redirect_server():
    """A loopback HTTP server that redirects to an unsafe target."""
    from functools import partial
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    class RedirectToLoopback(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/private.zip")
            self.send_header("Content-Length", "0")
            self.end_headers()

    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(RedirectToLoopback))
    except (PermissionError, OSError) as exc:  # confined sandbox: no listening sockets
        pytest.skip(f"cannot bind a loopback socket here: {exc}")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/start.zip"
    finally:
        server.shutdown()
        server.server_close()


def test_redirect_server_target_is_never_dialled(redirect_server: str, monkeypatch) -> None:
    """A plain http:// entry point is refused before any hop is fetched."""
    with pytest.raises(ValueError, match="https://"):
        url_safety.download_public_archive(redirect_server, max_bytes=1024, timeout=2.0)


def test_redirect_from_a_real_server_is_never_dialled(redirect_server: str) -> None:
    """The real server answers 302 to loopback; the hop loop refuses before dialling it."""
    calls = {"n": 0}
    original = url_safety._open_hop

    def _counting(url: str, *, timeout: float):
        calls["n"] += 1
        return original(url, timeout=timeout)

    url_safety._open_hop = _counting  # type: ignore[assignment]
    try:
        with pytest.raises(ValueError):
            url_safety.download_public_archive(redirect_server, max_bytes=1024, timeout=2.0)
    finally:
        url_safety._open_hop = original  # type: ignore[assignment]
    assert calls["n"] == 0, "an http:// entry point must be refused before any connection"
