"""
visualizer.py — Member 2/3: Interactive Vector Graph & Graphical Tree Visualizer
================================================================================
Provides a zoomable, pannable Tkinter Canvas widget (`InteractiveCanvas`) and
three clean vector renderers:
  1. `render_state_graph`    — Left-to-right layered Finite Automaton diagram
  2. `render_automaton_tree` — Top-down graphical Transition Tree of the FA
                               with `↻ state` loop/merge reference leaves
  3. `render_syntax_tree`    — Top-down Regex AST Tree annotated with each
                               node's Thompson NFA fragment [q_s → q_f]
"""

from __future__ import annotations

import math
import tkinter as tk
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

from automata_engine import EPSILON, ASTNode, Automaton, _state_sort_key
from simulator import SimulationFrame


# Minimalistic color palette
PALETTE = {
    "bg": "#FFFFFF",
    "grid": "#F1F5F9",
    "badge_bg": "#F1F5F9",
    "badge_fg": "#475569",
    "edge": "#64748B",
    "edge_active": "#F59E0B",
    "edge_text": "#1E293B",
    "edge_pill": "#FFFFFF",
    "edge_pill_border": "#E2E8F0",
    "node_fill": "#FFFFFF",
    "node_border": "#334155",
    "node_start_tint": "#EFF6FF",
    "node_accept_tint": "#F0FDF4",
    "node_dead_fill": "#F8FAFC",
    "node_dead_border": "#94A3B8",
    "active_step_fill": "#DBEAFE",
    "active_step_border": "#2563EB",
    "active_acc_fill": "#D1FAE5",
    "active_acc_border": "#059669",
    "active_rej_fill": "#FEE2E2",
    "active_rej_border": "#DC2626",
    "ref_fill": "#F8FAFC",
    "ref_border": "#94A3B8",
    "ast_op_fill": "#EEF2FF",
    "ast_op_border": "#4F46E5",
    "ast_sym_fill": "#ECFDF5",
    "ast_sym_border": "#059669",
    "ast_span_bg": "#F1F5F9",
    "ast_span_fg": "#475569",
}


class InteractiveCanvas(tk.Frame):
    """Zoomable, pannable vector canvas with world-to-screen transforms and auto-fit."""

    def __init__(self, master: tk.Misc, title: str = "", **kwargs) -> None:
        super().__init__(master, bg=PALETTE["bg"], **kwargs)
        self.title = title
        self.canvas = tk.Canvas(
            self,
            bg=PALETTE["bg"],
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.zoom: float = 1.0
        self.pan_x: float = 0.0
        self.pan_y: float = 0.0
        self.world_bbox: Tuple[float, float, float, float] = (0.0, 0.0, 400.0, 300.0)
        self._draw_fn: Optional[Callable[["InteractiveCanvas"], None]] = None
        self._user_adjusted: bool = False
        self._drag_last: Optional[Tuple[int, int]] = None

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._wheel_zoom(e, 1.12))
        self.canvas.bind("<Button-5>", lambda e: self._wheel_zoom(e, 1 / 1.12))
        self.canvas.bind("<Double-Button-1>", lambda _e: self.reset_view())
        self.canvas.bind("<Configure>", self._on_configure)

    def set_scene(
        self,
        bbox: Tuple[float, float, float, float],
        draw_fn: Callable[["InteractiveCanvas"], None],
        refit: bool = True,
    ) -> None:
        self.world_bbox = bbox
        self._draw_fn = draw_fn
        if refit or not self._user_adjusted:
            self._user_adjusted = False
            self.fit_to_view(redraw=False)
        self.redraw()

    def reset_view(self) -> None:
        self._user_adjusted = False
        self.fit_to_view(redraw=True)

    def zoom_by(self, factor: float) -> None:
        w = max(1, self.canvas.winfo_width())
        h = max(1, self.canvas.winfo_height())
        self._zoom_around(w / 2.0, h / 2.0, factor)

    def fit_to_view(self, redraw: bool = True) -> None:
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 20 or ch < 20:
            cw, ch = 640, 420

        min_x, min_y, max_x, max_y = self.world_bbox
        bw = max(40.0, max_x - min_x)
        bh = max(40.0, max_y - min_y)
        pad = 38.0
        avail_w = max(40.0, cw - 2 * pad)
        avail_h = max(40.0, ch - 2 * pad)

        self.zoom = max(0.35, min(1.85, min(avail_w / bw, avail_h / bh)))
        cx_world = (min_x + max_x) / 2.0
        cy_world = (min_y + max_y) / 2.0
        self.pan_x = cw / 2.0 - cx_world * self.zoom
        self.pan_y = (ch + 16.0) / 2.0 - cy_world * self.zoom
        if redraw:
            self.redraw()

    def redraw(self) -> None:
        self.canvas.delete("all")
        if self._draw_fn is not None:
            self._draw_fn(self)
        self._draw_title_badge()

    def _draw_title_badge(self) -> None:
        if not self.title:
            return
        pad_x, pad_y = 10, 8
        tw = max(80, len(self.title) * 7 + 18)
        self.create_round_rect_screen(
            pad_x,
            pad_y,
            pad_x + tw,
            pad_y + 24,
            radius=7,
            fill=PALETTE["badge_bg"],
            outline="#E2E8F0",
            width=1,
        )
        self.canvas.create_text(
            pad_x + tw / 2,
            pad_y + 12,
            text=self.title,
            fill=PALETTE["badge_fg"],
            font=("Segoe UI Semibold", 9),
        )

    # ---- Coordinate & geometry helpers ----

    def to_screen(self, wx: float, wy: float) -> Tuple[float, float]:
        return wx * self.zoom + self.pan_x, wy * self.zoom + self.pan_y

    def font_size(self, base_pt: int) -> int:
        return max(7, min(20, int(round(base_pt * self.zoom))))

    def create_round_rect_screen(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        radius: float = 8,
        **kwargs,
    ) -> int:
        r = min(radius, abs(x2 - x1) / 2.0, abs(y2 - y1) / 2.0)
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return self.canvas.create_polygon(points, smooth=True, **kwargs)

    def draw_pill_label(self, wx: float, wy: float, text: str, active: bool = False) -> None:
        sx, sy = self.to_screen(wx, wy)
        fs = self.font_size(9)
        pad_x = max(5.0, 6.0 * self.zoom)
        pad_y = max(3.0, 3.0 * self.zoom)
        w = max(16.0, len(text) * fs * 0.68 + pad_x * 2)
        h = fs + pad_y * 2 + 2
        fill = "#FEF3C7" if active else PALETTE["edge_pill"]
        outline = PALETTE["edge_active"] if active else PALETTE["edge_pill_border"]
        self.create_round_rect_screen(
            sx - w / 2,
            sy - h / 2,
            sx + w / 2,
            sy + h / 2,
            radius=max(4.0, 6.0 * self.zoom),
            fill=fill,
            outline=outline,
            width=1,
        )
        self.canvas.create_text(
            sx,
            sy,
            text=text,
            fill="#92400E" if active else PALETTE["edge_text"],
            font=("Consolas", fs, "bold" if active else "normal"),
        )

    def draw_quad_bezier_arrow(
        self,
        p0: Tuple[float, float],
        ctrl: Tuple[float, float],
        p2: Tuple[float, float],
        label: str,
        active: bool = False,
        label_t: float = 0.5,
    ) -> None:
        pts: List[float] = []
        steps = 22
        for i in range(steps + 1):
            t = i / steps
            mt = 1.0 - t
            wx = mt * mt * p0[0] + 2 * mt * t * ctrl[0] + t * t * p2[0]
            wy = mt * mt * p0[1] + 2 * mt * t * ctrl[1] + t * t * p2[1]
            sx, sy = self.to_screen(wx, wy)
            pts.extend([sx, sy])

        color = PALETTE["edge_active"] if active else PALETTE["edge"]
        width = max(1.4, (2.7 if active else 1.55) * self.zoom)
        self.canvas.create_line(
            *pts,
            fill=color,
            width=width,
            arrow=tk.LAST,
            arrowshape=(max(6, 9 * self.zoom), max(8, 11 * self.zoom), max(3, 4 * self.zoom)),
            capstyle=tk.ROUND,
        )
        mt = 1.0 - label_t
        lx = mt * mt * p0[0] + 2 * mt * label_t * ctrl[0] + label_t * label_t * p2[0]
        ly = mt * mt * p0[1] + 2 * mt * label_t * ctrl[1] + label_t * label_t * p2[1]
        self.draw_pill_label(lx, ly, label, active=active)

    def draw_straight_arrow(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        label: str = "",
        active: bool = False,
        label_pos: float = 0.5,
    ) -> None:
        sx0, sy0 = self.to_screen(p0[0], p0[1])
        sx1, sy1 = self.to_screen(p1[0], p1[1])
        color = PALETTE["edge_active"] if active else PALETTE["edge"]
        width = max(1.4, (2.7 if active else 1.55) * self.zoom)
        self.canvas.create_line(
            sx0,
            sy0,
            sx1,
            sy1,
            fill=color,
            width=width,
            arrow=tk.LAST,
            arrowshape=(max(6, 9 * self.zoom), max(8, 11 * self.zoom), max(3, 4 * self.zoom)),
            capstyle=tk.ROUND,
        )
        if label:
            lx = p0[0] + (p1[0] - p0[0]) * label_pos
            ly = p0[1] + (p1[1] - p0[1]) * label_pos
            self.draw_pill_label(lx, ly, label, active=active)

    # ---- Mouse interactions ----

    def _on_press(self, event: tk.Event) -> None:
        self._drag_last = (event.x, event.y)

    def _on_drag(self, event: tk.Event) -> None:
        if self._drag_last is None:
            return
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        self.pan_x += dx
        self.pan_y += dy
        self._user_adjusted = True
        self.redraw()

    def _on_release(self, _event: tk.Event) -> None:
        self._drag_last = None

    def _on_wheel(self, event: tk.Event) -> None:
        factor = 1.12 if event.delta > 0 else 1 / 1.12
        self._zoom_around(event.x, event.y, factor)

    def _wheel_zoom(self, event: tk.Event, factor: float) -> None:
        self._zoom_around(event.x, event.y, factor)

    def _zoom_around(self, sx: float, sy: float, factor: float) -> None:
        new_zoom = max(0.32, min(2.8, self.zoom * factor))
        if abs(new_zoom - self.zoom) < 1e-4:
            return
        wx = (sx - self.pan_x) / self.zoom
        wy = (sy - self.pan_y) / self.zoom
        self.zoom = new_zoom
        self.pan_x = sx - wx * self.zoom
        self.pan_y = sy - wy * self.zoom
        self._user_adjusted = True
        self.redraw()

    def _on_configure(self, _event: tk.Event) -> None:
        if not self._user_adjusted and self._draw_fn is not None:
            self.fit_to_view(redraw=True)


# ---------------------------------------------------------------------------
# Helper: State Styling
# ---------------------------------------------------------------------------


def _state_colors(
    state: str,
    automaton: Automaton,
    sim_frame: Optional[SimulationFrame],
    is_final: bool,
    accepted: Optional[bool],
) -> Tuple[str, str, int]:
    """Return (fill, border, border_width) for a state circle."""
    active = sim_frame is not None and state in sim_frame.active_states
    if active:
        if is_final and accepted is True:
            return PALETTE["active_acc_fill"], PALETTE["active_acc_border"], 3
        if is_final and accepted is False:
            return PALETTE["active_rej_fill"], PALETTE["active_rej_border"], 3
        return PALETTE["active_step_fill"], PALETTE["active_step_border"], 3

    if state == "Φ":
        return PALETTE["node_dead_fill"], PALETTE["node_dead_border"], 1
    if state in automaton.accept_states:
        return PALETTE["node_accept_tint"], PALETTE["node_border"], 2
    if state == automaton.start_state:
        return PALETTE["node_start_tint"], PALETTE["node_border"], 2
    return PALETTE["node_fill"], PALETTE["node_border"], 2


def _draw_state_circle(
    ic: InteractiveCanvas,
    wx: float,
    wy: float,
    radius: float,
    label: str,
    is_accept: bool,
    fill: str,
    border: str,
    border_w: int,
) -> None:
    sx, sy = ic.to_screen(wx, wy)
    sr = radius * ic.zoom
    ic.canvas.create_oval(
        sx - sr,
        sy - sr,
        sx + sr,
        sy + sr,
        fill=fill,
        outline=border,
        width=max(1.2, border_w * ic.zoom),
    )
    if is_accept:
        inner_r = max(3.0, (radius - 4.8) * ic.zoom)
        ic.canvas.create_oval(
            sx - inner_r,
            sy - inner_r,
            sx + inner_r,
            sy + inner_r,
            fill="",
            outline=border,
            width=max(1.0, 1.4 * ic.zoom),
        )
    fs = ic.font_size(10 if len(label) <= 3 else 8)
    ic.canvas.create_text(
        sx,
        sy,
        text=label,
        fill="#0F172A",
        font=("Segoe UI Semibold", fs),
    )


def _group_merged_edges(
    automaton: Automaton,
) -> Dict[Tuple[str, str], Set[str]]:
    """Aggregate parallel transitions (u, sym, v) into {(u, v): {sym1, sym2, ...}}."""
    merged: Dict[Tuple[str, str], Set[str]] = {}
    for (u, sym), dsts in automaton.transitions.items():
        for v in dsts:
            merged.setdefault((u, v), set()).add(sym)
    return merged


def _format_sym_set(syms: Set[str]) -> str:
    ordered = sorted(syms, key=lambda s: (0 if s == EPSILON else 1, s))
    return ", ".join(ordered)


def _edge_is_active(
    u: str, v: str, syms: Set[str], sim_frame: Optional[SimulationFrame]
) -> bool:
    if sim_frame is None:
        return False
    return any((u, s, v) in sim_frame.active_edges for s in syms)


# ---------------------------------------------------------------------------
# Renderer 1: Layered State Graph Diagram
# ---------------------------------------------------------------------------


def _compute_state_graph_layout(
    automaton: Automaton, merged: Dict[Tuple[str, str], Set[str]]
) -> Dict[str, Tuple[float, float]]:
    """
    Compute clean left-to-right coordinates using DFS back-edge removal and
    longest-path forward-DAG column assignment.
    """
    adj: Dict[str, List[str]] = {s: [] for s in automaton.states}
    for (u, v) in merged:
        if u != v and u in adj:
            adj[u].append(v)
    for u in adj:
        adj[u].sort(
            key=lambda v: (
                1 if v == "Φ" else 0,
                0 if EPSILON in merged.get((u, v), set()) else 1,
                _state_sort_key(v),
            )
        )

    visited: Set[str] = set()
    on_stack: Set[str] = set()
    post_order: List[str] = []
    dag_edges: Set[Tuple[str, str]] = set()

    def dfs(u: str) -> None:
        visited.add(u)
        on_stack.add(u)
        for v in adj.get(u, []):
            if v not in visited:
                dag_edges.add((u, v))
                dfs(v)
            elif v not in on_stack:
                dag_edges.add((u, v))
        on_stack.remove(u)
        post_order.append(u)

    if automaton.start_state in adj:
        dfs(automaton.start_state)
    for st in automaton.states:
        if st not in visited:
            dfs(st)

    topo = list(reversed(post_order))
    topo_idx = {s: i for i, s in enumerate(topo)}
    # Keep only forward edges consistent with topological order
    fwd_edges: Dict[str, List[str]] = {s: [] for s in automaton.states}
    for (u, v) in dag_edges:
        if topo_idx[u] < topo_idx[v]:
            fwd_edges[u].append(v)

    col: Dict[str, int] = {s: 0 for s in automaton.states}
    for u in topo:
        for v in fwd_edges[u]:
            if col[v] < col[u] + 1:
                col[v] = col[u] + 1

    columns: Dict[int, List[str]] = {}
    for st in topo:
        columns.setdefault(col[st], []).append(st)

    col_spacing = 138.0
    row_spacing = 98.0
    pos: Dict[str, Tuple[float, float]] = {}
    for c_idx in sorted(columns):
        group = columns[c_idx]
        total_h = (len(group) - 1) * row_spacing
        y_start = -total_h / 2.0
        for r_idx, st in enumerate(group):
            pos[st] = (95.0 + c_idx * col_spacing, y_start + r_idx * row_spacing)

    return pos


def render_state_graph(
    ic: InteractiveCanvas,
    automaton: Automaton,
    sim_frame: Optional[SimulationFrame] = None,
    is_final: bool = False,
    accepted: Optional[bool] = None,
    refit: bool = True,
) -> None:
    """Render a Finite Automaton as an interactive layered state transition diagram."""
    merged = _group_merged_edges(automaton)
    pos = _compute_state_graph_layout(automaton, merged)
    R = 24.0

    # Compute world bounding box including loops/skip arcs
    xs = [p[0] for p in pos.values()] or [100.0]
    ys = [p[1] for p in pos.values()] or [0.0]
    bbox = (min(xs) - 75.0, min(ys) - 92.0, max(xs) + 65.0, max(ys) + 92.0)

    def draw(canvas_obj: InteractiveCanvas) -> None:
        # Incoming start arrow
        if automaton.start_state in pos:
            sx, sy = pos[automaton.start_state]
            canvas_obj.draw_straight_arrow(
                (sx - R - 38.0, sy),
                (sx - R - 2.0, sy),
                label="",
                active=False,
            )
            tx, ty = canvas_obj.to_screen(sx - R - 42.0, sy - 10.0)
            canvas_obj.canvas.create_text(
                tx,
                ty,
                text="start",
                fill=PALETTE["badge_fg"],
                font=("Segoe UI", canvas_obj.font_size(8)),
            )

        # Draw edges first so circles sit cleanly on top
        for (u, v), syms in sorted(
            merged.items(), key=lambda kv: (_state_sort_key(kv[0][0]), _state_sort_key(kv[0][1]))
        ):
            if u not in pos or v not in pos:
                continue
            label = _format_sym_set(syms)
            active = _edge_is_active(u, v, syms, sim_frame)
            x1, y1 = pos[u]
            x2, y2 = pos[v]

            if u == v:
                # Self-loop above state
                p0 = (x1 - 12.0, y1 - R + 2.0)
                ctrl = (x1, y1 - R - 58.0)
                p2 = (x1 + 12.0, y1 - R + 2.0)
                # Smooth loop using two quadratic arcs or multi-point curve
                loop_pts: List[float] = []
                c1 = (x1 - 30.0, y1 - R - 46.0)
                c2 = (x1 + 30.0, y1 - R - 46.0)
                steps = 22
                for i in range(steps + 1):
                    t = i / steps
                    mt = 1.0 - t
                    wx = (
                        mt**3 * p0[0]
                        + 3 * mt**2 * t * c1[0]
                        + 3 * mt * t**2 * c2[0]
                        + t**3 * p2[0]
                    )
                    wy = (
                        mt**3 * p0[1]
                        + 3 * mt**2 * t * c1[1]
                        + 3 * mt * t**2 * c2[1]
                        + t**3 * p2[1]
                    )
                    sx, sy = canvas_obj.to_screen(wx, wy)
                    loop_pts.extend([sx, sy])
                color = PALETTE["edge_active"] if active else PALETTE["edge"]
                width = max(1.4, (2.7 if active else 1.55) * canvas_obj.zoom)
                canvas_obj.canvas.create_line(
                    *loop_pts,
                    fill=color,
                    width=width,
                    arrow=tk.LAST,
                    arrowshape=(
                        max(6, 9 * canvas_obj.zoom),
                        max(8, 11 * canvas_obj.zoom),
                        max(3, 4 * canvas_obj.zoom),
                    ),
                )
                canvas_obj.draw_pill_label(x1, y1 - R - 38.0, label, active=active)
                continue

            dx = x2 - x1
            dy = y2 - y1
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            has_reverse = (v, u) in merged

            if has_reverse:
                # Offset perpendicular to separate bidirectional edges
                nx, ny = -uy, ux
                offset = 34.0
                midx = (x1 + x2) / 2.0 + nx * offset
                midy = (y1 + y2) / 2.0 + ny * offset
                p0 = _circle_exit(x1, y1, R, midx, midy)
                p2 = _circle_exit(x2, y2, R, midx, midy)
                canvas_obj.draw_quad_bezier_arrow(p0, (midx, midy), p2, label, active=active)
            elif x2 > x1 and abs(x2 - x1) <= 155.0:
                # Adjacent forward column -> clean straight line
                p0 = (x1 + ux * R, y1 + uy * R)
                p1 = (x2 - ux * (R + 2.0), y2 - uy * (R + 2.0))
                canvas_obj.draw_straight_arrow(p0, p1, label, active=active)
            elif x2 > x1:
                # Forward skip arc -> curve above
                span = max(1.0, (x2 - x1) / 138.0)
                ctrl_x = (x1 + x2) / 2.0
                ctrl_y = min(y1, y2) - (42.0 + 14.0 * span)
                p0 = _circle_exit(x1, y1, R, ctrl_x, ctrl_y)
                p2 = _circle_exit(x2, y2, R, ctrl_x, ctrl_y)
                canvas_obj.draw_quad_bezier_arrow(p0, (ctrl_x, ctrl_y), p2, label, active=active)
            else:
                # Backward or same-column arc -> curve below / side
                span = max(1.0, abs(x1 - x2) / 138.0)
                if abs(x1 - x2) < 15.0:
                    ctrl_x = x1 + 52.0
                    ctrl_y = (y1 + y2) / 2.0
                else:
                    ctrl_x = (x1 + x2) / 2.0
                    ctrl_y = max(y1, y2) + (50.0 + 16.0 * span)
                p0 = _circle_exit(x1, y1, R, ctrl_x, ctrl_y)
                p2 = _circle_exit(x2, y2, R, ctrl_x, ctrl_y)
                canvas_obj.draw_quad_bezier_arrow(p0, (ctrl_x, ctrl_y), p2, label, active=active)

        # Draw state circles
        for st in automaton.states:
            wx, wy = pos[st]
            fill, border, bw = _state_colors(st, automaton, sim_frame, is_final, accepted)
            _draw_state_circle(
                canvas_obj,
                wx,
                wy,
                R,
                st,
                is_accept=st in automaton.accept_states,
                fill=fill,
                border=border,
                border_w=bw,
            )

    ic.set_scene(bbox, draw, refit=refit)


def _circle_exit(cx: float, cy: float, r: float, tx: float, ty: float) -> Tuple[float, float]:
    dx = tx - cx
    dy = ty - cy
    d = math.hypot(dx, dy) or 1.0
    return cx + (dx / d) * r, cy + (dy / d) * r


# ---------------------------------------------------------------------------
# Renderer 2: Graphical Automaton Transition Tree
# ---------------------------------------------------------------------------


@dataclass
class _TreeItem:
    state: str
    edge_label: str = ""
    raw_syms: Set[str] = field(default_factory=set)
    parent_state: str = ""
    is_ref: bool = False
    children: List["_TreeItem"] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0
    width: float = 82.0


def _build_automaton_tree(automaton: Automaton) -> _TreeItem:
    """
    Build a BFS spanning transition tree rooted at `automaton.start_state`.
    First visit of a state becomes an expandable tree node; subsequent visits to
    already-placed states become compact `↻ state` reference leaves.
    """
    merged = _group_merged_edges(automaton)
    outgoing: Dict[str, List[Tuple[str, Set[str]]]] = {s: [] for s in automaton.states}
    for (u, v), syms in merged.items():
        if u in outgoing:
            outgoing[u].append((v, syms))

    root = _TreeItem(state=automaton.start_state, is_ref=False)
    claimed: Set[str] = {automaton.start_state}
    queue: deque[_TreeItem] = deque([root])

    while queue:
        node = queue.popleft()
        edges = outgoing.get(node.state, [])
        # Put newly discovered states before back-references, then sort by label/state
        edges_sorted = sorted(
            edges,
            key=lambda item: (
                1 if item[0] in claimed else 0,
                1 if item[0] == "Φ" else 0,
                _state_sort_key(item[0]),
            ),
        )
        for target, syms in edges_sorted:
            lbl = _format_sym_set(syms)
            if target not in claimed:
                claimed.add(target)
                child = _TreeItem(
                    state=target,
                    edge_label=lbl,
                    raw_syms=set(syms),
                    parent_state=node.state,
                    is_ref=False,
                )
                node.children.append(child)
                queue.append(child)
            else:
                ref_leaf = _TreeItem(
                    state=target,
                    edge_label=lbl,
                    raw_syms=set(syms),
                    parent_state=node.state,
                    is_ref=True,
                )
                node.children.append(ref_leaf)

    return root


def _layout_tree(root: _TreeItem, leaf_w: float = 88.0, level_h: float = 92.0) -> Tuple[float, float, float, float]:
    """Compute tidy top-down (x, y) coordinates and return world bounding box."""

    def measure(node: _TreeItem) -> float:
        if not node.children:
            node.width = leaf_w
            return node.width
        total = sum(measure(c) for c in node.children)
        node.width = max(leaf_w, total)
        return node.width

    bounds = [float("inf"), float("inf"), float("-inf"), float("-inf")]

    def assign(node: _TreeItem, left: float, depth: int) -> None:
        node.x = left + node.width / 2.0
        node.y = 48.0 + depth * level_h
        bounds[0] = min(bounds[0], node.x - 45.0)
        bounds[1] = min(bounds[1], node.y - 36.0)
        bounds[2] = max(bounds[2], node.x + 45.0)
        bounds[3] = max(bounds[3], node.y + 40.0)

        curr_x = left
        for child in node.children:
            assign(child, curr_x, depth + 1)
            curr_x += child.width

    measure(root)
    assign(root, 0.0, 0)
    return bounds[0], bounds[1], bounds[2], bounds[3]


def render_automaton_tree(
    ic: InteractiveCanvas,
    automaton: Automaton,
    sim_frame: Optional[SimulationFrame] = None,
    is_final: bool = False,
    accepted: Optional[bool] = None,
    refit: bool = True,
) -> None:
    """Render the generated Automaton as a top-down graphical Transition Tree."""
    root = _build_automaton_tree(automaton)
    bbox = _layout_tree(root, leaf_w=88.0, level_h=94.0)
    R = 20.0

    def draw(canvas_obj: InteractiveCanvas) -> None:
        # Draw edges first
        def draw_edges(node: _TreeItem) -> None:
            for child in node.children:
                active = _edge_is_active(
                    node.state, child.state, child.raw_syms, sim_frame
                )
                p0 = (node.x, node.y + R)
                end_y = child.y - (13.0 if child.is_ref else R)
                p1 = (child.x, end_y)
                canvas_obj.draw_straight_arrow(
                    p0, p1, label=child.edge_label, active=active, label_pos=0.52
                )
                draw_edges(child)

        # Draw nodes on top
        def draw_nodes(node: _TreeItem) -> None:
            fill, border, bw = _state_colors(
                node.state, automaton, sim_frame, is_final, accepted
            )
            if node.is_ref:
                # Compact pill indicating loop/merge back to primary state node
                sx, sy = canvas_obj.to_screen(node.x, node.y)
                pw = max(36.0, (36.0 + len(node.state) * 6.0) * canvas_obj.zoom)
                ph = 24.0 * canvas_obj.zoom
                is_acc = node.state in automaton.accept_states
                canvas_obj.create_round_rect_screen(
                    sx - pw / 2,
                    sy - ph / 2,
                    sx + pw / 2,
                    sy + ph / 2,
                    radius=max(5.0, 10.0 * canvas_obj.zoom),
                    fill=fill if fill != PALETTE["node_fill"] else PALETTE["ref_fill"],
                    outline=border if bw > 2 else PALETTE["ref_border"],
                    width=max(1.2, bw * canvas_obj.zoom * 0.8),
                    dash=(4, 3),
                )
                tag = f"↻ {node.state}{'*' if is_acc else ''}"
                canvas_obj.canvas.create_text(
                    sx,
                    sy,
                    text=tag,
                    fill="#334155",
                    font=("Segoe UI Semibold", canvas_obj.font_size(9)),
                )
            else:
                _draw_state_circle(
                    canvas_obj,
                    node.x,
                    node.y,
                    R,
                    node.state,
                    is_accept=node.state in automaton.accept_states,
                    fill=fill,
                    border=border,
                    border_w=bw,
                )
                if node.state == automaton.start_state:
                    sx, sy = canvas_obj.to_screen(node.x, node.y - R - 11.0)
                    canvas_obj.canvas.create_text(
                        sx,
                        sy,
                        text="START",
                        fill="#2563EB",
                        font=("Segoe UI Bold", canvas_obj.font_size(7)),
                    )

            for child in node.children:
                draw_nodes(child)

        draw_edges(root)
        draw_nodes(root)

    ic.set_scene(bbox, draw, refit=refit)


# ---------------------------------------------------------------------------
# Renderer 3: Regex Construction / Syntax Tree (AST + Thompson Spans)
# ---------------------------------------------------------------------------


@dataclass
class _ASTVisual:
    node: ASTNode
    children: List["_ASTVisual"] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0
    width: float = 96.0


def _wrap_ast(node: ASTNode) -> _ASTVisual:
    return _ASTVisual(node=node, children=[_wrap_ast(c) for c in node.children])


def render_syntax_tree(
    ic: InteractiveCanvas, ast_root: ASTNode, refit: bool = True
) -> None:
    """Render the Regex AST annotated with each node's Thompson [q_start → q_accept] span."""
    vis_root = _wrap_ast(ast_root)

    def measure(v: _ASTVisual) -> float:
        if not v.children:
            v.width = 96.0
            return v.width
        v.width = max(96.0, sum(measure(c) for c in v.children))
        return v.width

    bounds = [float("inf"), float("inf"), float("-inf"), float("-inf")]

    def assign(v: _ASTVisual, left: float, depth: int) -> None:
        v.x = left + v.width / 2.0
        v.y = 48.0 + depth * 96.0
        bounds[0] = min(bounds[0], v.x - 52.0)
        bounds[1] = min(bounds[1], v.y - 34.0)
        bounds[2] = max(bounds[2], v.x + 52.0)
        bounds[3] = max(bounds[3], v.y + 52.0)

        curr_x = left
        for c in v.children:
            assign(c, curr_x, depth + 1)
            curr_x += c.width

    measure(vis_root)
    assign(vis_root, 0.0, 0)
    bbox = (bounds[0], bounds[1], bounds[2], bounds[3])

    def draw(canvas_obj: InteractiveCanvas) -> None:
        def draw_edges(v: _ASTVisual) -> None:
            for c in v.children:
                canvas_obj.draw_straight_arrow(
                    (v.x, v.y + 18.0), (c.x, c.y - 19.0), label="", active=False
                )
                draw_edges(c)

        def draw_nodes(v: _ASTVisual) -> None:
            is_leaf = v.node.op in {"SYM", "EPS"}
            fill = PALETTE["ast_sym_fill"] if is_leaf else PALETTE["ast_op_fill"]
            border = PALETTE["ast_sym_border"] if is_leaf else PALETTE["ast_op_border"]

            sx, sy = canvas_obj.to_screen(v.x, v.y)
            r = 18.0 * canvas_obj.zoom
            canvas_obj.canvas.create_oval(
                sx - r,
                sy - r,
                sx + r,
                sy + r,
                fill=fill,
                outline=border,
                width=max(1.4, 2.0 * canvas_obj.zoom),
            )
            lbl = v.node.label()
            canvas_obj.canvas.create_text(
                sx,
                sy,
                text=lbl,
                fill="#0F172A",
                font=("Consolas", canvas_obj.font_size(11), "bold"),
            )

            # NFA fragment span badge underneath node
            if v.node.nfa_start and v.node.nfa_accept:
                span_txt = f"{v.node.nfa_start}→{v.node.nfa_accept}"
                pw = max(48.0, (len(span_txt) * 6.5 + 14.0) * canvas_obj.zoom)
                ph = 16.0 * canvas_obj.zoom
                by = sy + r + 11.0 * canvas_obj.zoom
                canvas_obj.create_round_rect_screen(
                    sx - pw / 2,
                    by - ph / 2,
                    sx + pw / 2,
                    by + ph / 2,
                    radius=max(4.0, 6.0 * canvas_obj.zoom),
                    fill=PALETTE["ast_span_bg"],
                    outline="#E2E8F0",
                    width=1,
                )
                canvas_obj.canvas.create_text(
                    sx,
                    by,
                    text=span_txt,
                    fill=PALETTE["ast_span_fg"],
                    font=("Consolas", canvas_obj.font_size(8)),
                )

            for c in v.children:
                draw_nodes(c)

        draw_edges(vis_root)
        draw_nodes(vis_root)

    ic.set_scene(bbox, draw, refit=refit)
