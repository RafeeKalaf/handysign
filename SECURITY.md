# Security Policy

## Threat Model

HandySign is designed for **local, trusted networks** (such as your home Wi-Fi or a private Tailscale tailnet):

- **No cloud or telemetry:** All images stay directly between your phone browser and your computer.
- **On-demand server lifecycle:** The HTTP server only listens while the HandySign window or CLI process is open and stops immediately when you exit.
- **Session PIN & rate limiting:** Every session uses a random 4-digit PIN (or a custom validated PIN via `--pin`), compared with `secrets.compare_digest()`. Repeated invalid attempts from the same IP are rate-limited (`429 Too Many Requests`, 15 failures per 60 seconds).
- **Hardened HTTP & image handling:** Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, and a strict `Content-Security-Policy` on the signing page. Uploaded PNGs are checked for format, byte size (6 MB), and pixel count (25 MP) before decoding, and are written atomically.
- **Plain HTTP on LAN:** Traffic is **not** encrypted with TLS because self-signed certificates trigger phone camera/browser warnings on local IPs. Avoid running HandySign on public or untrusted Wi-Fi networks.

## Supported Versions

| Version | Supported |
| ------- | --------- |
| `1.0.x` | Yes       |

## Reporting a Vulnerability

If you discover a security issue, please report it privately via GitHub Security Advisories:

- Open a private draft at `https://github.com/RafeeKalaf/handysign/security/advisories/new`

Please include steps to reproduce, affected OS/Python version, and impact if known.
