"""
simulator.py — Member 2: Interactive & Batch String Simulator
==============================================================
Simulates an input string character-by-character on any Automaton (ε-NFA, DFA,
or Minimized DFA), producing:
  - Step-by-step SimulationFrames (active states + highlighted edges)
  - Detailed textual simulation trace for the output window
  - Automated BFS sample test string generator (accepted & rejected cases)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, List, Optional, Set, Tuple

from automata_engine import EPSILON, Automaton, _format_state_set, _state_sort_key


@dataclass
class SimulationFrame:
    """Snapshot of the automaton configuration at a given simulation step."""

    step_index: int
    char_index: int  # -1 before reading any symbol
    symbol: Optional[str]
    active_states: Set[str]
    active_edges: Set[Tuple[str, str, str]]  # (src, sym_or_eps, dst)
    description: str


@dataclass
class SimulationResult:
    """Full step-by-step trace and final acceptance verdict for an input string."""

    input_string: str
    display_string: str
    accepted: bool
    frames: List[SimulationFrame]
    trace_text: str


def epsilon_closure_with_edges(
    automaton: Automaton, seed_states: Iterable[str]
) -> Tuple[Set[str], Set[Tuple[str, str, str]]]:
    """
    Compute ε-closure of `seed_states` while recording all ε-edges traversed.
    """
    closure: Set[str] = set(seed_states)
    edges: Set[Tuple[str, str, str]] = set()
    queue: deque[str] = deque(sorted(closure, key=_state_sort_key))

    while queue:
        curr = queue.popleft()
        for nxt in sorted(automaton.transitions.get((curr, EPSILON), set()), key=_state_sort_key):
            edges.add((curr, EPSILON, nxt))
            if nxt not in closure:
                closure.add(nxt)
                queue.append(nxt)

    return closure, edges


def simulate_automaton(automaton: Automaton, raw_input: str) -> SimulationResult:
    """Simulate `raw_input` on `automaton`, returning all step frames and trace text."""
    text = "" if raw_input == EPSILON else raw_input
    display_str = EPSILON if text == "" else text

    frames: List[SimulationFrame] = []

    if automaton.is_nfa:
        start_states, start_edges = epsilon_closure_with_edges(
            automaton, {automaton.start_state}
        )
        desc0 = (
            f"Start at {automaton.start_state}; "
            f"ε-closure({{{automaton.start_state}}}) = {_format_state_set(start_states)}"
        )
    else:
        start_states = {automaton.start_state}
        start_edges = set()
        desc0 = f"Start at initial state {automaton.start_state}"

    frames.append(
        SimulationFrame(
            step_index=0,
            char_index=-1,
            symbol=None,
            active_states=start_states,
            active_edges=start_edges,
            description=desc0,
        )
    )

    curr_states = set(start_states)
    for idx, ch in enumerate(text):
        direct_edges: Set[Tuple[str, str, str]] = set()
        direct_targets: Set[str] = set()

        for u in sorted(curr_states, key=_state_sort_key):
            for v in sorted(automaton.transitions.get((u, ch), set()), key=_state_sort_key):
                direct_edges.add((u, ch, v))
                direct_targets.add(v)

        if automaton.is_nfa:
            next_states, eps_edges = epsilon_closure_with_edges(automaton, direct_targets)
            step_edges = direct_edges | eps_edges
            if ch not in automaton.alphabet:
                desc = (
                    f"Read '{ch}' (not in Σ={_format_state_set(automaton.alphabet)}) "
                    f"-> active states = ∅"
                )
            elif not direct_targets:
                desc = f"Read '{ch}' from {_format_state_set(curr_states)} -> move = ∅ (stuck)"
            else:
                desc = (
                    f"Read '{ch}': move({_format_state_set(curr_states)}, '{ch}') = "
                    f"{_format_state_set(direct_targets)} -> ε-closure = {_format_state_set(next_states)}"
                )
        else:
            next_states = direct_targets
            step_edges = direct_edges
            if ch not in automaton.alphabet:
                desc = f"Read '{ch}' (not in Σ) -> ∅ (no transition)"
            elif not next_states:
                desc = f"Read '{ch}' from {_format_state_set(curr_states)} -> ∅ (Dead / Undefined)"
            else:
                src_str = ", ".join(sorted(curr_states, key=_state_sort_key))
                dst_str = ", ".join(sorted(next_states, key=_state_sort_key))
                desc = f"Read '{ch}': δ({src_str}, '{ch}') = {dst_str}"

        frames.append(
            SimulationFrame(
                step_index=idx + 1,
                char_index=idx,
                symbol=ch,
                active_states=next_states,
                active_edges=step_edges,
                description=desc,
            )
        )
        curr_states = next_states

    final_active = frames[-1].active_states
    accepting_hit = final_active & automaton.accept_states
    accepted = bool(accepting_hit)

    lines = [
        f"SIMULATION TRACE ({automaton.name})",
        "-" * 60,
        f"Test String   : {display_str}   (length = {len(text)})",
        f"Accept States : {_format_state_set(automaton.accept_states)}",
        "",
    ]
    for frame in frames:
        prefix = "Init  " if frame.step_index == 0 else f"Step {frame.step_index:<2}"
        lines.append(f"[{prefix}] {frame.description}")

    lines.append("")
    lines.append(f"Final Active States : {_format_state_set(final_active)}")
    if accepted:
        lines.append(f"Result              : ACCEPTED  (reached {_format_state_set(accepting_hit)})")
    else:
        lines.append("Result              : REJECTED  (no accepting state active)")

    return SimulationResult(
        input_string=text,
        display_string=display_str,
        accepted=accepted,
        frames=frames,
        trace_text="\n".join(lines),
    )


def generate_sample_tests(
    automaton: Automaton, max_samples: int = 8
) -> List[Tuple[str, bool]]:
    """
    Generate up to `max_samples` representative test strings (accepted & rejected)
    in breadth-first length order over `automaton.alphabet`.
    """
    alphabet = automaton.alphabet[:4]  # Keep branching manageable for large alphabets
    candidates: List[str] = [""]
    queue: deque[str] = deque([""])
    max_candidates = 240

    while queue and len(candidates) < max_candidates:
        curr = queue.popleft()
        if len(curr) >= 5:
            continue
        for sym in alphabet:
            nxt = curr + sym
            candidates.append(nxt)
            queue.append(nxt)
            if len(candidates) >= max_candidates:
                break

    accepted_cases: List[Tuple[str, bool]] = []
    rejected_cases: List[Tuple[str, bool]] = []
    half = max_samples // 2

    for s in candidates:
        res = simulate_automaton(automaton, s)
        if res.accepted and len(accepted_cases) < half:
            accepted_cases.append((s, True))
        elif not res.accepted and len(rejected_cases) < half:
            rejected_cases.append((s, False))
        if len(accepted_cases) >= half and len(rejected_cases) >= half:
            break

    # Top up if one bucket has fewer than half (e.g., Σ* or ∅)
    combined = accepted_cases + rejected_cases
    if len(combined) < max_samples:
        seen = {s for s, _ in combined}
        for s in candidates:
            if s in seen:
                continue
            res = simulate_automaton(automaton, s)
            combined.append((s, res.accepted))
            seen.add(s)
            if len(combined) >= max_samples:
                break

    return combined
