"""Card Studio: pick a period, size, theme and stats, see the card live, then save or copy it.

Rendering, saving and copying all run in the background worker (the card is a
big image, and the window must never freeze). The view only shows the result.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter

from wrapped.cards import export
from wrapped.cards.render import THEMES, CardFormat, CardOptions, build_card_data, render_card
from wrapped.data import service
from wrapped.data.service import DashData
from wrapped.imaging import rounded_mask
from wrapped.stats.periods import PERIOD_LABELS, Period
from wrapped.ui import animate, theme
from wrapped.ui.widgets.base import Card
from wrapped.ui.widgets.button import PillButton
from wrapped.ui.widgets.chips import ChipGroup, ThemeSwatches
from wrapped.ui.widgets.skeleton import Skeleton
from wrapped.ui.worker import Worker

SHADOW_PAD = 28  # room around the preview for its soft shadow
RETINA = 2


def compose_preview(full: Image.Image, width: int, height: int) -> Image.Image:
    """Downscaled card with rounded corners and a soft shadow (2x pixels for Retina)."""
    s = RETINA
    card = full.resize((width * s, height * s), Image.LANCZOS).convert("RGBA")
    card.putalpha(rounded_mask(card.size, 30 * s))
    pad = SHADOW_PAD * s
    out = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (pad, pad + 10 * s, pad + card.width, pad + card.height + 10 * s), 30 * s, fill=(0, 0, 0, 120)
    )
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14 * s)))
    out.alpha_composite(card, (pad, pad))
    return out


class CardStudioView(ctk.CTkFrame):
    def __init__(self, master: tk.Misc, worker: Worker, db_path: Path | None, toast: Callable[[str], None]) -> None:
        super().__init__(master, fg_color="transparent")
        self._worker, self._db_path, self._toast = worker, db_path, toast
        self._period = Period.WEEK
        self._opts = CardOptions()
        self._full: Image.Image | None = None  # newest full-resolution card
        self._dash: DashData | None = None
        self._token = 0
        self._debounce: str | None = None
        self._resize_job: str | None = None
        self._shown: Image.Image | None = None  # last preview picture (for cross-fades)
        self._img_ref: ctk.CTkImage | None = None
        self._saved: Path | None = None
        self._anim = animate.AnimGroup()
        self._first_render = True

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(0, weight=1)
        self._build_preview()
        self._build_controls()

    # ------------------------------------------------------------------ layout

    def _build_preview(self) -> None:
        self.preview_card = Card(self)
        self.preview_card.grid(row=0, column=0, sticky="nsew", padx=(0, theme.SP_4))
        self.preview_card.grid_columnconfigure(0, weight=1)
        self.preview_card.grid_rowconfigure(0, weight=1)
        self._preview = ctk.CTkLabel(self.preview_card, text="", fg_color="transparent")
        self._preview.grid(row=0, column=0)
        self._note = ctk.CTkLabel(
            self.preview_card, text="", wraplength=420, justify="center", font=theme.font(12), text_color=theme.MUTED
        )
        self._note.grid(row=1, column=0, pady=(0, 14))
        self._note.grid_remove()
        self._skeleton = Skeleton(self.preview_card, height=420, corner_radius=30)
        self._skeleton.configure(width=240)
        self._skeleton.grid(row=0, column=0)
        self._skeleton.start()
        self.preview_card.bind("<Configure>", self._on_resize)

    def _section(self, parent: tk.Misc, text: str) -> None:
        ctk.CTkLabel(parent, text=theme.caps(text), anchor="w", height=16, font=theme.font(11, "bold"), text_color=theme.MUTED).pack(
            fill="x", padx=22, pady=(12, 4)
        )

    def _build_controls(self) -> None:
        self.controls = Card(self, width=400)
        self.controls.grid(row=0, column=1, sticky="ns")
        self.controls.pack_propagate(False)
        c = self.controls

        ctk.CTkLabel(c, text="Card Studio", anchor="w", height=30, font=theme.font(22, "bold"), text_color=theme.TEXT).pack(
            fill="x", padx=22, pady=(18, 0)
        )

        self._section(c, "Period")
        self.period_chips = ChipGroup(c, [(p.value, PERIOD_LABELS[p]) for p in Period], self._period.value, self._on_period)
        self.period_chips.pack(fill="x", padx=22)

        self._section(c, "Size")
        self.format_chips = ChipGroup(c, [(f.value, f.label) for f in CardFormat], self._opts.format.value, self._on_format)
        self.format_chips.pack(fill="x", padx=22)

        self._section(c, "Theme")
        self.swatches = ThemeSwatches(c, list(THEMES.values()), self._opts.theme_key, self._on_theme)
        self.swatches.pack(fill="x", padx=22)

        self._section(c, "Show on card")
        grid = ctk.CTkFrame(c, fg_color="transparent")
        grid.pack(fill="x", padx=22)
        grid.grid_columnconfigure((0, 1), weight=1, uniform="sw")
        self._vars: dict[str, tk.BooleanVar] = {}
        for i, (attr, text) in enumerate(
            (("show_total", "Total time"), ("show_games", "Top games"), ("show_streak", "Streak"), ("show_label", "Fun label"))
        ):
            var = tk.BooleanVar(value=getattr(self._opts, attr))
            self._vars[attr] = var
            sw = ctk.CTkSwitch(
                grid, text=text, variable=var, command=lambda a=attr: self._on_toggle(a),
                progress_color=theme.ACCENT, fg_color=theme.TRACK, button_color=theme.SWITCH_KNOB, button_hover_color=theme.SWITCH_KNOB,
                text_color=theme.TEXT, font=theme.font(13), switch_width=38, switch_height=20,
            )  # fmt: skip
            sw.grid(row=i // 2, column=i % 2, sticky="w", pady=5)

        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(16, 0))
        self.save_btn = PillButton(row, "Save PNG", self._save, "primary", width=136, height=46)
        self.save_btn.pack(side="left")
        self.copy_btn = PillButton(row, "Copy", self._copy, "secondary", width=96, height=46)
        self.copy_btn.pack(side="left", padx=14)
        self.finder_btn = PillButton(row, "Finder", self._reveal, "secondary", width=96, height=46)
        self.finder_btn.pack(side="left")
        self.finder_btn.set_enabled(False)
        self._set_busy(True)

    # ------------------------------------------------------------------ public

    def on_show(self, period: Period | None = None) -> None:
        """Called each time the studio opens: use the dashboard's tab and reload fresh numbers."""
        if period is not None:
            self._period = period
            self.period_chips.set_value(period.value)
        self._dash = None
        self._request_render(delay_ms=0)

    def entrance(self) -> None:
        self.preview_card.fade_in(delay_ms=0)
        self.controls.fade_in(delay_ms=80)

    # ------------------------------------------------------------------ controls

    def _on_period(self, key: str) -> None:
        self._period = Period(key)
        self._dash = None
        self._request_render()

    def _on_format(self, key: str) -> None:
        self._opts = replace(self._opts, format=CardFormat(key))
        self._request_render()

    def _on_theme(self, key: str) -> None:
        self._opts = replace(self._opts, theme_key=key)
        self._request_render()

    def _on_toggle(self, attr: str) -> None:
        self._opts = replace(self._opts, **{attr: self._vars[attr].get()})
        self._request_render()

    def _set_busy(self, busy: bool) -> None:
        self.save_btn.set_enabled(not busy)
        self.copy_btn.set_enabled(not busy)

    # ------------------------------------------------------------------ rendering

    def _request_render(self, delay_ms: int = 120) -> None:
        """Wait a moment so several quick clicks make one render, then render in the background."""
        if self._debounce:
            self.after_cancel(self._debounce)
        self._set_busy(True)
        self._debounce = self.after(delay_ms, self._render)

    def _render(self) -> None:
        self._debounce = None
        self._token += 1
        token = self._token
        period, opts, cached, db_path = self._period, replace(self._opts), self._dash, self._db_path

        def job():
            dash = cached or service.load_dashboard(period, db_path)
            return dash, render_card(build_card_data(dash), opts)

        def done(result) -> None:
            if token != self._token:
                return  # newer clicks are already being rendered
            self._dash, self._full = result
            self._set_busy(False)
            self._skeleton.stop()
            self._skeleton.grid_remove()
            self._show_preview(animate_in=True)
            zero = self._dash.stats.total_seconds <= 0
            if zero:
                self._note.configure(text="No play time in this period yet, so the card is mostly empty. Try another period.")
                self._note.grid()
            else:
                self._note.grid_remove()

        def failed(_e: Exception) -> None:
            self._set_busy(False)
            self._toast("Couldn't build the card. Details are in the log file.")

        self._worker.submit(job, done, failed)

    def _on_resize(self, _e: tk.Event) -> None:
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, lambda: self._show_preview(animate_in=False) if self._full else None)

    def _show_preview(self, animate_in: bool) -> None:
        full = self._full
        if full is None:
            return
        aw = self.preview_card.winfo_width() - 2 * (SHADOW_PAD + 12)
        ah = self.preview_card.winfo_height() - 2 * (SHADOW_PAD + 12)
        if aw < 60 or ah < 60:
            self.after(100, lambda: self._show_preview(animate_in))
            return
        k = min(aw / full.width, ah / full.height)
        pw, ph = int(full.width * k), int(full.height * k)
        new = compose_preview(full, pw, ph)
        size = (pw + 2 * SHADOW_PAD, ph + 2 * SHADOW_PAD)
        old = self._shown
        self._shown = new

        def put(img: Image.Image) -> None:
            self._img_ref = ctk.CTkImage(light_image=img, dark_image=img, size=size)
            self._preview.configure(image=self._img_ref)

        if not animate_in:
            self._anim.cancel_all()
            put(new)
            return
        # Cross-fade from the previous card (or fade in from nothing when the size changed).
        base = old if old is not None and old.size == new.size else Image.new("RGBA", new.size, (0, 0, 0, 0))
        self._anim.cancel_all()
        self._anim.add(animate.tween(self, 240, lambda p: put(Image.blend(base, new, p)), on_done=lambda: put(new)))

    # ------------------------------------------------------------------ save / copy

    def _save(self) -> None:
        if self._full is None:
            return
        img, period, fmt = self._full, self._period, self._opts.format
        self._set_busy(True)

        def done(path: Path) -> None:
            self._saved = path
            self._set_busy(False)
            self.finder_btn.set_enabled(True)
            self.save_btn.set_text("Saved")
            self.after(1600, lambda: self.save_btn.set_text("Save PNG"))
            self._toast("Saved to Pictures / Roblox Wrapped")

        def failed(_e: Exception) -> None:
            self._set_busy(False)
            self._toast("Couldn't save the card. Check that the Pictures folder is writable.")

        self._worker.submit(lambda: export.save_png(img, None, export.card_filename(period, fmt)), done, failed)

    def _copy(self) -> None:
        if self._full is None:
            return
        img = self._full
        self._set_busy(True)

        def done(ok: bool) -> None:
            self._set_busy(False)
            self._toast("Copied! Paste it into Discord, Messages or Notes." if ok else "Couldn't copy. Try Save PNG instead.")

        def failed(_e: Exception) -> None:
            self._set_busy(False)
            self._toast("Couldn't copy. Try Save PNG instead.")

        self._worker.submit(lambda: export.copy_to_clipboard(img), done, failed)

    def _reveal(self) -> None:
        if self._saved is not None:
            export.reveal_in_finder(self._saved)
