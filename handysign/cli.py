"""Command-line interface for HandySign."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

from handysign import __version__
from handysign.clipboard import copy_image_to_clipboard
from handysign.config import load_config
from handysign.image_ops import SaveResult, make_qr_terminal
from handysign.network import discover_network_options
from handysign.server import SignatureServer, validate_pin


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="handysign",
        description="Sign on your phone over local Wi-Fi and save cropped transparent PNGs.",
        epilog=(
            "Examples:\n"
            "  handysign                               Open the desktop app\n"
            "  handysign --dir .                       Open the GUI saving to current folder\n"
            "  handysign --headless --dir . --once     Terminal mode with QR code, save once\n"
            "  handysign --headless -f sig.png         Always overwrite sig.png\n"
            "  handysign --headless --once --stdout    Print only the saved file path"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run in the terminal with a QR code instead of opening the desktop window",
    )
    parser.add_argument(
        "-d",
        "--dir",
        type=Path,
        default=None,
        help="Output directory for saved PNG files",
    )
    parser.add_argument(
        "-f",
        "--filename",
        type=str,
        default=None,
        help="Save to a fixed filename (for example signature.png)",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=None,
        help="Preferred starting port (default: 8765)",
    )
    parser.add_argument(
        "--pin",
        type=str,
        default=None,
        help="Use a custom PIN (4-32 chars: letters, digits, '-' or '_')",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Stop after saving the first signature",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Print only the saved PNG path to stdout in headless mode (status goes to stderr)",
    )
    parser.add_argument(
        "--no-clipboard",
        action="store_true",
        help="Do not copy saved PNGs to the clipboard",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show full tracebacks on unexpected errors",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _run_headless(args: argparse.Namespace) -> int:
    cfg = load_config()
    output_dir = (args.dir or Path(cfg.output_dir)).resolve()
    filename_mode = "fixed" if args.filename else cfg.filename_mode
    fixed_filename = args.filename or cfg.fixed_filename
    preferred_port = args.port if args.port is not None else cfg.preferred_port
    copy_clip = (not args.no_clipboard) and cfg.copy_to_clipboard
    status_stream = sys.stderr if args.stdout else sys.stdout

    done = threading.Event()

    def on_saved(result: SaveResult) -> None:
        clip_ok = True
        clip_msg = ""
        if copy_clip:
            clip_ok, clip_msg = copy_image_to_clipboard(result.path)

        if args.stdout:
            print(str(result.path), file=sys.stdout, flush=True)
            if copy_clip and not clip_ok:
                print(f"Clipboard warning: {clip_msg}", file=sys.stderr, flush=True)
        else:
            line = f"Saved: {result.path} ({result.width}x{result.height} px)"
            if copy_clip:
                line += f" | clipboard: {'ok' if clip_ok else clip_msg}"
            print(line, flush=True)

        if args.once:
            done.set()

    def on_error(msg: str) -> None:
        print(f"Error: {msg}", file=sys.stderr, flush=True)

    server = SignatureServer(
        output_dir=output_dir,
        filename_mode=filename_mode,
        fixed_filename=fixed_filename,
        preferred_port=preferred_port,
        pin=args.pin,
        on_saved=on_saved,
        on_error=on_error,
    )

    try:
        port = server.start()
    except OSError as exc:
        print(
            f"Error: could not bind server port ({exc}). "
            "Try passing a different port with --port 8790.",
            file=sys.stderr,
        )
        return 1

    networks = discover_network_options()
    primary_url = server.url_for(networks[0].ip)

    print(f"HandySign {__version__} listening on port {port}", file=status_stream, flush=True)
    print(f"Output directory: {output_dir}", file=status_stream, flush=True)
    print("", file=status_stream, flush=True)
    for opt in networks:
        print(f"  {opt.label}: {server.url_for(opt.ip)}", file=status_stream, flush=True)
    print("", file=status_stream, flush=True)
    print(make_qr_terminal(primary_url), end="", file=status_stream, flush=True)
    print("Press Ctrl+C to stop.", file=status_stream, flush=True)

    try:
        while not done.is_set():
            done.wait(timeout=0.3)
    except KeyboardInterrupt:
        print("\nStopped.", file=status_stream, flush=True)
    finally:
        server.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.port is not None and not (1 <= args.port <= 65535):
        print(
            f"Error: invalid port {args.port}. Choose a value between 1 and 65535.",
            file=sys.stderr,
        )
        return 2

    if args.pin is not None:
        try:
            args.pin = validate_pin(args.pin)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    try:
        if args.headless:
            return _run_headless(args)

        from handysign.gui import run_gui

        cfg = load_config()
        return run_gui(
            config=cfg,
            override_dir=args.dir,
            override_filename=args.filename,
            override_port=args.port,
            override_no_clipboard=args.no_clipboard,
            override_once=args.once,
            pin=args.pin,
        )
    except Exception as exc:
        if args.debug:
            raise
        print(f"Error: {exc} (re-run with --debug for traceback)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
