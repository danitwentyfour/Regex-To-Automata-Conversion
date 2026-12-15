"""
main.py — Application Entry Point & Windows High-DPI Launcher
=============================================================
Run without arguments to launch the GUI, or pass `--self-test` to verify GUI
rendering, conversion, view switching, and simulation non-interactively.
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from gui_app import REtoFAApp


def _enable_high_dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_self_test() -> int:
    """Exercise all GUI modes, conversions, and simulation controls non-interactively."""
    try:
        root = tk.Tk()
        root.withdraw()
        app = REtoFAApp(root)
        root.update_idletasks()

        # Verify default conversion
        assert app.conversion is not None
        assert len(app.conversion.nfa.states) == 11
        assert len(app.conversion.dfa.states) == 5
        assert len(app.conversion.min_dfa.states) == 4

        # Convert a second expression using ? and +
        app.regex_var.set("ab?c+")
        app.test_str_var.set("accc")
        app.on_convert(preserve_sim=False)
        assert app.conversion is not None

        # Cycle stages, dead state toggle, and all 5 view modes
        for stage in ("nfa", "dfa", "min_dfa"):
            app.set_stage(stage)
            for mode in ("split", "graph", "tree", "syntax", "table"):
                app.set_view_mode(mode)
                root.update_idletasks()

        app.show_dead_var.set(True)
        app._on_dead_toggle()
        root.update_idletasks()

        # Run step-by-step and full simulation + sample batch tests
        app.on_reset_sim()
        app.on_next_step()
        app.on_prev_step()
        app.on_simulate()
        assert app.sim_result is not None and app.sim_result.accepted is True
        app.on_sample_tests()
        assert app.sample_report is not None and "SAMPLE BATCH TEST" in app.sample_report

        root.update_idletasks()
        root.destroy()
        print("SELF_TEST_OK")
        return 0
    except Exception as exc:
        print(f"SELF_TEST_FAILED: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    _enable_high_dpi()
    if "--self-test" in sys.argv:
        return run_self_test()

    root = tk.Tk()
    REtoFAApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
