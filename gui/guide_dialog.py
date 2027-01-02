"""gui/guide_dialog.py — Interactive 9-stage light-themed Beginner Guide window (EN/VI)."""
from __future__ import annotations

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from gui.guide_content import GUIDE_STEPS, GUIDE_UI  # noqa: E402
from gui.i18n import tr  # noqa: E402


class BeginnerGuideWindow(Gtk.Window):
    """Resizable, non-blocking, minimalist light step-by-step guide for beginners."""

    def __init__(self, app_ctx) -> None:
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app_ctx = app_ctx
        self._lang: str = app_ctx.lang
        self._cur_idx: int = 0
        self._nav_labels: list[Gtk.Label] = []
        self._selecting = False

        self.set_default_size(900, 650)
        self.set_size_request(760, 520)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_icon_name("help-contents")
        if app_ctx.window is not None:
            self.set_transient_for(app_ctx.window)

        self.connect("key-press-event", self._on_key_press)

        # Clean HeaderBar
        self.hb = Gtk.HeaderBar()
        self.hb.set_show_close_button(True)
        self.step_pill = Gtk.Label(label="")
        self.step_pill.get_style_context().add_class("badge-info")
        self.hb.pack_end(self.step_pill)
        self.set_titlebar(self.hb)

        # Root layout: VBox(HBox(StepperSidebar | ContentScroll) | FooterBar)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(root)

        mid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        root.pack_start(mid, True, True, 0)

        # Left compact stage list
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        side.get_style_context().add_class("guide-sidebar")
        side.set_size_request(185, -1)

        self.stage_list = Gtk.ListBox()
        self.stage_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        for idx, stage in enumerate(GUIDE_STEPS[self._lang]):
            row = Gtk.ListBoxRow()
            row._stage_idx = idx  # type: ignore[attr-defined]
            lbl = Gtk.Label(label=stage["nav"])
            lbl.set_xalign(0.0)
            row.add(lbl)
            self.stage_list.add(row)
            self._nav_labels.append(lbl)
        self.stage_list.connect("row-selected", self._on_stage_selected)
        side.pack_start(self.stage_list, True, True, 0)
        mid.pack_start(side, False, False, 0)

        # Right scrollable content area
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.content_box.get_style_context().add_class("page-container")
        self.scroll.add(self.content_box)
        mid.pack_start(self.scroll, True, True, 0)

        # Footer action bar
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.get_style_context().add_class("guide-footer")

        self.btn_prev = Gtk.Button(label="")
        self.btn_prev.get_style_context().add_class("action-btn")
        self.btn_prev.connect("clicked", lambda *_: self.select_stage(self._cur_idx - 1))
        footer.pack_start(self.btn_prev, False, False, 0)

        self.btn_goto = Gtk.Button(label="")
        self.btn_goto.get_style_context().add_class("btn-guide")
        self.btn_goto.connect("clicked", self._on_goto_tab)
        footer.pack_start(self.btn_goto, False, False, 0)

        self.btn_safe = Gtk.Button(label="")
        self.btn_safe.get_style_context().add_class("btn-success")
        self.btn_safe.connect("clicked", self._on_run_safe)
        self.btn_safe.set_no_show_all(True)
        footer.pack_start(self.btn_safe, False, False, 0)

        self.btn_close = Gtk.Button(label="")
        self.btn_close.get_style_context().add_class("action-btn")
        self.btn_close.connect("clicked", lambda *_: self.hide())
        footer.pack_end(self.btn_close, False, False, 0)

        self.btn_next = Gtk.Button(label="")
        self.btn_next.get_style_context().add_class("btn-primary")
        self.btn_next.connect("clicked", lambda *_: self.select_stage(self._cur_idx + 1))
        footer.pack_end(self.btn_next, False, False, 0)

        root.pack_start(footer, False, False, 0)

        self.set_language(self._lang)
        self.select_stage(0)

    def _ui(self, key: str, **kwargs) -> str:
        table = GUIDE_UI.get(self._lang, GUIDE_UI["en"])
        val = table.get(key, GUIDE_UI["en"].get(key, key))
        return val.format(**kwargs) if kwargs else val

    def _stages(self) -> list[dict]:
        return GUIDE_STEPS.get(self._lang, GUIDE_STEPS["en"])

    def _on_key_press(self, _w, ev) -> bool:
        if ev.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def _on_stage_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if self._selecting or row is None:
            return
        idx = getattr(row, "_stage_idx", 0)
        self._cur_idx = idx
        self._render_stage()

    def select_stage(self, idx: int) -> None:
        stages = self._stages()
        idx = max(0, min(idx, len(stages) - 1))
        self._cur_idx = idx
        self._selecting = True
        row = self.stage_list.get_row_at_index(idx)
        if row is not None:
            self.stage_list.select_row(row)
        self._selecting = False
        self._render_stage()

    def set_language(self, lang: str) -> None:
        self._lang = lang if lang in GUIDE_STEPS else "en"
        self.hb.set_title(self._ui("win_title"))
        self.hb.set_subtitle(self._ui("win_subtitle"))
        self.btn_prev.set_label(self._ui("btn_prev"))
        self.btn_next.set_label(self._ui("btn_next"))
        self.btn_close.set_label(self._ui("btn_close"))
        for lbl, stage in zip(self._nav_labels, self._stages()):
            lbl.set_text(stage["nav"])
        self._render_stage()

    def _make_lbl(self, text: str, css: str = "", selectable: bool = False) -> Gtk.Label:
        lbl = Gtk.Label(label=text)
        lbl.set_xalign(0.0)
        lbl.set_line_wrap(True)
        lbl.set_selectable(selectable)
        if css:
            for c in css.split():
                lbl.get_style_context().add_class(c)
        return lbl

    def _make_card(self, title: str, variant: str = "card") -> tuple[Gtk.Box, Gtk.Box]:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.get_style_context().add_class(variant)
        outer.pack_start(self._make_lbl(title, "card-title"), False, False, 0)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.pack_start(body, False, False, 0)
        return outer, body

    def _render_stage(self) -> None:
        stages = self._stages()
        stage = stages[self._cur_idx]

        self.step_pill.set_text(self._ui("step_counter", cur=self._cur_idx + 1, total=len(stages)))
        self.btn_prev.set_sensitive(self._cur_idx > 0)
        self.btn_next.set_sensitive(self._cur_idx < len(stages) - 1)

        tab_name = tr(self._lang, stage["target_tab_key"])
        self.btn_goto.set_label(self._ui("btn_goto_tab", tab=tab_name))

        if stage.get("safe_cmd"):
            self.btn_safe.set_label(stage.get("safe_btn") or self._ui("btn_run_safe"))
            self.btn_safe.show()
        else:
            self.btn_safe.hide()

        for ch in self.content_box.get_children():
            self.content_box.remove(ch)

        # Header row: Stage title + badge
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        title_lbl = self._make_lbl(stage["title"], "page-title")
        title_lbl.set_hexpand(True)
        badge_lbl = Gtk.Label(label=stage["badge"])
        badge_lbl.get_style_context().add_class(f"badge-{stage['badge_kind']}")
        top_row.pack_start(title_lbl, True, True, 0)
        top_row.pack_end(badge_lbl, False, False, 0)
        self.content_box.pack_start(top_row, False, False, 0)

        # Card 1: Summary / Goal
        c_sum, b_sum = self._make_card(self._ui("sec_summary"), "card-info")
        b_sum.pack_start(self._make_lbl(stage["summary"], "guide-body"), False, False, 0)
        self.content_box.pack_start(c_sum, False, False, 0)

        # Card 2: Exact Steps
        c_steps, b_steps = self._make_card(self._ui("sec_steps"), "card")
        for step_txt in stage["steps"]:
            b_steps.pack_start(self._make_lbl(step_txt, "guide-body"), False, False, 0)
        self.content_box.pack_start(c_steps, False, False, 0)

        # Card 3: Expected Console Output
        c_exp, b_exp = self._make_card(self._ui("sec_expected"), "card")
        b_exp.pack_start(self._make_lbl(stage["expected"], "guide-code", selectable=True), False, False, 0)
        self.content_box.pack_start(c_exp, False, False, 0)

        # Card 4: Common Pitfalls & Tips
        c_tips, b_tips = self._make_card(self._ui("sec_tips"), "card-warn")
        for tip_txt in stage["tips"]:
            b_tips.pack_start(self._make_lbl(f"• {tip_txt}", "guide-body"), False, False, 0)
        self.content_box.pack_start(c_tips, False, False, 0)

        self.content_box.show_all()
        if not stage.get("safe_cmd"):
            self.btn_safe.hide()

        vadj = self.scroll.get_vadjustment()
        if vadj is not None:
            vadj.set_value(0.0)

    def _on_goto_tab(self, *_args) -> None:
        stage = self._stages()[self._cur_idx]
        self.app_ctx.select_page(stage["target_tab"])
        if self.app_ctx.window is not None:
            self.app_ctx.window.present()

    def _on_run_safe(self, *_args) -> None:
        stage = self._stages()[self._cur_idx]
        cmd = stage.get("safe_cmd")
        if cmd:
            self.app_ctx.select_page(stage["target_tab"])
            self.app_ctx.dock.run_main(cmd)
            if self.app_ctx.window is not None:
                self.app_ctx.window.present()
