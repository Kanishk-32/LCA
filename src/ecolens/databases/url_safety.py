"""Validation and fetching for remote database archive URLs.

Both the upload route and the deployment-pack loader download archives from
operator-supplied addresses, so the https-only / public-IP rule lives here once
instead of being re-implemented (or forgotten) per call site.

:func:`download_public_archive` adds the two protections a bare ``urlopen``
lacks:

* **Redirects are followed by hand**, at most ``max_redirects`` hops, and every
  hop is re-validated. A public URL that 302s to ``http://127.0.0.1`` or to a
  private address is rejected instead of followed.
* **The validated IP is the IP connected to.** The hostname is resolved once,
  every address it resolves to is checked, and the TLS connection is pinned to
  the address that passed, so a DNS answer that changes between the check and
  the connect cannot smuggle the request to an internal host.
"""

from __future__ import annotations

import http.client
import ipaddress
import pathlib
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

_BLOCKED_HOSTS = frozenset({"localhost", "localhost.localdomain"})
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
DEFAULT_MAX_REDIRECTS = 3
USER_AGENT = "EcoLens-LCA/1.0"


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """True when an address must never be contacted by a user-supplied URL."""
    # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1, ::ffff:100.64.0.1)
    # and require global routability so CGNAT (100.64.0.0/10) is blocked on Python 3.9+.
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return (
        not ip_obj.is_global
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def resolve_public_ip(host: str, port: int = 443) -> str:
    """Resolve ``host`` and return one public address, or raise ValueError.

    Every address the name resolves to must be public: a host that answers with
    one public and one private address is refused rather than guessed at.
    """
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host '{host}': {exc}") from exc
    addresses: list[str] = []
    for info in infos:
        address = str(info[4][0])
        if _is_blocked_ip(ipaddress.ip_address(address)):
            raise ValueError("Refused connection to non-public IP address.")
        addresses.append(address)
    if not addresses:
        raise ValueError(f"Could not resolve host '{host}': no addresses returned.")
    return addresses[0]


def validate_public_https_url(url: str) -> urllib.parse.ParseResult:
    """Return the parsed URL, or raise ValueError when it is not a public https address."""
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Only valid https:// URLs are permitted for remote database downloads.")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS:
        raise ValueError("Localhost URLs are not permitted.")
    resolve_public_ip(host, parsed.port or 443)
    return parsed


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Surface 3xx responses as HTTPError instead of following them."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that dials a pre-validated IP but keeps the hostname's TLS identity."""

    def __init__(self, host: str, ip: str, port: int = 443, **kwargs: Any) -> None:
        super().__init__(host, port, **kwargs)
        self._pinned_ip = ip

    def connect(self) -> None:  # pragma: no cover - needs a real socket
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        if getattr(self, "_tunnel_host", None):
            self.sock = sock
            tunnel = getattr(self, "_tunnel", None)
            if callable(tunnel):
                tunnel()
        context = getattr(self, "_context", None) or ssl.create_default_context()
        self.sock = context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    """urllib handler that builds :class:`_PinnedHTTPSConnection` for a validated IP."""

    def __init__(self, ip: str) -> None:
        super().__init__()
        self._ip = ip

    def https_open(self, req):  # noqa: ANN001
        return self.do_open(self._make_connection, req, context=self._context)

    def _make_connection(self, host: str, **kwargs: Any):  # noqa: ANN001
        port = 443
        bare_host = host
        if host.startswith("[") and "]" in host:
            bracket_host, _, remainder = host[1:].partition("]")
            bare_host = bracket_host
            if remainder.startswith(":"):
                try:
                    port = int(remainder[1:])
                except ValueError:
                    port = 443
        elif ":" in host:
            bare_host, _, port_text = host.rpartition(":")
            try:
                port = int(port_text)
            except ValueError:
                bare_host, port = host, 443
        return _PinnedHTTPSConnection(bare_host, self._ip, port, **kwargs)


def _open_hop(url: str, *, timeout: float):
    """Open one already-validated https URL without following redirects."""
    parsed = urllib.parse.urlparse(url)
    ip = resolve_public_ip(parsed.hostname or "", parsed.port or 443)
    opener = urllib.request.build_opener(_PinnedHTTPSHandler(ip), _NoRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return opener.open(request, timeout=timeout)


def _redirect_target(error: urllib.error.HTTPError, current: str, hops: int, max_redirects: int) -> Optional[str]:
    """Return the next absolute https URL for a redirect, or None when it is not a redirect."""
    if error.code not in _REDIRECT_CODES:
        return None
    headers = error.headers
    location = headers.get("Location") if headers is not None else None
    if not location:
        raise ValueError(f"Remote server returned HTTP {error.code} without a Location header.") from error
    if hops > max_redirects:
        raise ValueError(f"Remote URL redirected more than {max_redirects} times.") from error
    target = urllib.parse.urljoin(current, location.strip())
    if urllib.parse.urlparse(target).scheme.lower() != "https":
        raise ValueError("Redirect target is not an https:// URL.") from error
    return target


class ArchiveDownload:
    """Result of a redirect-safe download: final URL, suggested filename, bytes."""

    def __init__(self, url: str, filename_hint: str, content: bytes) -> None:
        self.url = url
        self.filename_hint = filename_hint
        self.content = content


def _filename_hint(final_url: str, disposition: str) -> str:
    """Infer an archive filename from Content-Disposition or the final URL path."""
    if "filename=" in disposition:
        raw_value = disposition.split("filename=", 1)[-1].lstrip()
        if raw_value.startswith('"'):
            candidate = raw_value[1:].split('"', 1)[0]
        elif raw_value.startswith("'"):
            candidate = raw_value[1:].split("'", 1)[0]
        else:
            candidate = raw_value.split(";", 1)[0].strip()
        candidate = pathlib.PurePosixPath(candidate.replace("\\", "/")).name.strip()
        if candidate and candidate not in {".", ".."}:
            return candidate if candidate.lower().endswith(".zip") else f"{candidate}.zip"
    path = pathlib.Path(urllib.parse.urlparse(final_url).path)
    tail = path.name
    if tail and tail.lower() != "content":
        return tail if tail.lower().endswith(".zip") else f"{tail}.zip"
    parts = [p for p in path.parts if p not in {"/", "content"}]
    base = parts[-1] if parts else "downloaded_database"
    return base if base.lower().endswith(".zip") else f"{base}.zip"


def download_public_archive(
    url: str,
    *,
    max_bytes: int,
    timeout: float,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
) -> ArchiveDownload:
    """Download an archive from a public https URL, re-validating every redirect hop.

    Raises ValueError for an unsafe or oversized target and urllib errors for
    transport failures; callers map those onto HTTP responses.
    """
    current = (url or "").strip()
    hops = 0
    while True:
        validate_public_https_url(current)
        try:
            response = _open_hop(current, timeout=timeout)
        except urllib.error.HTTPError as exc:
            hops += 1
            target = _redirect_target(exc, current, hops, max_redirects)
            if target is None:
                raise
            current = target
            continue

        with response:
            disposition = (response.headers.get("Content-Disposition") or "") if response.headers else ""
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = response.read(256 * 1024)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    raise ValueError(
                        f"Remote archive exceeds the {max_bytes // (1024 * 1024)} MB download limit."
                    )
                chunks.append(buf)
        return ArchiveDownload(
            url=current,
            filename_hint=_filename_hint(current, disposition),
            content=b"".join(chunks),
        )


def read_public_archive_stream(
    url: str,
    *,
    timeout: float,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
) -> tuple[Any, str]:
    """Open a public https URL for streaming (used by the deployment-pack loader).

    Returns ``(response, final_url)``; the caller owns the response and must
    close it. Every hop is re-validated exactly as in
    :func:`download_public_archive`.
    """
    current = (url or "").strip()
    hops = 0
    while True:
        validate_public_https_url(current)
        try:
            return _open_hop(current, timeout=timeout), current
        except urllib.error.HTTPError as exc:
            hops += 1
            target = _redirect_target(exc, current, hops, max_redirects)
            if target is None:
                raise
            current = target
