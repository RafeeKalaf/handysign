"""Local network interface discovery and port selection."""

from __future__ import annotations

import ipaddress
import socket
import subprocess
import sys
from dataclasses import dataclass

_SKIP_IFACE_PREFIXES = ("lo", "docker", "br-", "veth", "virbr")
_TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")


@dataclass(frozen=True)
class NetworkOption:
    label: str
    ip: str
    priority: int  # Lower comes first in the selector.


def _is_usable_ipv4(ip_str: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return False
    return not (addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast)


def _classify_ip(ip_str: str, iface: str = "") -> NetworkOption:
    addr = ipaddress.IPv4Address(ip_str)
    if iface.startswith("tailscale") or addr in _TAILSCALE_NET:
        return NetworkOption(label=f"Tailscale ({ip_str})", ip=ip_str, priority=2)
    return NetworkOption(label=f"Wi-Fi / LAN ({ip_str})", ip=ip_str, priority=1)


def parse_ip_brief_output(output: str) -> list[NetworkOption]:
    """Parse output of `ip -4 -brief addr show`."""
    options: list[NetworkOption] = []
    seen: set[str] = set()
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        iface = parts[0]
        if iface.startswith(_SKIP_IFACE_PREFIXES):
            continue
        for token in parts[2:]:
            ip_str = token.split("/", 1)[0]
            if ip_str in seen or not _is_usable_ipv4(ip_str):
                continue
            seen.add(ip_str)
            options.append(_classify_ip(ip_str, iface))
    options.sort(key=lambda o: (o.priority, o.ip))
    return options


def _discover_via_sockets() -> list[NetworkOption]:
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            primary = s.getsockname()[0]
            if _is_usable_ipv4(primary):
                ips.append(primary)
    except OSError:
        pass

    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for info in infos:
            ip_str = str(info[4][0])
            if ip_str not in ips and _is_usable_ipv4(ip_str):
                ips.append(ip_str)
    except OSError:
        pass

    options = [_classify_ip(ip_str) for ip_str in ips]
    options.sort(key=lambda o: (o.priority, o.ip))
    return options


def discover_network_options() -> list[NetworkOption]:
    """Return usable local IPv4 addresses sorted with LAN/Wi-Fi before Tailscale."""
    options: list[NetworkOption] = []
    if sys.platform.startswith("linux"):
        try:
            output = subprocess.check_output(
                ["ip", "-4", "-brief", "addr", "show"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            options = parse_ip_brief_output(output)
        except (OSError, subprocess.SubprocessError):
            options = []

    if not options:
        options = _discover_via_sockets()

    if not options:
        options = [NetworkOption(label="Localhost (127.0.0.1)", ip="127.0.0.1", priority=9)]
    return options


def find_available_port(preferred: int = 8765, max_tries: int = 25) -> int:
    """Find a free TCP port starting at `preferred`, falling back to an ephemeral port."""
    for port in range(preferred, preferred + max_tries):
        if port > 65535:
            break
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("0.0.0.0", 0))
        return int(s.getsockname()[1])
