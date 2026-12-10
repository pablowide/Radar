"""Protección SSRF y validación de URLs externas.

Toda URL que provenga de una fuente externa (resultado de búsqueda, enlace en una
página, etc.) pasa por `check_url` antes de descargarse: solo http/https, sin
credenciales embebidas, sin puertos raros y sin IPs privadas, loopback o link-local.
Los servicios locales propios (Ollama, SearXNG) usan su propio cliente y no pasan
por aquí.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    pass


ALLOWED_PORTS = {None, 80, 443, 8080, 8443}


def _is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
        or addr.is_reserved or addr.is_unspecified
    )


def check_url(url: str, resolve: bool = True) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL(f"esquema no permitido: {parts.scheme!r}")
    if parts.username or parts.password:
        raise UnsafeURL("credenciales embebidas en la URL")
    if not parts.hostname:
        raise UnsafeURL("URL sin host")
    if parts.port not in ALLOWED_PORTS:
        raise UnsafeURL(f"puerto no permitido: {parts.port}")
    host = parts.hostname
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".internal"):
        raise UnsafeURL("host local")
    try:
        ipaddress.ip_address(host)
        literal = True
    except ValueError:
        literal = False
    if literal and not _is_public_ip(host):
        raise UnsafeURL("IP no pública")
    if resolve and not literal:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            # Detrás de algunos proxies no hay DNS local: lo dejamos pasar y el
            # proxy/cliente fallará si el host no existe.
            return url
        for info in infos:
            ip = info[4][0]
            if not _is_public_ip(ip):
                raise UnsafeURL(f"{host} resuelve a una IP no pública ({ip})")
    return url
