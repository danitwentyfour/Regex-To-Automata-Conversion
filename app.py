"""
app.py — Member 2/3: Zero-Dependency Python Web Server & JSON API
=================================================================
Serves the RE -> ε-NFA Web Application using Python's standard-library
`ThreadingHTTPServer`:
  - GET  /                  -> static/index.html
  - GET  /static/<file>     -> static CSS & JS assets (path-traversal safe)
  - POST /api/convert       -> Regex -> Postfix/AST + Thompson ε-NFA + Manual Steps
  - POST /api/simulate      -> Step-by-step ε-NFA string simulation trace
  - POST /api/samples       -> BFS accepted & rejected sample test cases
"""

from __future__ import annotations

import argparse
import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import unquote

from automata_engine import (
    ASTNode,
    Automaton,
    RegexSyntaxError,
    _state_sort_key,
    convert_regex,
)
from simulator import SimulationResult, generate_sample_tests, simulate_automaton


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = (BASE_DIR / "static").resolve()

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
}


def ast_to_dict(node: ASTNode) -> Dict[str, Any]:
    """Serialize an ASTNode recursively for JSON transport."""
    return {
        "op": node.op,
        "label": node.label(),
        "nfa_start": node.nfa_start,
        "nfa_accept": node.nfa_accept,
        "children": [ast_to_dict(c) for c in node.children],
    }


def nfa_to_dict(nfa: Automaton) -> Dict[str, Any]:
    """Serialize an ε-NFA Automaton into JSON-friendly structures."""
    edges: List[Dict[str, str]] = []
    for (src, sym), dsts in sorted(
        nfa.transitions.items(), key=lambda kv: (_state_sort_key(kv[0][0]), kv[0][1])
    ):
        for dst in sorted(dsts, key=_state_sort_key):
            edges.append({"src": src, "symbol": sym, "dst": dst})

    return {
        "name": nfa.name,
        "states": list(nfa.states),
        "alphabet": list(nfa.alphabet),
        "start_state": nfa.start_state,
        "accept_states": sorted(nfa.accept_states, key=_state_sort_key),
        "transition_count": nfa.transition_count(),
        "transitions": edges,
    }


def sim_to_dict(res: SimulationResult) -> Dict[str, Any]:
    """Serialize a SimulationResult including all frames and manual calculation trace."""
    return {
        "input_string": res.input_string,
        "display_string": res.display_string,
        "accepted": res.accepted,
        "trace_text": res.trace_text,
        "frames": [
            {
                "step_index": frame.step_index,
                "char_index": frame.char_index,
                "symbol": frame.symbol,
                "active_states": sorted(frame.active_states, key=_state_sort_key),
                "active_edges": [
                    [u, sym, v]
                    for (u, sym, v) in sorted(
                        frame.active_edges,
                        key=lambda e: (_state_sort_key(e[0]), e[1], _state_sort_key(e[2])),
                    )
                ],
                "description": frame.description,
            }
            for frame in res.frames
        ],
    }


class RENFAHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving the web UI and JSON API endpoints."""

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy per-request stderr logs during tests and normal use
        return

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", data)

    def _read_json_body(self) -> Dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length < 0 or length > 1_000_000:
            raise ValueError("Request body size out of bounds.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid JSON request body.") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON request body must be an object.")
        return parsed

    def _serve_file(self, target: Path) -> None:
        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
            return
        ctype = CONTENT_TYPES.get(target.suffix.lower())
        if ctype is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unsupported file type."})
            return
        self._send_bytes(HTTPStatus.OK, ctype, target.read_bytes())

    def do_GET(self) -> None:
        path = unquote(self.path.split("?", 1)[0])
        if path in {"/", "/index.html"}:
            self._serve_file(STATIC_DIR / "index.html")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            if not rel or "\\" in rel:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                return
            candidate = (STATIC_DIR / rel).resolve()
            if candidate.parent != STATIC_DIR and STATIC_DIR not in candidate.parents:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                return
            self._serve_file(candidate)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            body = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        regex = body.get("regex", "")
        plus_as_union = bool(body.get("plus_as_union", False))
        if not isinstance(regex, str):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'regex' must be a string."})
            return

        try:
            conv = convert_regex(regex, plus_as_union=plus_as_union)
        except RegexSyntaxError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path == "/api/convert":
            self._send_json(
                HTTPStatus.OK,
                {
                    "raw_regex": conv.raw_regex,
                    "explicit_regex": conv.explicit_regex,
                    "postfix_display": conv.postfix_display,
                    "ast": ast_to_dict(conv.ast),
                    "nfa": nfa_to_dict(conv.nfa),
                    "manual_steps": conv.manual_steps,
                },
            )
            return

        if path == "/api/simulate":
            test_string = body.get("test_string", "")
            if not isinstance(test_string, str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "'test_string' must be a string."}
                )
                return
            sim = simulate_automaton(conv.nfa, test_string)
            self._send_json(HTTPStatus.OK, sim_to_dict(sim))
            return

        if path == "/api/samples":
            samples = generate_sample_tests(conv.nfa, max_samples=8)
            self._send_json(
                HTTPStatus.OK,
                {
                    "regex": conv.raw_regex,
                    "samples": [
                        {
                            "input": s,
                            "display": "ε" if s == "" else s,
                            "length": len(s),
                            "accepted": acc,
                        }
                        for s, acc in samples
                    ],
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})


def create_server(host: str = "127.0.0.1", port: int = 5000) -> ThreadingHTTPServer:
    """Create and return a configured ThreadingHTTPServer instance."""
    return ThreadingHTTPServer((host, port), RENFAHandler)


def main() -> int:
    parser = argparse.ArgumentParser(description="RE -> ε-NFA Web Application Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5000, help="Port number (default: 5000)")
    parser.add_argument(
        "--no-browser", action="store_true", help="Do not auto-open the web browser"
    )
    args = parser.parse_args()

    server = create_server(args.host, args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"RE -> ε-NFA Web App running at {url}  (Press Ctrl+C to stop)")

    if not args.no_browser:
        threading.Timer(0.4, webbrowser.open, args=[url]).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
