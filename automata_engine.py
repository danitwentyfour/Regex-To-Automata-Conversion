"""
automata_engine.py — Member 1: Regex Parser, AST & Automata Conversion Pipeline
================================================================================
Converts a Regular Expression into:
  1. Explicit Concatenation & Shunting-Yard Postfix Expression + Syntax AST
  2. ε-NFA (Thompson's Construction)
  3. DFA (Subset Construction via ε-closure & move)
  4. Minimized DFA (Equivalence Partition / Hopcroft-style Refinement)
  5. Optional Complete DFA with Trap / Dead State (Φ)

Generates detailed textbook-style Manual Construction Steps for every phase.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple


EPSILON = "ε"


class RegexSyntaxError(ValueError):
    """Raised when the input regular expression has invalid syntax."""


@dataclass
class ASTNode:
    """Syntax tree node annotated with its Thompson NFA fragment endpoints."""

    op: str  # 'SYM', 'EPS', 'UNION', 'CONCAT', 'STAR', 'PLUS', 'OPT'
    value: Optional[str] = None
    children: List["ASTNode"] = field(default_factory=list)
    nfa_start: str = ""
    nfa_accept: str = ""

    def label(self) -> str:
        if self.op in {"SYM", "EPS"}:
            return self.value or EPSILON
        return self.op if self.value is None else self.value


@dataclass
class Automaton:
    """Formal representation of a Finite Automaton (ε-NFA, DFA, or Minimized DFA)."""

    name: str
    states: List[str]
    alphabet: List[str]
    transitions: Dict[Tuple[str, str], Set[str]]
    start_state: str
    accept_states: Set[str]
    is_nfa: bool
    state_subsets: Dict[str, str] = field(default_factory=dict)

    def transition_count(self) -> int:
        return sum(len(dsts) for dsts in self.transitions.values())


@dataclass
class ConversionResult:
    """Complete output of the RE -> FA conversion pipeline."""

    raw_regex: str
    explicit_regex: str
    postfix_tokens: List[Tuple[str, str]]
    postfix_display: str
    ast: ASTNode
    nfa: Automaton
    dfa: Automaton
    min_dfa: Automaton
    manual_steps: Dict[str, str]


def _state_sort_key(state_name: str) -> Tuple[int, int, str]:
    """Sort q0..q10, D0..D10, M0..M10 numerically while keeping Φ last."""
    if state_name in {"Φ", "DEAD", "Trap"}:
        return (2, 0, state_name)
    prefix = state_name[:1]
    rest = state_name[1:]
    if rest.isdigit():
        return (0, int(rest), prefix)
    return (1, 0, state_name)


def _format_state_set(states: Iterable[str]) -> str:
    ordered = sorted(set(states), key=_state_sort_key)
    return "{ " + ", ".join(ordered) + " }" if ordered else "∅"


def tokenize_regex(regex: str, plus_as_union: bool = False) -> List[Tuple[str, str]]:
    """
    Tokenize a regular expression, validate syntax, and insert explicit concatenation.

    Supported operators:
      - Union:        |   (and + when plus_as_union=True)
      - Kleene Star:  *
      - Positive:     +   (when plus_as_union=False)
      - Optional:     ?
      - Concat:       implicit, or explicit '.' / '·'
      - Grouping:     ( ... )
      - Epsilon:      ε or \\e
      - Escaped char: \\x
    """
    cleaned = "".join(ch for ch in regex if ch not in {" ", "\t", "\n", "\r"})
    if not cleaned:
        raise RegexSyntaxError("Regular expression cannot be empty. Use 'ε' for the empty string.")

    raw_tokens: List[Tuple[str, str]] = []
    i = 0
    n = len(cleaned)
    while i < n:
        ch = cleaned[i]
        if ch == "\\":
            if i + 1 >= n:
                raise RegexSyntaxError("Trailing backslash '\\' at end of regular expression.")
            nxt = cleaned[i + 1]
            if nxt == "e":
                raw_tokens.append(("EPS", EPSILON))
            else:
                raw_tokens.append(("SYM", nxt))
            i += 2
            continue

        if ch == EPSILON:
            raw_tokens.append(("EPS", EPSILON))
        elif ch == "|":
            raw_tokens.append(("UNION", "|"))
        elif ch == "+":
            if plus_as_union:
                raw_tokens.append(("UNION", "|"))
            else:
                raw_tokens.append(("PLUS", "+"))
        elif ch == "*":
            raw_tokens.append(("STAR", "*"))
        elif ch == "?":
            raw_tokens.append(("OPT", "?"))
        elif ch in {".", "·"}:
            raw_tokens.append(("CONCAT", "·"))
        elif ch == "(":
            raw_tokens.append(("LPAREN", "("))
        elif ch == ")":
            raw_tokens.append(("RPAREN", ")"))
        else:
            raw_tokens.append(("SYM", ch))
        i += 1

    # Validate parentheses balance and operator placement
    unary_ops = {"STAR", "PLUS", "OPT"}
    binary_ops = {"UNION", "CONCAT"}
    operand_ends = {"SYM", "EPS", "RPAREN", "STAR", "PLUS", "OPT"}
    operand_starts = {"SYM", "EPS", "LPAREN"}

    depth = 0
    for idx, (tok_type, tok_val) in enumerate(raw_tokens):
        if tok_type == "LPAREN":
            depth += 1
            if idx + 1 < len(raw_tokens) and raw_tokens[idx + 1][0] == "RPAREN":
                raise RegexSyntaxError("Empty parentheses '()' are not allowed. Use '(ε)' if intended.")
        elif tok_type == "RPAREN":
            depth -= 1
            if depth < 0:
                raise RegexSyntaxError("Unmatched closing parenthesis ')'.")

        if tok_type in binary_ops:
            if idx == 0 or idx == len(raw_tokens) - 1:
                raise RegexSyntaxError(f"Operator '{tok_val}' is missing an operand.")
            prev_t = raw_tokens[idx - 1][0]
            next_t = raw_tokens[idx + 1][0]
            if prev_t in {"LPAREN", "UNION", "CONCAT"}:
                raise RegexSyntaxError(f"Unexpected operator '{tok_val}' after '{raw_tokens[idx - 1][1]}'.")
            if next_t in {"RPAREN", "UNION", "CONCAT"} | unary_ops:
                raise RegexSyntaxError(f"Unexpected '{raw_tokens[idx + 1][1]}' after operator '{tok_val}'.")

        if tok_type in unary_ops:
            if idx == 0:
                raise RegexSyntaxError(f"Postfix operator '{tok_val}' cannot appear at the start.")
            prev_t = raw_tokens[idx - 1][0]
            if prev_t in {"LPAREN", "UNION", "CONCAT"}:
                raise RegexSyntaxError(f"Postfix operator '{tok_val}' has no operand before it.")
            if prev_t in unary_ops:
                raise RegexSyntaxError(
                    f"Consecutive postfix operators '{raw_tokens[idx - 1][1]}{tok_val}' "
                    "are not allowed; use parentheses if intended."
                )

    if depth != 0:
        raise RegexSyntaxError("Unmatched opening parenthesis '('.")

    # Insert explicit concatenation ('CONCAT', '·')
    explicit_tokens: List[Tuple[str, str]] = []
    for idx, tok in enumerate(raw_tokens):
        explicit_tokens.append(tok)
        if idx + 1 < len(raw_tokens):
            t1 = tok[0]
            t2 = raw_tokens[idx + 1][0]
            if t1 in operand_ends and t2 in operand_starts:
                explicit_tokens.append(("CONCAT", "·"))

    return explicit_tokens


def to_postfix_and_ast(
    tokens: List[Tuple[str, str]]
) -> Tuple[List[Tuple[str, str]], ASTNode]:
    """
    Convert explicit-concatenation tokens to Postfix via Shunting-Yard and build AST.

    Unary postfix operators ('STAR', 'PLUS', 'OPT') bind tightest and are emitted
    immediately to output without waiting on the operator stack.
    """
    precedence = {"UNION": 1, "CONCAT": 2}
    output: List[Tuple[str, str]] = []
    op_stack: List[Tuple[str, str]] = []

    for tok_type, tok_val in tokens:
        if tok_type in {"SYM", "EPS"}:
            output.append((tok_type, tok_val))
        elif tok_type in {"STAR", "PLUS", "OPT"}:
            # Postfix unary operator applies immediately to top expression
            output.append((tok_type, tok_val))
        elif tok_type == "LPAREN":
            op_stack.append((tok_type, tok_val))
        elif tok_type == "RPAREN":
            while op_stack and op_stack[-1][0] != "LPAREN":
                output.append(op_stack.pop())
            if not op_stack:
                raise RegexSyntaxError("Unmatched closing parenthesis ')'.")
            op_stack.pop()
        elif tok_type in precedence:
            while (
                op_stack
                and op_stack[-1][0] != "LPAREN"
                and precedence.get(op_stack[-1][0], 0) >= precedence[tok_type]
            ):
                output.append(op_stack.pop())
            op_stack.append((tok_type, tok_val))
        else:
            raise RegexSyntaxError(f"Unsupported token '{tok_val}'.")

    while op_stack:
        top = op_stack.pop()
        if top[0] == "LPAREN":
            raise RegexSyntaxError("Unmatched opening parenthesis '('.")
        output.append(top)

    ast_stack: List[ASTNode] = []
    for tok_type, tok_val in output:
        if tok_type in {"SYM", "EPS"}:
            ast_stack.append(ASTNode(op=tok_type, value=tok_val))
        elif tok_type in {"STAR", "PLUS", "OPT"}:
            if not ast_stack:
                raise RegexSyntaxError(f"Missing operand for '{tok_val}'.")
            child = ast_stack.pop()
            ast_stack.append(ASTNode(op=tok_type, value=tok_val, children=[child]))
        elif tok_type in {"CONCAT", "UNION"}:
            if len(ast_stack) < 2:
                raise RegexSyntaxError(f"Missing operands for '{tok_val}'.")
            right = ast_stack.pop()
            left = ast_stack.pop()
            ast_stack.append(ASTNode(op=tok_type, value=tok_val, children=[left, right]))

    if len(ast_stack) != 1:
        raise RegexSyntaxError("Invalid regular expression structure.")

    return output, ast_stack[0]


def _ast_to_expr(node: ASTNode) -> str:
    """Render an ASTNode back into a concise parenthesized expression for step logs."""
    if node.op in {"SYM", "EPS"}:
        return node.value or EPSILON
    if node.op in {"STAR", "PLUS", "OPT"}:
        child_str = _ast_to_expr(node.children[0])
        if node.children[0].op in {"UNION", "CONCAT"}:
            child_str = f"({child_str})"
        return f"{child_str}{node.value}"
    if node.op == "CONCAT":
        left_s = _ast_to_expr(node.children[0])
        right_s = _ast_to_expr(node.children[1])
        if node.children[0].op == "UNION":
            left_s = f"({left_s})"
        if node.children[1].op == "UNION":
            right_s = f"({right_s})"
        return f"{left_s}{right_s}"
    if node.op == "UNION":
        return f"({_ast_to_expr(node.children[0])}|{_ast_to_expr(node.children[1])})"
    return node.label()


def build_thompson_nfa(
    ast: ASTNode, alphabet: List[str]
) -> Tuple[Automaton, str]:
    """
    Build an ε-NFA from the AST using Thompson's Construction.

    Important structural invariant:
      `given_start` is passed ONLY into CONCAT's left and right children so
      loop-backs in STAR/PLUS or merges in UNION/OPT never target a merged state
      with unintended incoming transitions.
    """
    counter = 0
    states: List[str] = []
    transitions: Dict[Tuple[str, str], Set[str]] = {}
    step_lines: List[str] = [
        "PHASE 2: THOMPSON'S CONSTRUCTION (REGEX -> ε-NFA)",
        "-" * 60,
        "Constructing NFA fragments bottom-up from the syntax tree:",
        "",
    ]
    step_num = 0

    def new_state() -> str:
        nonlocal counter
        name = f"q{counter}"
        counter += 1
        states.append(name)
        return name

    def add_edge(src: str, sym: str, dst: str) -> None:
        transitions.setdefault((src, sym), set()).add(dst)

    def next_step(title: str, details: List[str]) -> None:
        nonlocal step_num
        step_num += 1
        step_lines.append(f"Step {step_num}: {title}")
        for d in details:
            step_lines.append(f"    {d}")
        step_lines.append("")

    def build(node: ASTNode, given_start: Optional[str] = None) -> Tuple[str, str]:
        expr = _ast_to_expr(node)

        if node.op in {"SYM", "EPS"}:
            sym = node.value or EPSILON
            s = given_start if given_start is not None else new_state()
            f = new_state()
            add_edge(s, sym, f)
            node.nfa_start, node.nfa_accept = s, f
            kind = "Epsilon (ε)" if node.op == "EPS" else f"Symbol '{sym}'"
            next_step(
                f"Base fragment for {kind}",
                [f"Transition: {s} --({sym})--> {f}   [Fragment: {s} → {f}]"],
            )
            return s, f

        if node.op == "CONCAT":
            left, right = node.children
            s1, f1 = build(left, given_start)
            _, f2 = build(right, f1)
            node.nfa_start, node.nfa_accept = s1, f2
            next_step(
                f"Concatenation '{expr}'",
                [
                    f"Merge accept state {f1} of left [{left.nfa_start} → {f1}] "
                    f"with start of right [{f1} → {f2}]",
                    f"Combined fragment: [{s1} → {f2}]",
                ],
            )
            return s1, f2

        if node.op == "UNION":
            left, right = node.children
            s = given_start if given_start is not None else new_state()
            ls, lf = build(left, None)
            rs, rf = build(right, None)
            f = new_state()
            add_edge(s, EPSILON, ls)
            add_edge(s, EPSILON, rs)
            add_edge(lf, EPSILON, f)
            add_edge(rf, EPSILON, f)
            node.nfa_start, node.nfa_accept = s, f
            next_step(
                f"Union '{expr}'",
                [
                    f"New start {s} branches via ε: {s} --ε--> {ls}, {s} --ε--> {rs}",
                    f"Branch accepts merge via ε into {f}: {lf} --ε--> {f}, {rf} --ε--> {f}",
                    f"Combined fragment: [{s} → {f}]",
                ],
            )
            return s, f

        if node.op == "STAR":
            child = node.children[0]
            s = given_start if given_start is not None else new_state()
            cs, cf = build(child, None)
            f = new_state()
            add_edge(s, EPSILON, cs)
            add_edge(s, EPSILON, f)
            add_edge(cf, EPSILON, cs)
            add_edge(cf, EPSILON, f)
            node.nfa_start, node.nfa_accept = s, f
            next_step(
                f"Kleene Star '{expr}'",
                [
                    f"Enter loop: {s} --ε--> {cs}  |  Skip (0 times): {s} --ε--> {f}",
                    f"Repeat loop: {cf} --ε--> {cs}  |  Exit loop: {cf} --ε--> {f}",
                    f"Combined fragment: [{s} → {f}]",
                ],
            )
            return s, f

        if node.op == "PLUS":
            child = node.children[0]
            s = given_start if given_start is not None else new_state()
            cs, cf = build(child, None)
            f = new_state()
            add_edge(s, EPSILON, cs)
            add_edge(cf, EPSILON, cs)
            add_edge(cf, EPSILON, f)
            node.nfa_start, node.nfa_accept = s, f
            next_step(
                f"Positive Closure '{expr}' (1 or more)",
                [
                    f"Mandatory entry: {s} --ε--> {cs} (no bypass from {s} to {f})",
                    f"Repeat loop: {cf} --ε--> {cs}  |  Exit: {cf} --ε--> {f}",
                    f"Combined fragment: [{s} → {f}]",
                ],
            )
            return s, f

        if node.op == "OPT":
            child = node.children[0]
            s = given_start if given_start is not None else new_state()
            cs, cf = build(child, None)
            f = new_state()
            add_edge(s, EPSILON, cs)
            add_edge(s, EPSILON, f)
            add_edge(cf, EPSILON, f)
            node.nfa_start, node.nfa_accept = s, f
            next_step(
                f"Optional '{expr}' (0 or 1)",
                [
                    f"Take branch: {s} --ε--> {cs} ... {cf} --ε--> {f}",
                    f"Skip branch: {s} --ε--> {f} (no repeat back-edge)",
                    f"Combined fragment: [{s} → {f}]",
                ],
            )
            return s, f

        raise RegexSyntaxError(f"Unknown AST operation '{node.op}'.")

    start_state, accept_state = build(ast, None)
    nfa = Automaton(
        name="ε-NFA",
        states=states,
        alphabet=list(alphabet),
        transitions=transitions,
        start_state=start_state,
        accept_states={accept_state},
        is_nfa=True,
        state_subsets={s: s for s in states},
    )

    step_lines.extend(
        [
            "ε-NFA Summary:",
            f"  Start State  : {start_state}",
            f"  Accept State : {accept_state}",
            f"  Total States : {len(states)} ({', '.join(states)})",
            f"  Transitions  : {nfa.transition_count()}",
        ]
    )
    return nfa, "\n".join(step_lines)


def epsilon_closure(nfa: Automaton, seed_states: Iterable[str]) -> FrozenSet[str]:
    """Compute the set of NFA states reachable from seed_states using zero or more ε transitions."""
    closure: Set[str] = set(seed_states)
    queue: deque[str] = deque(seed_states)
    while queue:
        curr = queue.popleft()
        for nxt in nfa.transitions.get((curr, EPSILON), set()):
            if nxt not in closure:
                closure.add(nxt)
                queue.append(nxt)
    return frozenset(closure)


def move(nfa: Automaton, states: Iterable[str], symbol: str) -> FrozenSet[str]:
    """Compute the set of NFA states reachable by a single transition on `symbol`."""
    reached: Set[str] = set()
    for s in states:
        reached.update(nfa.transitions.get((s, symbol), set()))
    return frozenset(reached)


def build_subset_dfa(nfa: Automaton) -> Tuple[Automaton, str]:
    """Convert an ε-NFA to a DFA using Subset Construction (Powerset Construction)."""
    step_lines: List[str] = [
        "PHASE 3: SUBSET CONSTRUCTION (ε-NFA -> DFA)",
        "-" * 60,
    ]

    d0_set = epsilon_closure(nfa, {nfa.start_state})
    subset_to_name: Dict[FrozenSet[str], str] = {d0_set: "D0"}
    queue: deque[FrozenSet[str]] = deque([d0_set])
    dfa_states: List[str] = ["D0"]
    dfa_transitions: Dict[Tuple[str, str], Set[str]] = {}
    dfa_accept: Set[str] = set()
    state_subsets: Dict[str, str] = {"D0": _format_state_set(d0_set)}

    if d0_set & nfa.accept_states:
        dfa_accept.add("D0")

    step_lines.append(f"Initial State: D0 = ε-closure({{{nfa.start_state}}}) = {_format_state_set(d0_set)}")
    if "D0" in dfa_accept:
        step_lines.append(f"  -> D0 is an ACCEPT state (contains { _format_state_set(d0_set & nfa.accept_states) })")
    step_lines.append("")

    while queue:
        curr_set = queue.popleft()
        curr_name = subset_to_name[curr_set]
        step_lines.append(f"Expanding {curr_name} = {_format_state_set(curr_set)}:")

        if not nfa.alphabet:
            step_lines.append("  (Alphabet Σ is empty; no symbol transitions.)")
        for sym in nfa.alphabet:
            mv = move(nfa, curr_set, sym)
            if not mv:
                step_lines.append(f"  move({curr_name}, '{sym}') = ∅   =>   No transition (Dead/Φ)")
                continue

            cl = epsilon_closure(nfa, mv)
            is_new = cl not in subset_to_name
            if is_new:
                new_name = f"D{len(dfa_states)}"
                subset_to_name[cl] = new_name
                dfa_states.append(new_name)
                state_subsets[new_name] = _format_state_set(cl)
                queue.append(cl)
                if cl & nfa.accept_states:
                    dfa_accept.add(new_name)

            target_name = subset_to_name[cl]
            dfa_transitions[(curr_name, sym)] = {target_name}
            new_tag = " [NEW]" if is_new else ""
            acc_tag = " [ACCEPT]" if (is_new and target_name in dfa_accept) else ""
            step_lines.append(
                f"  move({curr_name}, '{sym}') = {_format_state_set(mv)}  ->  "
                f"ε-closure = {_format_state_set(cl)}  =>  {target_name}{new_tag}{acc_tag}"
            )
        step_lines.append("")

    dfa = Automaton(
        name="DFA",
        states=dfa_states,
        alphabet=list(nfa.alphabet),
        transitions=dfa_transitions,
        start_state="D0",
        accept_states=dfa_accept,
        is_nfa=False,
        state_subsets=state_subsets,
    )

    step_lines.extend(
        [
            "DFA Summary:",
            f"  Start State   : D0",
            f"  Accept States : {_format_state_set(dfa_accept)}",
            f"  Total States  : {len(dfa_states)} ({', '.join(dfa_states)})",
        ]
    )
    return dfa, "\n".join(step_lines)


def minimize_dfa(dfa: Automaton) -> Tuple[Automaton, str]:
    """
    Minimize a DFA via equivalence partitioning (0-equiv, 1-equiv, ...).

    Missing transitions are encoded as sentinel group `-1` so states with an
    undefined transition on symbol `a` are properly distinguished from states that
    do transition on `a`.
    """
    step_lines: List[str] = [
        "PHASE 4: DFA MINIMIZATION (EQUIVALENCE PARTITIONING)",
        "-" * 60,
    ]

    # Ensure only states reachable from start_state are considered
    reachable: Set[str] = {dfa.start_state}
    q: deque[str] = deque([dfa.start_state])
    while q:
        u = q.popleft()
        for sym in dfa.alphabet:
            for v in dfa.transitions.get((u, sym), set()):
                if v not in reachable:
                    reachable.add(v)
                    q.append(v)

    ordered_states = [s for s in dfa.states if s in reachable]
    non_accept = [s for s in ordered_states if s not in dfa.accept_states]
    accept = [s for s in ordered_states if s in dfa.accept_states]

    partition: List[List[str]] = []
    if non_accept:
        partition.append(non_accept)
    if accept:
        partition.append(accept)

    def fmt_partition(part: List[List[str]]) -> str:
        return "[ " + ",  ".join("{" + ", ".join(g) + "}" for g in part) + " ]"

    step_lines.append("0-Equivalence Partition (Non-Accepting vs Accepting):")
    step_lines.append(f"  π0 = {fmt_partition(partition)}")
    step_lines.append("")

    iteration = 0
    while True:
        state_to_group: Dict[str, int] = {}
        for g_idx, group in enumerate(partition):
            for st in group:
                state_to_group[st] = g_idx

        next_partition: List[List[str]] = []
        split_notes: List[str] = []

        for group in partition:
            if len(group) <= 1:
                next_partition.append(group)
                continue

            buckets: Dict[Tuple[int, ...], List[str]] = {}
            for st in group:
                sig = []
                for sym in dfa.alphabet:
                    dsts = dfa.transitions.get((st, sym))
                    if not dsts:
                        sig.append(-1)
                    else:
                        dst = next(iter(dsts))
                        sig.append(state_to_group[dst])
                buckets.setdefault(tuple(sig), []).append(st)

            if len(buckets) > 1:
                parts_str = ", ".join("{" + ", ".join(b) + "}" for b in buckets.values())
                split_notes.append(f"Split {{{', '.join(group)}}} -> {parts_str}")
            next_partition.extend(buckets.values())

        iteration += 1
        step_lines.append(f"{iteration}-Equivalence Partition:")
        if split_notes:
            for note in split_notes:
                step_lines.append(f"  * {note}")
        else:
            step_lines.append("  * No further splits — partition stabilized!")
        step_lines.append(f"  π{iteration} = {fmt_partition(next_partition)}")
        step_lines.append("")

        if len(next_partition) == len(partition):
            partition = next_partition
            break
        partition = next_partition

    # Order minimized states: group containing start_state becomes M0
    partition.sort(key=lambda g: (0 if dfa.start_state in g else 1, min(_state_sort_key(s) for s in g)))

    old_to_min: Dict[str, str] = {}
    min_states: List[str] = []
    min_accept: Set[str] = set()
    state_subsets: Dict[str, str] = {}

    for idx, group in enumerate(partition):
        m_name = f"M{idx}"
        min_states.append(m_name)
        sorted_group = sorted(group, key=_state_sort_key)
        state_subsets[m_name] = "{ " + ", ".join(sorted_group) + " }"
        for old_s in group:
            old_to_min[old_s] = m_name
        if any(old_s in dfa.accept_states for old_s in group):
            min_accept.add(m_name)

    min_transitions: Dict[Tuple[str, str], Set[str]] = {}
    for group in partition:
        rep = group[0]
        src_m = old_to_min[rep]
        for sym in dfa.alphabet:
            dsts = dfa.transitions.get((rep, sym))
            if dsts:
                dst_old = next(iter(dsts))
                min_transitions[(src_m, sym)] = {old_to_min[dst_old]}

    min_dfa = Automaton(
        name="Minimized DFA",
        states=min_states,
        alphabet=list(dfa.alphabet),
        transitions=min_transitions,
        start_state=old_to_min[dfa.start_state],
        accept_states=min_accept,
        is_nfa=False,
        state_subsets=state_subsets,
    )

    step_lines.append("Minimized State Mapping:")
    for m_name in min_states:
        tag = " (Start)" if m_name == min_dfa.start_state else ""
        tag += " (Accept)" if m_name in min_accept else ""
        step_lines.append(f"  {m_name} = {state_subsets[m_name]}{tag}")
    step_lines.append("")
    step_lines.append(
        f"Reduced DFA from {len(ordered_states)} state(s) to {len(min_states)} state(s)."
    )
    return min_dfa, "\n".join(step_lines)


def with_dead_state(automaton: Automaton, label: str = "Φ") -> Automaton:
    """
    Return a total (complete) DFA by routing all missing transitions to a trap state `Φ`.
    If the automaton is an ε-NFA or already complete, returns it unchanged.
    """
    if automaton.is_nfa or not automaton.alphabet:
        return automaton

    missing_pairs: List[Tuple[str, str]] = []
    for st in automaton.states:
        for sym in automaton.alphabet:
            if not automaton.transitions.get((st, sym)):
                missing_pairs.append((st, sym))

    if not missing_pairs:
        return automaton

    new_transitions: Dict[Tuple[str, str], Set[str]] = {
        k: set(v) for k, v in automaton.transitions.items()
    }
    for st, sym in missing_pairs:
        new_transitions[(st, sym)] = {label}
    for sym in automaton.alphabet:
        new_transitions[(label, sym)] = {label}

    new_subsets = dict(automaton.state_subsets)
    new_subsets[label] = "Trap / Dead State (∅)"

    return Automaton(
        name=automaton.name,
        states=list(automaton.states) + [label],
        alphabet=list(automaton.alphabet),
        transitions=new_transitions,
        start_state=automaton.start_state,
        accept_states=set(automaton.accept_states),
        is_nfa=False,
        state_subsets=new_subsets,
    )


def convert_regex(regex: str, plus_as_union: bool = False) -> ConversionResult:
    """Run the full RE -> Postfix/AST -> ε-NFA -> DFA -> Minimized DFA pipeline."""
    explicit_tokens = tokenize_regex(regex, plus_as_union=plus_as_union)
    explicit_str = "".join(val for _, val in explicit_tokens)
    postfix_tokens, ast = to_postfix_and_ast(explicit_tokens)
    postfix_str = " ".join(val for _, val in postfix_tokens)

    alphabet = sorted({val for tok_type, val in explicit_tokens if tok_type == "SYM"})

    postfix_steps = "\n".join(
        [
            "PHASE 1: PREPROCESSING, POSTFIX & SYNTAX TREE",
            "-" * 60,
            f"Input Regular Expression : {regex.strip()}",
            f"Detected Alphabet (Σ)    : {_format_state_set(alphabet) if alphabet else '{ ε-only }'}",
            f"Explicit Concatenation   : {explicit_str}",
            f"Operator Precedence      : ( )  >  * / + / ?  >  · (concat)  >  | (union)",
            f"Shunting-Yard Postfix    : {postfix_str}",
            "",
            "Tip: Switch the left view to 'Syntax Tree' to inspect the AST",
            "     annotated with each sub-expression's [start → accept] NFA span.",
        ]
    )

    nfa, nfa_steps = build_thompson_nfa(ast, alphabet)
    dfa, dfa_steps = build_subset_dfa(nfa)
    min_dfa, min_steps = minimize_dfa(dfa)

    all_steps = "\n\n".join([postfix_steps, nfa_steps, dfa_steps, min_steps])

    return ConversionResult(
        raw_regex=regex.strip(),
        explicit_regex=explicit_str,
        postfix_tokens=postfix_tokens,
        postfix_display=postfix_str,
        ast=ast,
        nfa=nfa,
        dfa=dfa,
        min_dfa=min_dfa,
        manual_steps={
            "postfix": postfix_steps,
            "nfa": nfa_steps,
            "dfa": dfa_steps,
            "min_dfa": min_steps,
            "all": all_steps,
        },
    )
