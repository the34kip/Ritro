"""SSRF guard for outbound server-side fetches (release 120).

Every remote URL the API fetches for import, crawling or image mirroring goes through this
module first: only http/https, a public hostname that resolves only to public addresses
(no private, loopback, link-local, metadata, multicast or reserved IPs), and redirects are
re-checked before they are followed. Stdlib only (socket, ipaddress, urllib).
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_NAMES = {"localhost", "localhost.localdomain", "metadata", "metadata.google.internal"}


class BlockedUrlError(ValueError):
    """The URL points at a scheme or host we refuse to fetch."""


def is_blocked_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(str(value).strip().strip("[]"))
    except ValueError:
        return True
    return bool(
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_unspecified or ip.is_reserved or not ip.is_global
    )


def host_is_public(host: str) -> bool:
    """True only when the hostname is public and every resolved address is public."""
    name = (host or "").strip().strip("[]").lower().rstrip(".")
    if not name:
        return False
    if name in _BLOCKED_NAMES or name.endswith(".localhost") or name.endswith(".local") or name.endswith(".internal"):
        return False
    try:
        ipaddress.ip_address(name)
    except ValueError:
        pass
    else:
        return not is_blocked_ip(name)
    try:
        infos = socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    addresses = {str(item[4][0]) for item in infos if item and len(item) > 4 and item[4]}
    if not addresses:
        return False
    return all(not is_blocked_ip(address) for address in addresses)


def validate_public_url(url: str) -> str:
    """Return the url when it is http/https on a public host, else raise BlockedUrlError."""
    raw = str(url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise BlockedUrlError("scheme")
    if not parts.hostname:
        raise BlockedUrlError("host")
    if parts.username or parts.password:
        raise BlockedUrlError("credentials")
    if not host_is_public(parts.hostname):
        raise BlockedUrlError("host")
    return raw


class _GuardedRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_public(request: Request | str, *, timeout: float = 10):
    """Open a URL through urllib with the public-host check on the target and every redirect."""
    target = request.full_url if isinstance(request, Request) else str(request)
    validate_public_url(target)
    opener = build_opener(_GuardedRedirectHandler())
    return opener.open(request, timeout=timeout)
