# RE → FA Converter, Graphical Tree & Simulator

A clean, minimalistic Python desktop application for **Theory of Automata (Sem 6)** that converts any **Regular Expression (RE)** into its **ε-NFA**, **DFA**, and **Minimized DFA**, renders both a **State Diagram** and a **Graphical Transition Tree** (plus **Syntax AST Tree** and **Transition Table**), shows **step-by-step manual construction steps**, and lets you **simulate input strings** interactively.

---

## Features

1. **Complete RE → FA Conversion Pipeline**
   - **Preprocessing & Postfix**: Explicit concatenation (`·`), Shunting-Yard postfix conversion, and Syntax Tree (AST) annotated with Thompson `[q_start → q_accept]` fragment spans.
   - **Thompson's Construction (`ε-NFA`)**: Builds exact ε-NFA fragments bottom-up with numbered manual steps.
   - **Subset Construction (`DFA`)**: Computes `ε-closure` and `move(state, symbol)` step-by-step to convert ε-NFA to DFA.
   - **Equivalence Partitioning (`Minimized DFA`)**: Iterative `0-equivalence`, `1-equivalence`, … partition refinement with explicit split explanations.
   - **Optional Dead / Trap State (`Φ`)**: Toggleable complete DFA view showing all missing transitions routed to `Φ`.

2. **Visualizations (Zoomable & Pannable)**
   - **Split (Graph + Tree)** *(Default)*: Displays the **State Diagram** and **Graphical Automaton Transition Tree** side-by-side vertically.
   - **State Graph**: Layered left-to-right state transition diagram with double-circle accepting states, smooth curved skip/back arcs, and self-loops.
   - **Automaton Tree**: Top-down graphical transition tree rooted at the start state, branching by transition symbol with `↻ state` reference leaves for cyclic/revisited targets.
   - **Syntax Tree**: Top-down Regex AST showing operator/symbol hierarchy and Thompson fragment bounds.
   - **Transition Table**: Tabular view of `δ(state, symbol)` alongside subset/equivalence mappings.

3. **Interactive String Simulator**
   - **Simulate**, **Step ▶**, **◀ Prev**, **Auto ▶ / Pause**, and **Reset** controls.
   - Highlights active states and traversed edges live on both the **State Diagram** and **Transition Tree** (with emerald green for **ACCEPTED** and coral red for **REJECTED**).
   - **Sample Tests**: Automatically generates and evaluates representative accepted & rejected test strings via breadth-first search.

4. **Manual Construction Steps Output Window**
   - Filterable sections: **All Manual Steps**, **1. Postfix**, **2. ε-NFA**, **3. DFA**, **4. Min-DFA**, and **Simulation**, plus one-click **Copy**.

---

## Supported Regular Expression Syntax

| Operator | Meaning | Example |
|---|---|---|
| `|` | Union (alternation) | `a|b`, `(a|b)*abb` |
| `+` | Positive closure (1 or more) — or toggle **`'+' as Union`** | `ab?c+`, `(a+b)*abb` |
| `*` | Kleene Star (0 or more) | `0*1(0|1)*` |
| `?` | Optional (0 or 1) | `ab?c+` |
| `( )` | Grouping | `(ab|ba)*` |
| `ε` or `\e` | Empty string (epsilon) | `(a|ε)b*` |
| `\x` | Escaped literal character | `a\*b` |

---

## Project Architecture (3-Member Module Division)

- **Member 1 — `automata_engine.py`**: Regex tokenizer & validator, Shunting-Yard postfix + AST builder, Thompson's `ε-NFA` construction, Subset Construction `DFA`, Equivalence Partition `Minimized DFA`, optional Dead State `Φ`, and manual construction step formatter.
- **Member 2 — `simulator.py` & graph/tree algorithms**: Step-by-step `SimulationFrame` trace engine with `ε-closure` edge tracking, BFS sample string generator, and layered/tree layout algorithms.
- **Member 3 — `visualizer.py`, `gui_app.py`, `main.py`**: Minimalistic Tkinter GUI, interactive zoomable/pannable vector canvas (`State Graph`, `Automaton Tree`, `Syntax Tree`), `Transition Table`, styled Output Window, and Windows High-DPI `.exe` packaging.

---

## How to Run

### Option 1: Windows Executable (No Python Required)
Double-click **`RE_to_FA_Converter.exe`** in the project root folder (or in `dist\RE_to_FA_Converter.exe`).

### Option 2: From Python Source
Requires Python 3.10+ (built and tested with Python 3.14, using only Python's standard library `tkinter`):

```powershell
python main.py
```

### Run Automated Verification Tests
```powershell
python -m unittest test_converter.py -v
python main.py --self-test
```
