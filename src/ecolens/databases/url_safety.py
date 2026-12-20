"""Validation for remote database archive URLs.

Both the upload route and the deployment-pack loader download archives from
operator-supplied addresses, so the https-only / public-IP rule lives here once
instead of being re-implemented (or forgotten) per call site.
"""

from __future__ import annotations

import ipaddress
import socket
import urllib.parse

_BLOCKED_HOSTS = frozenset({"localhost", "localhost.localdomain"})


def validate_public_https_url(url: str) -> urllib.parse.ParseResult:
    """Return the parsed URL, or raise ValueError when it is not a public https address."""
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Only valid https:// URLs are permitted for remote database downloads.")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS:
        raise ValueError("Localhost URLs are not permitted.")
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host '{host}': {exc}") from exc
    for info in infos:
        ip_obj = ipaddress.ip_address(info[4][0])
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError("Refused connection to non-public IP address.")
    return parsed
