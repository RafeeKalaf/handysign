"""Desktop GUI built with Tkinter."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, ttk

from handysign.clipboard import copy_image_to_clipboard
from handysign.config import AppConfig, load_config, save_config
from handysign.image_ops import (
    SaveResult,
    make_preview_png_base64,
    make_qr_png_base64,
    sanitize_filename,
)
from handysign.network import NetworkOption, discover_network_options
from handysign.server import SignatureServer


def _open_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(
            ["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )


def _resolve_assets_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass_assets = Path(sys._MEIPASS) / "handysign" / "assets"
        if meipass_assets.is_dir():
            return meipass_assets
    return Path(__file__).resolve().parent / "assets"


def _load_window_icon(root: tk.Tk) -> None:
    assets_dir = _resolve_assets_dir()
    try:
        if sys.platform == "win32" and (assets_dir / "icon.ico").is_file():
            root.iconbitmap(default=str(assets_dir / "icon.ico"))
        elif (assets_dir / "icon.png").is_file():
            icon_img = tk.PhotoImage(file=str(assets_dir / "icon.png"))
            root.iconphoto(True, icon_img)
            root._handysign_icon = icon_img  # type: ignore[attr-defined]
    except tk.TclError:
        pass


class HandySignApp:
    def __init__(
        self,
        root: tk.Tk,
        config: AppConfig,
        override_dir: Path | None = None,
        override_filename: str | None = None,
        override_port: int | None = None,
        override_no_clipboard: bool = False,
        override_once: bool = False,
        pin: str | None = None,
    ) -> None:
        self.root = root
        # Keep the loaded config separate so one-off CLI overrides never overwrite config.json.
        self._persisted_config = replace(config)
        self.config = replace(config)
        if override_dir is not None:
            self.config.output_dir = str(override_dir.resolve())
        if override_filename is not None:
            self.config.filename_mode = "fixed"
            self.config.fixed_filename = sanitize_filename(override_filename)
        if override_port is not None:
            self.config.preferred_port = override_port
        if override_no_clipboard:
            self.config.copy_to_clipboard = False
        if override_once:
            self.config.auto_stop_after_save = True

        self.root.title("HandySign")
        self.root.resizable(False, False)
        _load_window_icon(self.root)

        self.networks: list[NetworkOption] = discover_network_options()
        self._qr_image: tk.PhotoImage | None = None
        self._preview_image: tk.PhotoImage | None = None
        self._last_saved_path: Path | None = None
        self._closed = False

        self.server = SignatureServer(
            output_dir=Path(self.config.output_dir),
            filename_mode=self.config.filename_mode,
            fixed_filename=self.config.fixed_filename,
            preferred_port=self.config.preferred_port,
            pin=pin,
            on_saved=lambda res: self._schedule(self._on_saved, res),
            on_error=lambda msg: self._schedule(self._set_feedback, msg, True),
        )

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.start_server()

    def _schedule(self, func, *args) -> None:
        if not self._closed:
            try:
                self.root.after(0, func, *args)
            except tk.TclError:
                pass

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)

        # Header
        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="HandySign", font=("TkDefaultFont", 14, "bold")).pack(side="left")
        self.status_var = tk.StringVar(value="Starting...")
        self.status_lbl = ttk.Label(header, textvariable=self.status_var, foreground="#15803d")
        self.status_lbl.pack(side="right")

        # QR and URL section
        qr_frame = ttk.LabelFrame(main, text="Scan with your phone", padding=10)
        qr_frame.pack(fill="x")

        qr_box = tk.Frame(qr_frame, bg="#ffffff", bd=1, relief="solid")
        qr_box.pack(pady=(0, 8))
        self.qr_label = tk.Label(qr_box, bg="#ffffff", width=220, height=220)
        self.qr_label.pack(padx=6, pady=6)

        net_row = ttk.Frame(qr_frame)
        net_row.pack(fill="x", pady=(0, 6))
        ttk.Label(net_row, text="Network:").pack(side="left", padx=(0, 6))
        self.net_var = tk.StringVar(value=self.networks[0].label)
        self.net_combo = ttk.Combobox(
            net_row,
            textvariable=self.net_var,
            values=[n.label for n in self.networks],
            state="readonly",
        )
        self.net_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.net_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_qr())
        ttk.Button(net_row, text="Refresh", command=self._refresh_networks).pack(side="right")

        url_row = ttk.Frame(qr_frame)
        url_row.pack(fill="x")
        self.url_var = tk.StringVar(value="")
        url_entry = ttk.Entry(url_row, textvariable=self.url_var, state="readonly")
        url_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(url_row, text="Copy URL", command=self._copy_url).pack(side="right")

        # Output options
        opts = ttk.LabelFrame(main, text="Output", padding=10)
        opts.pack(fill="x", pady=(10, 0))

        dir_row = ttk.Frame(opts)
        dir_row.pack(fill="x", pady=(0, 8))
        self.dir_var = tk.StringVar(value=self.config.output_dir)
        ttk.Entry(dir_row, textvariable=self.dir_var, state="readonly").pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(dir_row, text="Browse...", command=self._choose_dir).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(dir_row, text="Open", command=self._open_dir).pack(side="left")

        mode_row = ttk.Frame(opts)
        mode_row.pack(fill="x", pady=(0, 6))
        ttk.Label(mode_row, text="Filename:").pack(side="left", padx=(0, 8))
        self.mode_var = tk.StringVar(value=self.config.filename_mode)
        ttk.Radiobutton(
            mode_row,
            text="Timestamp",
            variable=self.mode_var,
            value="timestamp",
            command=lambda: self._apply_options(persist_field="mode"),
        ).pack(side="left", padx=(0, 10))
        ttk.Radiobutton(
            mode_row,
            text="Fixed:",
            variable=self.mode_var,
            value="fixed",
            command=lambda: self._apply_options(persist_field="mode"),
        ).pack(side="left", padx=(0, 4))
        self.fixed_name_var = tk.StringVar(value=self.config.fixed_filename)
        self.fixed_name_entry = ttk.Entry(mode_row, textvariable=self.fixed_name_var, width=18)
        self.fixed_name_entry.pack(side="left", fill="x", expand=True)
        self.fixed_name_entry.bind("<Return>", lambda _e: self._commit_fixed_filename())
        self.fixed_name_entry.bind("<FocusOut>", lambda _e: self._commit_fixed_filename())
        self._sync_fixed_entry_state()

        self.clipboard_var = tk.BooleanVar(value=self.config.copy_to_clipboard)
        ttk.Checkbutton(
            opts,
            text="Copy PNG to clipboard after saving",
            variable=self.clipboard_var,
            command=lambda: self._apply_options(persist_field="clipboard"),
        ).pack(anchor="w")

        self.autostop_var = tk.BooleanVar(value=self.config.auto_stop_after_save)
        ttk.Checkbutton(
            opts,
            text="Stop server after saving one signature",
            variable=self.autostop_var,
            command=lambda: self._apply_options(persist_field="autostop"),
        ).pack(anchor="w")

        # Preview
        preview = ttk.LabelFrame(main, text="Last signature", padding=10)
        preview.pack(fill="x", pady=(10, 0))

        pv_box = tk.Frame(preview, bg="#ffffff", bd=1, relief="solid", height=110)
        pv_box.pack(fill="x")
        pv_box.pack_propagate(False)
        self.preview_label = tk.Label(
            pv_box,
            text="Waiting for signature...",
            bg="#ffffff",
            fg="#64748b",
        )
        self.preview_label.pack(fill="both", expand=True)

        fb_row = ttk.Frame(preview)
        fb_row.pack(fill="x", pady=(6, 0))
        self.feedback_var = tk.StringVar(value="")
        self.feedback_lbl = ttk.Label(fb_row, textvariable=self.feedback_var, wraplength=320)
        self.feedback_lbl.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.copy_png_btn = ttk.Button(
            fb_row,
            text="Copy PNG",
            command=self._copy_last_png,
            state="disabled",
        )
        self.copy_png_btn.pack(side="right")

        # Controls
        btn_row = ttk.Frame(main)
        btn_row.pack(fill="x", pady=(12, 0))
        self.toggle_btn = ttk.Button(btn_row, text="Stop Server", command=self._toggle_server)
        self.toggle_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.pin_btn = ttk.Button(btn_row, text="New PIN", command=self._new_pin)
        self.pin_btn.pack(side="right", fill="x", expand=True)

    def _sync_fixed_entry_state(self) -> None:
        state = "normal" if self.mode_var.get() == "fixed" else "disabled"
        self.fixed_name_entry.config(state=state)

    def _selected_ip(self) -> str:
        label = self.net_var.get()
        for opt in self.networks:
            if opt.label == label:
                return opt.ip
        return self.networks[0].ip

    def _refresh_networks(self) -> None:
        previous_ip = self._selected_ip()
        self.networks = discover_network_options()
        self.net_combo["values"] = [n.label for n in self.networks]
        chosen = next((n for n in self.networks if n.ip == previous_ip), self.networks[0])
        self.net_var.set(chosen.label)
        self._refresh_qr()
        self._set_feedback("Network interfaces refreshed.", is_error=False)

    def _refresh_qr(self) -> None:
        if not self.server.is_running:
            self.url_var.set("")
            self.qr_label.config(image="", text="Server stopped", width=28, height=13)
            self._qr_image = None
            return

        url = self.server.url_for(self._selected_ip())
        self.url_var.set(url)
        qr_b64 = make_qr_png_base64(url, scale=6, border=2)
        img = tk.PhotoImage(data=qr_b64)
        self._qr_image = img
        self.qr_label.config(image=img, text="", width=img.width(), height=img.height())

    def start_server(self) -> None:
        try:
            port = self.server.start()
        except OSError as exc:
            self.status_var.set("Error")
            self.status_lbl.config(foreground="#b91c1c")
            self._set_feedback(f"Could not start server: {exc}", is_error=True)
            return

        self.status_var.set(f"Running (port {port})")
        self.status_lbl.config(foreground="#15803d")
        self.toggle_btn.config(text="Stop Server")
        self.pin_btn.config(state="normal")
        self._refresh_qr()

    def stop_server(self) -> None:
        self.server.stop()
        self.status_var.set("Stopped")
        self.status_lbl.config(foreground="#64748b")
        self.toggle_btn.config(text="Start Server")
        self.pin_btn.config(state="disabled")
        self._refresh_qr()

    def _toggle_server(self) -> None:
        if self.server.is_running:
            self.stop_server()
        else:
            self.start_server()

    def _new_pin(self) -> None:
        self.server.regenerate_pin()
        self._refresh_qr()
        self._set_feedback("Generated a new PIN and QR code.", is_error=False)

    def _copy_url(self) -> None:
        url = self.url_var.get()
        if not url:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(url)
        self.root.update_idletasks()
        self._set_feedback("URL copied to clipboard.", is_error=False)

    def _copy_last_png(self) -> None:
        if self._last_saved_path is None:
            return
        ok, clip_msg = copy_image_to_clipboard(self._last_saved_path)
        self._set_feedback(clip_msg, is_error=not ok)

    def _choose_dir(self) -> None:
        chosen = filedialog.askdirectory(
            title="Select signature output folder",
            initialdir=self.config.output_dir,
        )
        if not chosen:
            return
        self.config.output_dir = str(Path(chosen))
        self.dir_var.set(self.config.output_dir)
        self._apply_options(persist_field="dir")

    def _open_dir(self) -> None:
        try:
            _open_directory(Path(self.config.output_dir))
        except OSError as exc:
            self._set_feedback(f"Could not open folder: {exc}", is_error=True)

    def _commit_fixed_filename(self) -> None:
        cleaned = sanitize_filename(self.fixed_name_var.get())
        if cleaned == self.config.fixed_filename and self.fixed_name_var.get() == cleaned:
            return
        self.fixed_name_var.set(cleaned)
        self.config.fixed_filename = cleaned
        self._apply_options(persist_field="fixed_filename")

    def _apply_options(self, *, persist_field: str | None = None) -> None:
        self.config.filename_mode = self.mode_var.get()
        self.config.fixed_filename = sanitize_filename(self.fixed_name_var.get())
        self.fixed_name_var.set(self.config.fixed_filename)
        self.config.copy_to_clipboard = self.clipboard_var.get()
        self.config.auto_stop_after_save = self.autostop_var.get()
        self._sync_fixed_entry_state()

        self.server.update_settings(
            output_dir=Path(self.config.output_dir),
            filename_mode=self.config.filename_mode,
            fixed_filename=self.config.fixed_filename,
        )

        if persist_field == "dir":
            self._persisted_config.output_dir = self.config.output_dir
        elif persist_field == "mode":
            self._persisted_config.filename_mode = self.config.filename_mode
        elif persist_field == "fixed_filename":
            self._persisted_config.fixed_filename = self.config.fixed_filename
        elif persist_field == "clipboard":
            self._persisted_config.copy_to_clipboard = self.config.copy_to_clipboard
        elif persist_field == "autostop":
            self._persisted_config.auto_stop_after_save = self.config.auto_stop_after_save

        if persist_field is not None:
            try:
                save_config(self._persisted_config)
            except OSError as exc:
                self._set_feedback(f"Could not save settings: {exc}", is_error=True)

    def _set_feedback(self, message: str, is_error: bool = False) -> None:
        self.feedback_var.set(message)
        self.feedback_lbl.config(foreground="#b91c1c" if is_error else "#1e293b")

    def _on_saved(self, result: SaveResult) -> None:
        self._last_saved_path = result.path
        self.copy_png_btn.config(state="normal")
        try:
            pv_b64 = make_preview_png_base64(result.path)
            img = tk.PhotoImage(data=pv_b64)
            self._preview_image = img
            self.preview_label.config(image=img, text="")
        except Exception:
            self.preview_label.config(image="", text=result.path.name)

        msg = f"Saved {result.path.name} ({result.width}x{result.height} px)"
        is_err = False
        if self.config.copy_to_clipboard:
            ok, clip_msg = copy_image_to_clipboard(result.path)
            if ok:
                msg += " — copied to clipboard."
            else:
                msg += f" — {clip_msg}"
                is_err = True
        self._set_feedback(msg, is_error=is_err)

        if self.config.auto_stop_after_save and self.server.is_running:
            self.stop_server()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.server.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def run_gui(
    config: AppConfig | None = None,
    override_dir: Path | None = None,
    override_filename: str | None = None,
    override_port: int | None = None,
    override_no_clipboard: bool = False,
    override_once: bool = False,
    pin: str | None = None,
) -> int:
    cfg = config or load_config()
    root = tk.Tk(className="handysign")
    app = HandySignApp(
        root,
        cfg,
        override_dir=override_dir,
        override_filename=override_filename,
        override_port=override_port,
        override_no_clipboard=override_no_clipboard,
        override_once=override_once,
        pin=pin,
    )

    def handle_sigint(_sig: int, _frame: object) -> None:
        app.close()

    signal.signal(signal.SIGINT, handle_sigint)
    root.mainloop()
    return 0


def main() -> int:
    return run_gui()
