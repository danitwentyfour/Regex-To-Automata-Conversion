# RE → NFA Converter, Graphical Tree & Simulator (Web App)

A clean, minimalistic **Python Web Application** for **Theory of Automata (Sem 6)** that converts any **Regular Expression (RE)** into its **ε-NFA** using **Thompson's Construction**, renders an interactive **State Diagram** and **Graphical Transition Tree** (plus **Syntax AST Tree** and **Transition Table**), outputs **step-by-step manual construction & ε-closure calculations**, and lets you **simulate input strings** interactively in the browser.

Built with **zero external dependencies** (pure Python standard library `http.server` backend + crisp HTML/CSS/SVG frontend).

---

## Features

1. **RE → ε-NFA Conversion Pipeline**
   - **Preprocessing & Postfix**: Explicit concatenation (`·`), Shunting-Yard postfix conversion, and Syntax Tree (AST) annotated with Thompson `[q_start → q_accept]` fragment spans.
   - **Thompson's Construction (`ε-NFA`)**: Builds exact ε-NFA fragments bottom-up with numbered manual steps, the formal 5-tuple `N = (Q, Σ, δ, q0, F)`, and per-state `ε-closure(q_i)` calculations.

2. **Interactive SVG Visualizations (Zoom & Pan)**
   - **Split (Graph + Tree)** *(Default)*: Displays the **ε-NFA State Diagram** and **Graphical ε-NFA Transition Tree** stacked cleanly.
   - **State Graph**: Layered left-to-right ε-NFA state transition diagram with double-circle accepting states, curved skip/back arcs, and self-loops.
   - **NFA Tree**: Top-down graphical transition tree rooted at the start state, branching by transition symbol with `↻ state` reference leaves for cyclic/revisited targets.
   - **Syntax Tree**: Top-down Regex AST showing operator/symbol hierarchy and Thompson fragment bounds.
   - **Transition Table**: Tabular view of `δ(state, symbol)` across `Σ ∪ {ε}`.

3. **Interactive String Simulator**
   - **Live Input Tape**: Shows each symbol of the test string with the active character highlighted step by step.
   - **Simulate**, **Step ▶**, **◀ Prev**, **Auto ▶ / Pause**, and **Reset** controls.
   - Prints step-by-step `move` and `ε-closure` manual calculations in the output panel and highlights active states and traversed edges live on both diagrams (emerald green for **ACCEPTED**, coral red for **REJECTED**).
   - **Sample Tests**: Automatically generates and evaluates representative accepted & rejected test strings via breadth-first search.

4. **Manual Construction & Calculation Output Panel**
   - Filterable tabs: **All Manual Steps**, **1. Postfix**, **2. NFA Steps**, and **Simulation**, plus one-click **Copy**.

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

- **Member 1 — `automata_engine.py`**: Regex tokenizer & validator, Shunting-Yard postfix + AST builder, Thompson's `ε-NFA` construction, per-state `ε-closure` calculation, and manual construction step formatter.
- **Member 2 — `simulator.py` & `app.py`**: Step-by-step `SimulationFrame` trace engine with `move` / `ε-closure` edge tracking, BFS sample string generator, and the `ThreadingHTTPServer` JSON API (`/api/convert`, `/api/simulate`, `/api/samples`).
- **Member 3 — `static/index.html`, `static/styles.css`, `static/app.js`**: Minimalistic web UI, zoomable/pannable SVG renderers (`State Graph`, `NFA Tree`, `Syntax Tree`), `Transition Table`, live input tape, and styled manual-steps output panel.

---

## How to Run

Requires Python 3.10+ (no `pip install` needed):

```powershell
python app.py
```

By default, the server starts at `http://127.0.0.1:5000` and opens in your default browser.

Optional flags:
```powershell
python app.py --port 8080 --no-browser
```

### Run Automated Verification Tests
```powershell
python -m unittest test_converter.py -v
```
