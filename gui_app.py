"""
gui_app.py — Member 3: Minimalistic Modern Desktop GUI
======================================================
Provides `REtoFAApp`, a clean, distraction-free Tkinter interface uniting:
  - Regular expression entry, operator helpers & curated presets
  - Stage switcher (`ε-NFA`, `DFA`, `Min-DFA`) + optional Dead State `Φ`
  - Step-by-step & auto-play string simulator + Sample Batch Tester
  - Multi-mode Visual Panel: Split (Graph + Tree), State Graph,
    Automaton Tree, Syntax Tree (AST), and Transition Table
  - Output Window displaying Manual Construction Steps & Simulation Traces
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Dict, List, Optional

from automata_engine import (
    EPSILON,
    Automaton,
    ConversionResult,
    RegexSyntaxError,
    convert_regex,
    with_dead_state,
)
from simulator import SimulationFrame, SimulationResult, generate_sample_tests, simulate_automaton
from visualizer import (
    InteractiveCanvas,
    render_automaton_tree,
    render_state_graph,
    render_syntax_tree,
)


THEME = {
    "window_bg": "#F8FAFC",
    "card_bg": "#FFFFFF",
    "border": "#E2E8F0",
    "text": "#0F172A",
    "muted": "#64748B",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "pill_bg": "#F1F5F9",
    "pill_fg": "#334155",
    "pill_active_bg": "#DBEAFE",
    "pill_active_fg": "#1D4ED8",
    "acc_bg": "#D1FAE5",
    "acc_fg": "#065F46",
    "rej_bg": "#FEE2E2",
    "rej_fg": "#991B1B",
    "step_bg": "#E0F2FE",
    "step_fg": "#075985",
}

PRESET_EXAMPLES: List[tuple[str, str, str]] = [
    ("(a|b)*abb", "aabb", "Ends with 'abb'"),
    ("0*1(0|1)*", "00110", "Contains at least one '1'"),
    ("(ab|ba)*", "abbaab", "Repeated 'ab' or 'ba'"),
    ("ab?c+", "accc", "Optional 'b' & 1+ 'c'"),
    ("(0|1)*01", "1101", "Binary ending in '01'"),
    ("a(b|c)*d", "abcbd", "Starts 'a', ends 'd'"),
    ("(aa|bb)*", "aabbaa", "Even pairs of a's / b's"),
    ("(a|ε)b*", "bbb", "Optional 'a' then b*"),
]


class REtoFAApp:
    """Main application controller for the RE -> FA Converter & Simulator."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("RE → FA Converter, Graphical Tree & Simulator")
        self.root.geometry("1320x820")
        self.root.minsize(1040, 660)
        self.root.configure(bg=THEME["window_bg"])

        # Application state
        self.conversion: Optional[ConversionResult] = None
        self.stage: str = "dfa"  # 'nfa' | 'dfa' | 'min_dfa'
        self.view_mode: str = "split"  # 'split' | 'graph' | 'tree' | 'syntax' | 'table'
        self.output_tab: str = "all"  # 'all' | 'postfix' | 'nfa' | 'dfa' | 'min_dfa' | 'sim'
        self.sim_result: Optional[SimulationResult] = None
        self.sim_step_idx: int = 0
        self.sample_report: Optional[str] = None
        self._auto_after_id: Optional[str] = None
        self._initial_sash_set: bool = False

        # Tk Variables
        self.regex_var = tk.StringVar(value="(a|b)*abb")
        self.plus_union_var = tk.BooleanVar(value=False)
        self.show_dead_var = tk.BooleanVar(value=False)
        self.test_str_var = tk.StringVar(value="aabb")
        self.preset_var = tk.StringVar(value="Examples...")
        self.status_var = tk.StringVar(value="Ready")

        self._stage_buttons: Dict[str, tk.Button] = {}
        self._view_buttons: Dict[str, tk.Button] = {}
        self._out_buttons: Dict[str, tk.Button] = {}

        self._configure_ttk_styles()
        self._build_layout()

        # Run initial conversion
        self.on_convert(preserve_sim=False)
        self.root.after(80, self._set_initial_panes)

    # ------------------------------------------------------------------
    # Styles & UI Construction
    # ------------------------------------------------------------------

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Treeview",
            background="#FFFFFF",
            foreground=THEME["text"],
            fieldbackground="#FFFFFF",
            rowheight=26,
            font=("Consolas", 10),
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#F1F5F9",
            foreground=THEME["text"],
            font=("Segoe UI Semibold", 9),
            relief="flat",
        )
        style.configure("TCombobox", padding=4)

    def _make_pill(
        self,
        parent: tk.Misc,
        text: str,
        command,
        padx: int = 10,
        pady: int = 4,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=("Segoe UI Semibold", 9),
            bg=THEME["pill_bg"],
            fg=THEME["pill_fg"],
            activebackground=THEME["pill_active_bg"],
            activeforeground=THEME["pill_active_fg"],
            relief=tk.FLAT,
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )

    def _set_pill_active(self, btn: tk.Button, active: bool) -> None:
        if active:
            btn.configure(bg=THEME["pill_active_bg"], fg=THEME["pill_active_fg"])
        else:
            btn.configure(bg=THEME["pill_bg"], fg=THEME["pill_fg"])

    def _build_layout(self) -> None:
        outer = tk.Frame(self.root, bg=THEME["window_bg"])
        outer.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)

        self._build_top_card(outer)
        self._build_stage_sim_bar(outer)
        self._build_main_workspace(outer)

    def _build_top_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(
            parent,
            bg=THEME["card_bg"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        card.pack(fill=tk.X, pady=(0, 8))

        # Header row
        hdr = tk.Frame(card, bg=THEME["card_bg"])
        hdr.pack(fill=tk.X, padx=14, pady=(10, 4))

        tk.Label(
            hdr,
            text="RE → FA Converter & Simulator",
            font=("Segoe UI Semibold", 13),
            bg=THEME["card_bg"],
            fg=THEME["text"],
        ).pack(side=tk.LEFT)

        tk.Label(
            hdr,
            text="Thompson ε-NFA  •  Subset DFA  •  Minimized DFA  •  Graphical Transition Tree",
            font=("Segoe UI", 9),
            bg=THEME["card_bg"],
            fg=THEME["muted"],
        ).pack(side=tk.LEFT, padx=(14, 0), pady=(2, 0))

        # Error banner (hidden when no error)
        self.error_label = tk.Label(
            hdr,
            text="",
            font=("Segoe UI Semibold", 9),
            bg=THEME["card_bg"],
            fg="#DC2626",
        )
        self.error_label.pack(side=tk.RIGHT)

        # Input controls row
        row = tk.Frame(card, bg=THEME["card_bg"])
        row.pack(fill=tk.X, padx=14, pady=(2, 10))

        tk.Label(
            row,
            text="Regex:",
            font=("Segoe UI Semibold", 10),
            bg=THEME["card_bg"],
            fg=THEME["text"],
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.regex_entry = tk.Entry(
            row,
            textvariable=self.regex_var,
            font=("Consolas", 12),
            bg="#F8FAFC",
            fg=THEME["text"],
            relief=tk.FLAT,
            highlightbackground="#CBD5E1",
            highlightcolor=THEME["primary"],
            highlightthickness=1,
            insertbackground=THEME["text"],
        )
        self.regex_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 8))
        self.regex_entry.bind("<Return>", lambda _e: self.on_convert(preserve_sim=False))

        # Quick operator insert buttons
        op_frame = tk.Frame(row, bg=THEME["card_bg"])
        op_frame.pack(side=tk.LEFT, padx=(0, 8))
        for sym in ("|", "*", "+", "?", EPSILON):
            b = self._make_pill(
                op_frame,
                sym,
                lambda s=sym: self._insert_symbol(s),
                padx=7,
                pady=3,
            )
            b.pack(side=tk.LEFT, padx=1)

        tk.Checkbutton(
            row,
            text="'+' as Union",
            variable=self.plus_union_var,
            command=lambda: self.on_convert(preserve_sim=False),
            bg=THEME["card_bg"],
            fg=THEME["muted"],
            activebackground=THEME["card_bg"],
            selectcolor=THEME["card_bg"],
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(2, 8))

        preset_labels = [f"{rx}  —  {desc}" for rx, _t, desc in PRESET_EXAMPLES]
        self.preset_combo = ttk.Combobox(
            row,
            textvariable=self.preset_var,
            values=preset_labels,
            state="readonly",
            width=24,
            font=("Segoe UI", 9),
        )
        self.preset_combo.pack(side=tk.LEFT, padx=(0, 8))
        self.preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        self.convert_btn = tk.Button(
            row,
            text="Convert",
            command=lambda: self.on_convert(preserve_sim=False),
            font=("Segoe UI Semibold", 10),
            bg=THEME["primary"],
            fg="#FFFFFF",
            activebackground=THEME["primary_hover"],
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            bd=0,
            padx=16,
            pady=5,
            cursor="hand2",
        )
        self.convert_btn.pack(side=tk.LEFT)

    def _build_stage_sim_bar(self, parent: tk.Misc) -> None:
        bar = tk.Frame(
            parent,
            bg=THEME["card_bg"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        bar.pack(fill=tk.X, pady=(0, 8))

        # Left side: Automaton Stage Pills
        left = tk.Frame(bar, bg=THEME["card_bg"])
        left.pack(side=tk.LEFT, padx=12, pady=7)

        tk.Label(
            left,
            text="Automaton:",
            font=("Segoe UI Semibold", 9),
            bg=THEME["card_bg"],
            fg=THEME["muted"],
        ).pack(side=tk.LEFT, padx=(0, 6))

        for key, label in [("nfa", "ε-NFA"), ("dfa", "DFA"), ("min_dfa", "Min-DFA")]:
            btn = self._make_pill(
                left, label, lambda k=key: self.set_stage(k), padx=10, pady=4
            )
            btn.pack(side=tk.LEFT, padx=2)
            self._stage_buttons[key] = btn

        self.dead_chk = tk.Checkbutton(
            left,
            text="Dead State (Φ)",
            variable=self.show_dead_var,
            command=self._on_dead_toggle,
            bg=THEME["card_bg"],
            fg=THEME["muted"],
            activebackground=THEME["card_bg"],
            selectcolor=THEME["card_bg"],
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        self.dead_chk.pack(side=tk.LEFT, padx=(8, 0))

        # Right side: Simulation Controls
        right = tk.Frame(bar, bg=THEME["card_bg"])
        right.pack(side=tk.RIGHT, padx=12, pady=7)

        tk.Label(
            right,
            text="Test String:",
            font=("Segoe UI Semibold", 9),
            bg=THEME["card_bg"],
            fg=THEME["muted"],
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.test_entry = tk.Entry(
            right,
            textvariable=self.test_str_var,
            width=15,
            font=("Consolas", 11),
            bg="#F8FAFC",
            fg=THEME["text"],
            relief=tk.FLAT,
            highlightbackground="#CBD5E1",
            highlightcolor=THEME["primary"],
            highlightthickness=1,
        )
        self.test_entry.pack(side=tk.LEFT, ipady=3, padx=(0, 6))
        self.test_entry.bind("<Return>", lambda _e: self.on_simulate())

        self._make_pill(right, "Simulate", self.on_simulate, padx=9, pady=4).pack(
            side=tk.LEFT, padx=2
        )
        self._make_pill(right, "◀ Prev", self.on_prev_step, padx=8, pady=4).pack(
            side=tk.LEFT, padx=2
        )
        self._make_pill(right, "Step ▶", self.on_next_step, padx=8, pady=4).pack(
            side=tk.LEFT, padx=2
        )
        self.auto_btn = self._make_pill(
            right, "Auto ▶", self.on_toggle_auto, padx=8, pady=4
        )
        self.auto_btn.pack(side=tk.LEFT, padx=2)
        self._make_pill(right, "Reset", self.on_reset_sim, padx=8, pady=4).pack(
            side=tk.LEFT, padx=2
        )
        self._make_pill(right, "Sample Tests", self.on_sample_tests, padx=9, pady=4).pack(
            side=tk.LEFT, padx=(4, 8)
        )

        self.verdict_pill = tk.Label(
            right,
            textvariable=self.status_var,
            font=("Segoe UI Semibold", 9),
            bg=THEME["pill_bg"],
            fg=THEME["pill_fg"],
            padx=10,
            pady=4,
        )
        self.verdict_pill.pack(side=tk.LEFT)

    def _build_main_workspace(self, parent: tk.Misc) -> None:
        self.main_pane = tk.PanedWindow(
            parent,
            orient=tk.HORIZONTAL,
            bg=THEME["window_bg"],
            sashwidth=6,
            bd=0,
        )
        self.main_pane.pack(fill=tk.BOTH, expand=True)

        # ---- Left Card: Visualizations ----
        left_card = tk.Frame(
            self.main_pane,
            bg=THEME["card_bg"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        self.main_pane.add(left_card, minsize=460)

        vis_bar = tk.Frame(left_card, bg=THEME["card_bg"])
        vis_bar.pack(fill=tk.X, padx=10, pady=8)

        views = [
            ("split", "Split (Graph + Tree)"),
            ("graph", "State Graph"),
            ("tree", "Automaton Tree"),
            ("syntax", "Syntax Tree"),
            ("table", "Transition Table"),
        ]
        for key, label in views:
            btn = self._make_pill(
                vis_bar, label, lambda k=key: self.set_view_mode(k), padx=9, pady=3
            )
            btn.pack(side=tk.LEFT, padx=2)
            self._view_buttons[key] = btn

        # Zoom controls on right of visual toolbar
        zoom_box = tk.Frame(vis_bar, bg=THEME["card_bg"])
        zoom_box.pack(side=tk.RIGHT)
        self._make_pill(zoom_box, "−", lambda: self._zoom_active(1 / 1.15), padx=7, pady=3).pack(
            side=tk.LEFT, padx=1
        )
        self._make_pill(zoom_box, "Fit", self._fit_active, padx=8, pady=3).pack(
            side=tk.LEFT, padx=1
        )
        self._make_pill(zoom_box, "+", lambda: self._zoom_active(1.15), padx=7, pady=3).pack(
            side=tk.LEFT, padx=1
        )

        tk.Frame(left_card, bg=THEME["border"], height=1).pack(fill=tk.X)

        self.vis_container = tk.Frame(left_card, bg=THEME["card_bg"])
        self.vis_container.pack(fill=tk.BOTH, expand=True)

        # Sub-widgets inside vis_container (packed dynamically by view_mode)
        self.split_pane = tk.PanedWindow(
            self.vis_container,
            orient=tk.VERTICAL,
            bg=THEME["border"],
            sashwidth=5,
            bd=0,
        )
        self.split_graph_canvas = InteractiveCanvas(
            self.split_pane, title="State Diagram"
        )
        self.split_tree_canvas = InteractiveCanvas(
            self.split_pane, title="Automaton Transition Tree"
        )
        self.split_pane.add(self.split_graph_canvas, minsize=180)
        self.split_pane.add(self.split_tree_canvas, minsize=180)

        self.single_canvas = InteractiveCanvas(self.vis_container, title="")

        # Transition Table frame
        self.table_frame = tk.Frame(self.vis_container, bg=THEME["card_bg"])
        self.table_tree = ttk.Treeview(self.table_frame, show="headings")
        table_vsb = ttk.Scrollbar(
            self.table_frame, orient=tk.VERTICAL, command=self.table_tree.yview
        )
        table_hsb = ttk.Scrollbar(
            self.table_frame, orient=tk.HORIZONTAL, command=self.table_tree.xview
        )
        self.table_tree.configure(yscrollcommand=table_vsb.set, xscrollcommand=table_hsb.set)
        self.table_tree.grid(row=0, column=0, sticky="nsew")
        table_vsb.grid(row=0, column=1, sticky="ns")
        table_hsb.grid(row=1, column=0, sticky="ew")
        self.table_frame.grid_rowconfigure(0, weight=1)
        self.table_frame.grid_columnconfigure(0, weight=1)

        # ---- Right Card: Output Window (Manual Steps & Simulation) ----
        right_card = tk.Frame(
            self.main_pane,
            bg=THEME["card_bg"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        self.main_pane.add(right_card, minsize=360)

        out_bar = tk.Frame(right_card, bg=THEME["card_bg"])
        out_bar.pack(fill=tk.X, padx=10, pady=8)

        tabs = [
            ("all", "All Manual Steps"),
            ("postfix", "1. Postfix"),
            ("nfa", "2. ε-NFA"),
            ("dfa", "3. DFA"),
            ("min_dfa", "4. Min-DFA"),
            ("sim", "Simulation"),
        ]
        for key, label in tabs:
            btn = self._make_pill(
                out_bar, label, lambda k=key: self.set_output_tab(k), padx=7, pady=3
            )
            btn.pack(side=tk.LEFT, padx=1)
            self._out_buttons[key] = btn

        self.copy_btn = self._make_pill(out_bar, "Copy", self._copy_output, padx=8, pady=3)
        self.copy_btn.pack(side=tk.RIGHT)

        tk.Frame(right_card, bg=THEME["border"], height=1).pack(fill=tk.X)

        text_wrap = tk.Frame(right_card, bg=THEME["card_bg"])
        text_wrap.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        self.output_text = tk.Text(
            text_wrap,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg="#FFFFFF",
            fg=THEME["text"],
            relief=tk.FLAT,
            padx=10,
            pady=8,
            spacing1=2,
            spacing3=2,
            state=tk.DISABLED,
        )
        out_vsb = ttk.Scrollbar(
            text_wrap, orient=tk.VERTICAL, command=self.output_text.yview
        )
        self.output_text.configure(yscrollcommand=out_vsb.set)
        self.output_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        out_vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # Text formatting tags
        self.output_text.tag_configure(
            "phase_header", font=("Consolas", 10, "bold"), foreground="#1D4ED8"
        )
        self.output_text.tag_configure(
            "step_title", font=("Consolas", 10, "bold"), foreground="#0F172A"
        )
        self.output_text.tag_configure(
            "divider", foreground="#94A3B8"
        )
        self.output_text.tag_configure(
            "accepted", font=("Consolas", 10, "bold"), foreground="#059669"
        )
        self.output_text.tag_configure(
            "rejected", font=("Consolas", 10, "bold"), foreground="#DC2626"
        )

    def _set_initial_panes(self) -> None:
        if self._initial_sash_set:
            return
        self._initial_sash_set = True
        w = self.main_pane.winfo_width()
        if w > 300:
            self.main_pane.sash_place(0, int(w * 0.58), 0)
        sh = self.split_pane.winfo_height()
        if sh > 200:
            self.split_pane.sash_place(0, 0, int(sh * 0.52))

    # ------------------------------------------------------------------
    # Actions & Event Handlers
    # ------------------------------------------------------------------

    def _insert_symbol(self, sym: str) -> None:
        pos = self.regex_entry.index(tk.INSERT)
        self.regex_entry.insert(pos, sym)
        self.regex_entry.focus_set()

    def _on_preset_selected(self, _event: tk.Event) -> None:
        idx = self.preset_combo.current()
        if 0 <= idx < len(PRESET_EXAMPLES):
            rx, test_s, _desc = PRESET_EXAMPLES[idx]
            self.regex_var.set(rx)
            self.test_str_var.set(test_s)
            self.on_convert(preserve_sim=False)

    def on_convert(self, preserve_sim: bool = False) -> None:
        self._stop_auto()
        self.error_label.configure(text="")
        regex = self.regex_var.get()
        try:
            self.conversion = convert_regex(
                regex, plus_as_union=self.plus_union_var.get()
            )
        except RegexSyntaxError as exc:
            self.error_label.configure(text=f"Syntax Error: {exc}")
            self._set_verdict("ERROR", THEME["rej_bg"], THEME["rej_fg"])
            return

        # Update stage button counts
        self._stage_buttons["nfa"].configure(
            text=f"ε-NFA ({len(self.conversion.nfa.states)})"
        )
        self._stage_buttons["dfa"].configure(
            text=f"DFA ({len(self.conversion.dfa.states)})"
        )
        self._stage_buttons["min_dfa"].configure(
            text=f"Min-DFA ({len(self.conversion.min_dfa.states)})"
        )

        if not preserve_sim:
            self.sim_result = None
            self.sim_step_idx = 0
            self.sample_report = None
            self.output_tab = "all"
            self._set_verdict("READY", THEME["pill_bg"], THEME["pill_fg"])

        self._refresh_all()

    def get_active_automaton(self) -> Optional[Automaton]:
        if self.conversion is None:
            return None
        if self.stage == "nfa":
            return self.conversion.nfa
        base = (
            self.conversion.dfa if self.stage == "dfa" else self.conversion.min_dfa
        )
        if self.show_dead_var.get():
            return with_dead_state(base)
        return base

    def set_stage(self, stage: str) -> None:
        self._stop_auto()
        self.stage = stage
        if self.sim_result is not None:
            # Re-simulate current test string on newly selected automaton stage
            auto = self.get_active_automaton()
            if auto is not None:
                self.sim_result = simulate_automaton(auto, self.test_str_var.get())
                self.sim_step_idx = len(self.sim_result.frames) - 1
                self._update_sim_verdict()
        self._refresh_all(refit=True)

    def _on_dead_toggle(self) -> None:
        if self.sim_result is not None:
            auto = self.get_active_automaton()
            if auto is not None:
                self.sim_result = simulate_automaton(auto, self.test_str_var.get())
                self.sim_step_idx = len(self.sim_result.frames) - 1
                self._update_sim_verdict()
        self._refresh_all(refit=True)

    def set_view_mode(self, mode: str) -> None:
        self.view_mode = mode
        self._refresh_visuals(refit=True)
        self._update_pill_highlights()

    def set_output_tab(self, tab: str) -> None:
        self.output_tab = tab
        self._refresh_output_text()
        self._update_pill_highlights()

    # ---- Simulation actions ----

    def _ensure_sim_started(self) -> bool:
        auto = self.get_active_automaton()
        if auto is None:
            return False
        current_str = "" if self.test_str_var.get() == EPSILON else self.test_str_var.get()
        if self.sim_result is None or self.sim_result.input_string != current_str:
            self.sim_result = simulate_automaton(auto, self.test_str_var.get())
            self.sim_step_idx = 0
        return True

    def on_simulate(self) -> None:
        self._stop_auto()
        auto = self.get_active_automaton()
        if auto is None:
            return
        self.sample_report = None
        self.sim_result = simulate_automaton(auto, self.test_str_var.get())
        self.sim_step_idx = len(self.sim_result.frames) - 1
        self.output_tab = "sim"
        self._update_sim_verdict()
        self._refresh_visuals(refit=False)
        self._refresh_output_text()
        self._update_pill_highlights()

    def on_next_step(self) -> None:
        self._stop_auto()
        self.sample_report = None
        if not self._ensure_sim_started() or self.sim_result is None:
            return
        if self.sim_step_idx < len(self.sim_result.frames) - 1:
            self.sim_step_idx += 1
        self.output_tab = "sim"
        self._update_sim_verdict()
        self._refresh_visuals(refit=False)
        self._refresh_output_text()
        self._update_pill_highlights()

    def on_prev_step(self) -> None:
        self._stop_auto()
        self.sample_report = None
        if not self._ensure_sim_started() or self.sim_result is None:
            return
        if self.sim_step_idx > 0:
            self.sim_step_idx -= 1
        self.output_tab = "sim"
        self._update_sim_verdict()
        self._refresh_visuals(refit=False)
        self._refresh_output_text()
        self._update_pill_highlights()

    def on_toggle_auto(self) -> None:
        if self._auto_after_id is not None:
            self._stop_auto()
            return
        self.sample_report = None
        auto = self.get_active_automaton()
        if auto is None:
            return
        self.sim_result = simulate_automaton(auto, self.test_str_var.get())
        self.sim_step_idx = 0
        self.output_tab = "sim"
        self.auto_btn.configure(text="Pause")
        self._update_sim_verdict()
        self._refresh_visuals(refit=False)
        self._refresh_output_text()
        self._update_pill_highlights()
        self._schedule_auto_tick()

    def _schedule_auto_tick(self) -> None:
        self._auto_after_id = self.root.after(650, self._auto_tick)

    def _auto_tick(self) -> None:
        self._auto_after_id = None
        if self.sim_result is None:
            self._stop_auto()
            return
        if self.sim_step_idx < len(self.sim_result.frames) - 1:
            self.sim_step_idx += 1
            self._update_sim_verdict()
            self._refresh_visuals(refit=False)
            self._schedule_auto_tick()
        else:
            self._stop_auto()

    def _stop_auto(self) -> None:
        if self._auto_after_id is not None:
            try:
                self.root.after_cancel(self._auto_after_id)
            except tk.TclError:
                pass
            self._auto_after_id = None
        self.auto_btn.configure(text="Auto ▶")

    def on_reset_sim(self) -> None:
        self._stop_auto()
        self.sim_result = None
        self.sim_step_idx = 0
        self.sample_report = None
        self._set_verdict("READY", THEME["pill_bg"], THEME["pill_fg"])
        self._refresh_visuals(refit=False)
        self._refresh_output_text()

    def on_sample_tests(self) -> None:
        self._stop_auto()
        auto = self.get_active_automaton()
        if auto is None:
            return
        samples = generate_sample_tests(auto, max_samples=8)
        lines = [
            f"SAMPLE BATCH TEST ({auto.name})",
            "-" * 60,
            f"Regex: {self.conversion.raw_regex if self.conversion else ''}",
            "",
            f"{'Test String':<18} {'Length':<8} {'Verdict'}",
            "-" * 42,
        ]
        for s, acc in samples:
            disp = EPSILON if s == "" else s
            verdict = "ACCEPTED" if acc else "REJECTED"
            lines.append(f"{disp:<18} {len(s):<8} {verdict}")

        self.sample_report = "\n".join(lines)
        self.output_tab = "sim"
        self._refresh_output_text()
        self._update_pill_highlights()

    # ---- Zoom & Copy ----

    def _zoom_active(self, factor: float) -> None:
        if self.view_mode == "split":
            self.split_graph_canvas.zoom_by(factor)
            self.split_tree_canvas.zoom_by(factor)
        elif self.view_mode in {"graph", "tree", "syntax"}:
            self.single_canvas.zoom_by(factor)

    def _fit_active(self) -> None:
        if self.view_mode == "split":
            self.split_graph_canvas.reset_view()
            self.split_tree_canvas.reset_view()
        elif self.view_mode in {"graph", "tree", "syntax"}:
            self.single_canvas.reset_view()

    def _copy_output(self) -> None:
        content = self.output_text.get("1.0", tk.END).strip()
        if not content:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self.copy_btn.configure(text="Copied!")
        self.root.after(1200, lambda: self.copy_btn.configure(text="Copy"))

    # ------------------------------------------------------------------
    # Refreshers
    # ------------------------------------------------------------------

    def _set_verdict(self, text: str, bg: str, fg: str) -> None:
        self.status_var.set(text)
        self.verdict_pill.configure(bg=bg, fg=fg)

    def _update_sim_verdict(self) -> None:
        if self.sim_result is None:
            self._set_verdict("READY", THEME["pill_bg"], THEME["pill_fg"])
            return
        total = len(self.sim_result.frames) - 1
        if self.sim_step_idx < total:
            self._set_verdict(
                f"STEP {self.sim_step_idx}/{total}", THEME["step_bg"], THEME["step_fg"]
            )
        elif self.sim_result.accepted:
            self._set_verdict("ACCEPTED", THEME["acc_bg"], THEME["acc_fg"])
        else:
            self._set_verdict("REJECTED", THEME["rej_bg"], THEME["rej_fg"])

    def _update_pill_highlights(self) -> None:
        for k, btn in self._stage_buttons.items():
            self._set_pill_active(btn, k == self.stage)
        for k, btn in self._view_buttons.items():
            self._set_pill_active(btn, k == self.view_mode)
        for k, btn in self._out_buttons.items():
            self._set_pill_active(btn, k == self.output_tab)
        self.dead_chk.configure(
            state=tk.DISABLED if self.stage == "nfa" else tk.NORMAL
        )

    def _refresh_all(self, refit: bool = True) -> None:
        self._update_pill_highlights()
        self._refresh_visuals(refit=refit)
        self._refresh_output_text()

    def _current_sim_params(self) -> tuple[Optional[SimulationFrame], bool, Optional[bool]]:
        if self.sim_result is None or not self.sim_result.frames:
            return None, False, None
        idx = max(0, min(self.sim_step_idx, len(self.sim_result.frames) - 1))
        frame = self.sim_result.frames[idx]
        is_final = idx == len(self.sim_result.frames) - 1
        return frame, is_final, self.sim_result.accepted

    def _refresh_visuals(self, refit: bool = True) -> None:
        # Hide all visual containers cleanly
        self.split_pane.pack_forget()
        self.single_canvas.pack_forget()
        self.table_frame.pack_forget()

        auto = self.get_active_automaton()
        if self.conversion is None or auto is None:
            return

        sim_frame, is_final, accepted = self._current_sim_params()

        if self.view_mode == "split":
            self.split_pane.pack(fill=tk.BOTH, expand=True)
            self.split_graph_canvas.title = f"{auto.name} — State Diagram"
            self.split_tree_canvas.title = f"{auto.name} — Transition Tree"
            render_state_graph(
                self.split_graph_canvas, auto, sim_frame, is_final, accepted, refit=refit
            )
            render_automaton_tree(
                self.split_tree_canvas, auto, sim_frame, is_final, accepted, refit=refit
            )
        elif self.view_mode == "graph":
            self.single_canvas.pack(fill=tk.BOTH, expand=True)
            self.single_canvas.title = f"{auto.name} — State Diagram"
            render_state_graph(
                self.single_canvas, auto, sim_frame, is_final, accepted, refit=refit
            )
        elif self.view_mode == "tree":
            self.single_canvas.pack(fill=tk.BOTH, expand=True)
            self.single_canvas.title = f"{auto.name} — Graphical Transition Tree"
            render_automaton_tree(
                self.single_canvas, auto, sim_frame, is_final, accepted, refit=refit
            )
        elif self.view_mode == "syntax":
            self.single_canvas.pack(fill=tk.BOTH, expand=True)
            self.single_canvas.title = "Regex Syntax Tree (AST + Thompson Spans)"
            render_syntax_tree(self.single_canvas, self.conversion.ast, refit=refit)
        elif self.view_mode == "table":
            self.table_frame.pack(fill=tk.BOTH, expand=True)
            self._populate_transition_table(auto)

    def _populate_transition_table(self, auto: Automaton) -> None:
        self.table_tree.delete(*self.table_tree.get_children())
        symbols = list(auto.alphabet) + ([EPSILON] if auto.is_nfa else [])
        cols = ["state", "type"] + [f"sym_{i}" for i in range(len(symbols))] + ["subset"]
        self.table_tree["columns"] = cols

        self.table_tree.heading("state", text="State")
        self.table_tree.column("state", width=75, anchor=tk.CENTER)
        self.table_tree.heading("type", text="Role")
        self.table_tree.column("type", width=90, anchor=tk.CENTER)

        for i, sym in enumerate(symbols):
            cid = f"sym_{i}"
            self.table_tree.heading(cid, text=sym)
            self.table_tree.column(cid, width=85, anchor=tk.CENTER)

        self.table_tree.heading("subset", text="Subset / Group")
        self.table_tree.column("subset", width=210, anchor=tk.W)

        for st in auto.states:
            is_s = st == auto.start_state
            is_a = st in auto.accept_states
            role = "→* Both" if (is_s and is_a) else ("→ Start" if is_s else ("* Accept" if is_a else "—"))
            row_vals = [st, role]
            for sym in symbols:
                dsts = sorted(auto.transitions.get((st, sym), set()))
                row_vals.append(", ".join(dsts) if dsts else "—")
            row_vals.append(auto.state_subsets.get(st, ""))
            self.table_tree.insert("", tk.END, values=row_vals)

    def _refresh_output_text(self) -> None:
        if self.conversion is None:
            return

        if self.output_tab == "sim":
            parts: List[str] = []
            if self.sample_report:
                parts.append(self.sample_report)
            if self.sim_result is not None:
                parts.append(self.sim_result.trace_text)
            if not parts:
                text = (
                    "SIMULATION OUTPUT\n"
                    + "-" * 60
                    + "\nEnter a test string above and click 'Simulate', 'Step ▶', or 'Sample Tests'."
                )
            else:
                text = "\n\n".join(parts)
        else:
            text = self.conversion.manual_steps.get(
                self.output_tab, self.conversion.manual_steps["all"]
            )
            if self.output_tab == "all" and self.sim_result is not None:
                text = text + "\n\n" + self.sim_result.trace_text

        self.output_text.configure(state=tk.NORMAL)
        self.output_text.delete("1.0", tk.END)
        for line in text.splitlines():
            tag = None
            if line.startswith("PHASE ") or line.startswith("SIMULATION TRACE") or line.startswith("SAMPLE BATCH"):
                tag = "phase_header"
            elif line.startswith("----"):
                tag = "divider"
            elif line.startswith("Step ") or line.startswith("Expanding ") or line.startswith("0-Equiv") or "Equivalence Partition" in line:
                tag = "step_title"
            elif "ACCEPTED" in line:
                tag = "accepted"
            elif "REJECTED" in line:
                tag = "rejected"

            if tag:
                self.output_text.insert(tk.END, line + "\n", tag)
            else:
                self.output_text.insert(tk.END, line + "\n")
        self.output_text.configure(state=tk.DISABLED)
