from __future__ import annotations

import socket

from handysign.network import find_available_port, parse_ip_brief_output


def test_parse_ip_brief_filters_and_prioritizes_lan() -> None:
    sample = "\n".join(
        [
            "lo               UNKNOWN        127.0.0.1/8",
            "tailscale0       UNKNOWN        100.64.10.2/32",
            "docker0          DOWN           172.17.0.1/16",
            "br-abc123        UP             172.18.0.1/16",
            "veth987          UP             172.19.0.1/16",
            "wlan0            UP             192.0.2.45/24",
            "eth0             UP             169.254.1.9/16",
        ]
    )
    opts = parse_ip_brief_output(sample)
    assert [o.ip for o in opts] == ["192.0.2.45", "100.64.10.2"]
    assert opts[0].label.startswith("Wi-Fi / LAN")
    assert opts[1].label.startswith("Tailscale")


def test_find_available_port_skips_occupied_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("0.0.0.0", 0))
        occupied = sock.getsockname()[1]
        chosen = find_available_port(preferred=occupied, max_tries=5)
        assert chosen != occupied
