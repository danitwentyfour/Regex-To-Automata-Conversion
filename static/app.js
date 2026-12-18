(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const EPSILON = "ε";

  const PALETTE = {
    edge: "#64748B",
    edgeActive: "#F59E0B",
    edgeText: "#1E293B",
    edgePill: "#FFFFFF",
    edgePillBorder: "#E2E8F0",
    nodeFill: "#FFFFFF",
    nodeBorder: "#334155",
    nodeStartTint: "#EFF6FF",
    nodeAcceptTint: "#F0FDF4",
    activeStepFill: "#DBEAFE",
    activeStepBorder: "#2563EB",
    activeAccFill: "#D1FAE5",
    activeAccBorder: "#059669",
    activeRejFill: "#FEE2E2",
    activeRejBorder: "#DC2626",
    refFill: "#F8FAFC",
    refBorder: "#94A3B8",
    astOpFill: "#EEF2FF",
    astOpBorder: "#4F46E5",
    astSymFill: "#ECFDF5",
    astSymBorder: "#059669",
    astSpanBg: "#F1F5F9",
    astSpanFg: "#475569",
  };

  const state = {
    conversion: null,
    viewMode: "split", // 'split' | 'graph' | 'tree' | 'syntax' | 'table'
    outputTab: "all", // 'all' | 'postfix' | 'nfa' | 'sim'
    simResult: null,
    simStepIdx: 0,
    sampleReport: null,
    autoTimer: null,
  };

  // DOM References
  const el = {
    regexInput: document.getElementById("regex-input"),
    plusUnion: document.getElementById("plus-union"),
    presetSelect: document.getElementById("preset-select"),
    convertBtn: document.getElementById("convert-btn"),
    errorBanner: document.getElementById("error-banner"),
    nfaInfo: document.getElementById("nfa-info"),
    inputTape: document.getElementById("input-tape"),
    testInput: document.getElementById("test-input"),
    simBtn: document.getElementById("sim-btn"),
    prevBtn: document.getElementById("prev-btn"),
    stepBtn: document.getElementById("step-btn"),
    autoBtn: document.getElementById("auto-btn"),
    resetBtn: document.getElementById("reset-btn"),
    samplesBtn: document.getElementById("samples-btn"),
    verdictPill: document.getElementById("verdict-pill"),
    splitView: document.getElementById("split-view"),
    singleView: document.getElementById("single-view"),
    tableView: document.getElementById("table-view"),
    splitGraphSvg: document.getElementById("split-graph-svg"),
    splitTreeSvg: document.getElementById("split-tree-svg"),
    singleSvg: document.getElementById("single-svg"),
    singleBadge: document.getElementById("single-badge"),
    transitionTable: document.getElementById("transition-table"),
    outputConsole: document.getElementById("output-console"),
    copyBtn: document.getElementById("copy-btn"),
    zoomOutBtn: document.getElementById("zoom-out-btn"),
    zoomFitBtn: document.getElementById("zoom-fit-btn"),
    zoomInBtn: document.getElementById("zoom-in-btn"),
  };

  // ---------------------------------------------------------------------------
  // Utilities
  // ---------------------------------------------------------------------------

  function stateSortKey(name) {
    const rest = name.slice(1);
    if (/^\d+$/.test(rest)) {
      return [0, parseInt(rest, 10), name.slice(0, 1)];
    }
    return [1, 0, name];
  }

  function compareStates(a, b) {
    const ka = stateSortKey(a);
    const kb = stateSortKey(b);
    if (ka[0] !== kb[0]) return ka[0] - kb[0];
    if (ka[1] !== kb[1]) return ka[1] - kb[1];
    return ka[2].localeCompare(kb[2]);
  }

  function escapeHtml(text) {
    return text
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function svgEl(tag, attrs = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    return node;
  }

  // ---------------------------------------------------------------------------
  // Pan & Zoom SVG Controller
  // ---------------------------------------------------------------------------

  const panZoomMap = new WeakMap();

  function attachPanZoom(svg) {
    const ctrl = {
      fitBox: { x: 0, y: 0, w: 600, h: 400 },
      viewBox: { x: 0, y: 0, w: 600, h: 400 },
      userAdjusted: false,
      dragging: false,
      lastClient: { x: 0, y: 0 },
    };
    panZoomMap.set(svg, ctrl);

    function applyBox() {
      const vb = ctrl.viewBox;
      svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
    }

    svg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      ctrl.dragging = true;
      ctrl.lastClient = { x: e.clientX, y: e.clientY };
      svg.setPointerCapture(e.pointerId);
    });

    svg.addEventListener("pointermove", (e) => {
      if (!ctrl.dragging) return;
      const rect = svg.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const dx = e.clientX - ctrl.lastClient.x;
      const dy = e.clientY - ctrl.lastClient.y;
      ctrl.lastClient = { x: e.clientX, y: e.clientY };

      const scale = Math.max(ctrl.viewBox.w / rect.width, ctrl.viewBox.h / rect.height);
      ctrl.viewBox.x -= dx * scale;
      ctrl.viewBox.y -= dy * scale;
      ctrl.userAdjusted = true;
      applyBox();
    });

    svg.addEventListener("pointerup", () => {
      ctrl.dragging = false;
    });
    svg.addEventListener("pointercancel", () => {
      ctrl.dragging = false;
    });

    svg.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const factor = e.deltaY < 0 ? 0.88 : 1 / 0.88;
        const rect = svg.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return;
        const rx = (e.clientX - rect.left) / rect.width;
        const ry = (e.clientY - rect.top) / rect.height;
        zoomSvgAt(svg, factor, rx, ry);
      },
      { passive: false }
    );

    svg.addEventListener("dblclick", () => resetSvgView(svg));
  }

  function setSvgFitBox(svg, box, refit) {
    const ctrl = panZoomMap.get(svg);
    if (!ctrl) return;
    ctrl.fitBox = { ...box };
    if (refit || !ctrl.userAdjusted) {
      ctrl.viewBox = { ...box };
      ctrl.userAdjusted = false;
    }
    const vb = ctrl.viewBox;
    svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
  }

  function zoomSvgAt(svg, scaleFactor, rx = 0.5, ry = 0.5) {
    const ctrl = panZoomMap.get(svg);
    if (!ctrl) return;
    const vb = ctrl.viewBox;
    const minW = Math.max(80, ctrl.fitBox.w * 0.25);
    const maxW = ctrl.fitBox.w * 4.0;
    const newW = Math.max(minW, Math.min(maxW, vb.w * scaleFactor));
    const ratio = newW / vb.w;
    const newH = vb.h * ratio;
    const wx = vb.x + vb.w * rx;
    const wy = vb.y + vb.h * ry;
    ctrl.viewBox = {
      x: wx - newW * rx,
      y: wy - newH * ry,
      w: newW,
      h: newH,
    };
    ctrl.userAdjusted = true;
    svg.setAttribute(
      "viewBox",
      `${ctrl.viewBox.x} ${ctrl.viewBox.y} ${ctrl.viewBox.w} ${ctrl.viewBox.h}`
    );
  }

  function resetSvgView(svg) {
    const ctrl = panZoomMap.get(svg);
    if (!ctrl) return;
    ctrl.viewBox = { ...ctrl.fitBox };
    ctrl.userAdjusted = false;
    svg.setAttribute(
      "viewBox",
      `${ctrl.viewBox.x} ${ctrl.viewBox.y} ${ctrl.viewBox.w} ${ctrl.viewBox.h}`
    );
  }

  attachPanZoom(el.splitGraphSvg);
  attachPanZoom(el.splitTreeSvg);
  attachPanZoom(el.singleSvg);

  // ---------------------------------------------------------------------------
  // Shared SVG Primitives
  // ---------------------------------------------------------------------------

  function initSvgDefs(svg) {
    svg.innerHTML = "";
    const defs = svgEl("defs");

    function addArrowMarker(id, color) {
      const marker = svgEl("marker", {
        id,
        viewBox: "0 0 10 10",
        refX: 8.5,
        refY: 5,
        markerWidth: 6.5,
        markerHeight: 6.5,
        orient: "auto-start-reverse",
      });
      marker.appendChild(svgEl("path", { d: "M 0 1.2 L 9 5 L 0 8.8 z", fill: color }));
      defs.appendChild(marker);
    }

    addArrowMarker("arrow-default", PALETTE.edge);
    addArrowMarker("arrow-active", PALETTE.edgeActive);
    svg.appendChild(defs);
  }

  function drawPillLabel(parent, x, y, text, active = false) {
    const charW = 7.2;
    const w = Math.max(20, text.length * charW + 12);
    const h = 19;
    const g = svgEl("g");
    g.appendChild(
      svgEl("rect", {
        x: x - w / 2,
        y: y - h / 2,
        width: w,
        height: h,
        rx: 6,
        fill: active ? "#FEF3C7" : PALETTE.edgePill,
        stroke: active ? PALETTE.edgeActive : PALETTE.edgePillBorder,
        "stroke-width": 1,
      })
    );
    const txt = svgEl("text", {
      x,
      y: y + 0.5,
      "text-anchor": "middle",
      "dominant-baseline": "central",
      "font-family": "Consolas, monospace",
      "font-size": 11.5,
      "font-weight": active ? "700" : "500",
      fill: active ? "#92400E" : PALETTE.edgeText,
    });
    txt.textContent = text;
    g.appendChild(txt);
    parent.appendChild(g);
  }

  function drawArrowPath(parent, d, label, labelPt, active = false) {
    parent.appendChild(
      svgEl("path", {
        d,
        fill: "none",
        stroke: active ? PALETTE.edgeActive : PALETTE.edge,
        "stroke-width": active ? 2.6 : 1.65,
        "stroke-linecap": "round",
        "marker-end": active ? "url(#arrow-active)" : "url(#arrow-default)",
      })
    );
    if (label) {
      drawPillLabel(parent, labelPt.x, labelPt.y, label, active);
    }
  }

  function getStateColors(stateName, nfa, simFrame, isFinal, accepted) {
    const active = simFrame && simFrame.active_states.includes(stateName);
    if (active) {
      if (isFinal && accepted === true) {
        return { fill: PALETTE.activeAccFill, stroke: PALETTE.activeAccBorder, sw: 2.8 };
      }
      if (isFinal && accepted === false) {
        return { fill: PALETTE.activeRejFill, stroke: PALETTE.activeRejBorder, sw: 2.8 };
      }
      return { fill: PALETTE.activeStepFill, stroke: PALETTE.activeStepBorder, sw: 2.8 };
    }
    if (nfa.accept_states.includes(stateName)) {
      return { fill: PALETTE.nodeAcceptTint, stroke: PALETTE.nodeBorder, sw: 1.9 };
    }
    if (stateName === nfa.start_state) {
      return { fill: PALETTE.nodeStartTint, stroke: PALETTE.nodeBorder, sw: 1.9 };
    }
    return { fill: PALETTE.nodeFill, stroke: PALETTE.nodeBorder, sw: 1.9 };
  }

  function drawStateCircle(parent, x, y, r, label, isAccept, colors) {
    const g = svgEl("g");
    g.appendChild(
      svgEl("circle", {
        cx: x,
        cy: y,
        r,
        fill: colors.fill,
        stroke: colors.stroke,
        "stroke-width": colors.sw,
      })
    );
    if (isAccept) {
      g.appendChild(
        svgEl("circle", {
          cx: x,
          cy: y,
          r: Math.max(4, r - 4.8),
          fill: "none",
          stroke: colors.stroke,
          "stroke-width": 1.4,
        })
      );
    }
    const txt = svgEl("text", {
      x,
      y: y + 0.5,
      "text-anchor": "middle",
      "dominant-baseline": "central",
      "font-family": '"Segoe UI", system-ui, sans-serif',
      "font-size": label.length <= 3 ? 12.5 : 10.5,
      "font-weight": "600",
      fill: "#0F172A",
    });
    txt.textContent = label;
    g.appendChild(txt);
    parent.appendChild(g);
  }

  function groupMergedEdges(nfa) {
    const merged = new Map(); // key: `${u}|||${v}` -> { u, v, syms: Set }
    for (const tr of nfa.transitions) {
      const key = `${tr.src}|||${tr.dst}`;
      if (!merged.has(key)) {
        merged.set(key, { u: tr.src, v: tr.dst, syms: new Set() });
      }
      merged.get(key).syms.add(tr.symbol);
    }
    return merged;
  }

  function formatSymSet(syms) {
    return Array.from(syms)
      .sort((a, b) => {
        if (a === EPSILON && b !== EPSILON) return -1;
        if (b === EPSILON && a !== EPSILON) return 1;
        return a.localeCompare(b);
      })
      .join(", ");
  }

  function isEdgeActive(u, v, syms, simFrame) {
    if (!simFrame) return false;
    for (const [eu, esym, ev] of simFrame.active_edges) {
      if (eu === u && ev === v && syms.has(esym)) {
        return true;
      }
    }
    return false;
  }

  function circleExit(cx, cy, r, tx, ty) {
    const dx = tx - cx;
    const dy = ty - cy;
    const d = Math.hypot(dx, dy) || 1;
    return { x: cx + (dx / d) * r, y: cy + (dy / d) * r };
  }

  // ---------------------------------------------------------------------------
  // Renderer 1: Layered ε-NFA State Graph
  // ---------------------------------------------------------------------------

  function computeStateGraphLayout(nfa, merged) {
    const adj = new Map();
    for (const s of nfa.states) adj.set(s, []);
    for (const { u, v } of merged.values()) {
      if (u !== v && adj.has(u)) adj.get(u).push(v);
    }
    for (const [u, list] of adj.entries()) {
      list.sort((a, b) => {
        const ea = merged.get(`${u}|||${a}`)?.syms.has(EPSILON) ? 0 : 1;
        const eb = merged.get(`${u}|||${b}`)?.syms.has(EPSILON) ? 0 : 1;
        if (ea !== eb) return ea - eb;
        return compareStates(a, b);
      });
    }

    const visited = new Set();
    const onStack = new Set();
    const postOrder = [];
    const dagEdges = [];

    function dfs(u) {
      visited.add(u);
      onStack.add(u);
      for (const v of adj.get(u) || []) {
        if (!visited.has(v)) {
          dagEdges.push([u, v]);
          dfs(v);
        } else if (!onStack.has(v)) {
          dagEdges.push([u, v]);
        }
      }
      onStack.delete(u);
      postOrder.push(u);
    }

    if (adj.has(nfa.start_state)) dfs(nfa.start_state);
    for (const st of nfa.states) {
      if (!visited.has(st)) dfs(st);
    }

    const topo = postOrder.slice().reverse();
    const topoIdx = new Map(topo.map((s, idx) => [s, idx]));
    const fwd = new Map(nfa.states.map((s) => [s, []]));
    for (const [u, v] of dagEdges) {
      if (topoIdx.get(u) < topoIdx.get(v)) {
        fwd.get(u).push(v);
      }
    }

    const col = new Map(nfa.states.map((s) => [s, 0]));
    for (const u of topo) {
      for (const v of fwd.get(u) || []) {
        if (col.get(v) < col.get(u) + 1) {
          col.set(v, col.get(u) + 1);
        }
      }
    }

    const columns = new Map();
    for (const st of topo) {
      const c = col.get(st);
      if (!columns.has(c)) columns.set(c, []);
      columns.get(c).push(st);
    }

    const colSpacing = 138;
    const rowSpacing = 98;
    const pos = new Map();
    for (const cIdx of Array.from(columns.keys()).sort((a, b) => a - b)) {
      const group = columns.get(cIdx);
      const totalH = (group.length - 1) * rowSpacing;
      const yStart = -totalH / 2;
      group.forEach((st, rIdx) => {
        pos.set(st, { x: 95 + cIdx * colSpacing, y: yStart + rIdx * rowSpacing });
      });
    }
    return pos;
  }

  function renderStateGraph(svg, nfa, simFrame, isFinal, accepted, refit) {
    initSvgDefs(svg);
    const merged = groupMergedEdges(nfa);
    const pos = computeStateGraphLayout(nfa, merged);
    const R = 24;

    const xs = Array.from(pos.values()).map((p) => p.x);
    const ys = Array.from(pos.values()).map((p) => p.y);
    const minX = (xs.length ? Math.min(...xs) : 100) - 80;
    const maxX = (xs.length ? Math.max(...xs) : 100) + 65;
    const minY = (ys.length ? Math.min(...ys) : 0) - 92;
    const maxY = (ys.length ? Math.max(...ys) : 0) + 92;
    setSvgFitBox(svg, { x: minX, y: minY, w: maxX - minX, h: maxY - minY }, refit);

    const edgeLayer = svgEl("g");
    const nodeLayer = svgEl("g");
    svg.appendChild(edgeLayer);
    svg.appendChild(nodeLayer);

    // Incoming start arrow
    if (pos.has(nfa.start_state)) {
      const sp = pos.get(nfa.start_state);
      drawArrowPath(
        edgeLayer,
        `M ${sp.x - R - 38} ${sp.y} L ${sp.x - R - 2} ${sp.y}`,
        "",
        { x: 0, y: 0 },
        false
      );
      const lbl = svgEl("text", {
        x: sp.x - R - 42,
        y: sp.y - 9,
        "font-family": '"Segoe UI", system-ui, sans-serif',
        "font-size": 10.5,
        fill: "#475569",
      });
      lbl.textContent = "start";
      edgeLayer.appendChild(lbl);
    }

    const sortedEdges = Array.from(merged.values()).sort(
      (a, b) => compareStates(a.u, b.u) || compareStates(a.v, b.v)
    );

    for (const { u, v, syms } of sortedEdges) {
      if (!pos.has(u) || !pos.has(v)) continue;
      const label = formatSymSet(syms);
      const active = isEdgeActive(u, v, syms, simFrame);
      const p1 = pos.get(u);
      const p2 = pos.get(v);

      if (u === v) {
        const s0 = { x: p1.x - 12, y: p1.y - R + 2 };
        const c1 = { x: p1.x - 30, y: p1.y - R - 48 };
        const c2 = { x: p1.x + 30, y: p1.y - R - 48 };
        const s1 = { x: p1.x + 12, y: p1.y - R + 2 };
        drawArrowPath(
          edgeLayer,
          `M ${s0.x} ${s0.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${s1.x} ${s1.y}`,
          label,
          { x: p1.x, y: p1.y - R - 40 },
          active
        );
        continue;
      }

      const dx = p2.x - p1.x;
      const dy = p2.y - p1.y;
      const dist = Math.hypot(dx, dy) || 1;
      const ux = dx / dist;
      const uy = dy / dist;
      const hasReverse = merged.has(`${v}|||${u}`);

      if (hasReverse) {
        const nx = -uy;
        const ny = ux;
        const ctrl = {
          x: (p1.x + p2.x) / 2 + nx * 34,
          y: (p1.y + p2.y) / 2 + ny * 34,
        };
        const a0 = circleExit(p1.x, p1.y, R, ctrl.x, ctrl.y);
        const a2 = circleExit(p2.x, p2.y, R + 2, ctrl.x, ctrl.y);
        drawArrowPath(
          edgeLayer,
          `M ${a0.x} ${a0.y} Q ${ctrl.x} ${ctrl.y} ${a2.x} ${a2.y}`,
          label,
          {
            x: 0.25 * a0.x + 0.5 * ctrl.x + 0.25 * a2.x,
            y: 0.25 * a0.y + 0.5 * ctrl.y + 0.25 * a2.y,
          },
          active
        );
      } else if (p2.x > p1.x && Math.abs(p2.x - p1.x) <= 155) {
        const a0 = { x: p1.x + ux * R, y: p1.y + uy * R };
        const a2 = { x: p2.x - ux * (R + 2), y: p2.y - uy * (R + 2) };
        drawArrowPath(
          edgeLayer,
          `M ${a0.x} ${a0.y} L ${a2.x} ${a2.y}`,
          label,
          { x: (a0.x + a2.x) / 2, y: (a0.y + a2.y) / 2 },
          active
        );
      } else if (p2.x > p1.x) {
        const span = Math.max(1, (p2.x - p1.x) / 138);
        const ctrl = {
          x: (p1.x + p2.x) / 2,
          y: Math.min(p1.y, p2.y) - (42 + 14 * span),
        };
        const a0 = circleExit(p1.x, p1.y, R, ctrl.x, ctrl.y);
        const a2 = circleExit(p2.x, p2.y, R + 2, ctrl.x, ctrl.y);
        drawArrowPath(
          edgeLayer,
          `M ${a0.x} ${a0.y} Q ${ctrl.x} ${ctrl.y} ${a2.x} ${a2.y}`,
          label,
          {
            x: 0.25 * a0.x + 0.5 * ctrl.x + 0.25 * a2.x,
            y: 0.25 * a0.y + 0.5 * ctrl.y + 0.25 * a2.y,
          },
          active
        );
      } else {
        const span = Math.max(1, Math.abs(p1.x - p2.x) / 138);
        const ctrl =
          Math.abs(p1.x - p2.x) < 15
            ? { x: p1.x + 54, y: (p1.y + p2.y) / 2 }
            : { x: (p1.x + p2.x) / 2, y: Math.max(p1.y, p2.y) + (50 + 16 * span) };
        const a0 = circleExit(p1.x, p1.y, R, ctrl.x, ctrl.y);
        const a2 = circleExit(p2.x, p2.y, R + 2, ctrl.x, ctrl.y);
        drawArrowPath(
          edgeLayer,
          `M ${a0.x} ${a0.y} Q ${ctrl.x} ${ctrl.y} ${a2.x} ${a2.y}`,
          label,
          {
            x: 0.25 * a0.x + 0.5 * ctrl.x + 0.25 * a2.x,
            y: 0.25 * a0.y + 0.5 * ctrl.y + 0.25 * a2.y,
          },
          active
        );
      }
    }

    for (const st of nfa.states) {
      const p = pos.get(st);
      const colors = getStateColors(st, nfa, simFrame, isFinal, accepted);
      drawStateCircle(
        nodeLayer,
        p.x,
        p.y,
        R,
        st,
        nfa.accept_states.includes(st),
        colors
      );
    }
  }

  // ---------------------------------------------------------------------------
  // Renderer 2: Graphical ε-NFA Transition Tree
  // ---------------------------------------------------------------------------

  function buildNFATree(nfa) {
    const merged = groupMergedEdges(nfa);
    const outgoing = new Map(nfa.states.map((s) => [s, []]));
    for (const { u, v, syms } of merged.values()) {
      if (outgoing.has(u)) outgoing.get(u).push({ target: v, syms });
    }

    const root = {
      state: nfa.start_state,
      edgeLabel: "",
      rawSyms: new Set(),
      isRef: false,
      children: [],
      x: 0,
      y: 0,
      width: 86,
    };
    const claimed = new Set([nfa.start_state]);
    const queue = [root];

    while (queue.length > 0) {
      const node = queue.shift();
      const edges = (outgoing.get(node.state) || []).slice().sort((a, b) => {
        const ca = claimed.has(a.target) ? 1 : 0;
        const cb = claimed.has(b.target) ? 1 : 0;
        if (ca !== cb) return ca - cb;
        return compareStates(a.target, b.target);
      });

      for (const { target, syms } of edges) {
        const lbl = formatSymSet(syms);
        if (!claimed.has(target)) {
          claimed.add(target);
          const child = {
            state: target,
            edgeLabel: lbl,
            rawSyms: syms,
            isRef: false,
            children: [],
            x: 0,
            y: 0,
            width: 86,
          };
          node.children.push(child);
          queue.push(child);
        } else {
          node.children.push({
            state: target,
            edgeLabel: lbl,
            rawSyms: syms,
            isRef: true,
            children: [],
            x: 0,
            y: 0,
            width: 86,
          });
        }
      }
    }
    return root;
  }

  function layoutTree(root, leafW = 86, levelH = 92) {
    function measure(node) {
      if (!node.children.length) {
        node.width = leafW;
        return node.width;
      }
      const total = node.children.reduce((acc, c) => acc + measure(c), 0);
      node.width = Math.max(leafW, total);
      return node.width;
    }

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    function assign(node, left, depth) {
      node.x = left + node.width / 2;
      node.y = 48 + depth * levelH;
      minX = Math.min(minX, node.x - 48);
      minY = Math.min(minY, node.y - 38);
      maxX = Math.max(maxX, node.x + 48);
      maxY = Math.max(maxY, node.y + 44);

      let currX = left;
      for (const child of node.children) {
        assign(child, currX, depth + 1);
        currX += child.width;
      }
    }

    measure(root);
    assign(root, 0, 0);
    return { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
  }

  function renderNFATree(svg, nfa, simFrame, isFinal, accepted, refit) {
    initSvgDefs(svg);
    const root = buildNFATree(nfa);
    const box = layoutTree(root, 86, 92);
    setSvgFitBox(svg, box, refit);

    const edgeLayer = svgEl("g");
    const nodeLayer = svgEl("g");
    svg.appendChild(edgeLayer);
    svg.appendChild(nodeLayer);
    const R = 20;

    function drawEdges(node) {
      for (const child of node.children) {
        const active = isEdgeActive(node.state, child.state, child.rawSyms, simFrame);
        const y0 = node.y + R;
        const y1 = child.y - (child.isRef ? 14 : R + 2);
        drawArrowPath(
          edgeLayer,
          `M ${node.x} ${y0} L ${child.x} ${y1}`,
          child.edgeLabel,
          { x: node.x + (child.x - node.x) * 0.52, y: y0 + (y1 - y0) * 0.52 },
          active
        );
        drawEdges(child);
      }
    }

    function drawNodes(node) {
      const colors = getStateColors(node.state, nfa, simFrame, isFinal, accepted);
      if (node.isRef) {
        const isAcc = nfa.accept_states.includes(node.state);
        const tag = `↻ ${node.state}${isAcc ? "*" : ""}`;
        const pw = Math.max(44, tag.length * 7.5 + 14);
        const ph = 24;
        const g = svgEl("g");
        g.appendChild(
          svgEl("rect", {
            x: node.x - pw / 2,
            y: node.y - ph / 2,
            width: pw,
            height: ph,
            rx: 10,
            fill: colors.fill !== PALETTE.nodeFill ? colors.fill : PALETTE.refFill,
            stroke: colors.sw > 2 ? colors.stroke : PALETTE.refBorder,
            "stroke-width": colors.sw > 2 ? 2.2 : 1.3,
            "stroke-dasharray": "4 3",
          })
        );
        const txt = svgEl("text", {
          x: node.x,
          y: node.y + 0.5,
          "text-anchor": "middle",
          "dominant-baseline": "central",
          "font-family": '"Segoe UI", system-ui, sans-serif',
          "font-size": 11,
          "font-weight": "600",
          fill: "#334155",
        });
        txt.textContent = tag;
        g.appendChild(txt);
        nodeLayer.appendChild(g);
      } else {
        drawStateCircle(
          nodeLayer,
          node.x,
          node.y,
          R,
          node.state,
          nfa.accept_states.includes(node.state),
          colors
        );
        if (node.state === nfa.start_state) {
          const stLbl = svgEl("text", {
            x: node.x,
            y: node.y - R - 10,
            "text-anchor": "middle",
            "font-family": '"Segoe UI", system-ui, sans-serif',
            "font-size": 9.5,
            "font-weight": "700",
            fill: "#2563EB",
          });
          stLbl.textContent = "START";
          nodeLayer.appendChild(stLbl);
        }
      }
      for (const child of node.children) {
        drawNodes(child);
      }
    }

    drawEdges(root);
    drawNodes(root);
  }

  // ---------------------------------------------------------------------------
  // Renderer 3: Regex Syntax Tree (AST + Thompson Spans)
  // ---------------------------------------------------------------------------

  function wrapAst(node) {
    return {
      node,
      children: (node.children || []).map(wrapAst),
      x: 0,
      y: 0,
      width: 96,
    };
  }

  function renderSyntaxTree(svg, astRoot, refit) {
    initSvgDefs(svg);
    const visRoot = wrapAst(astRoot);
    const box = layoutTree(visRoot, 96, 96);
    box.h += 18;
    setSvgFitBox(svg, box, refit);

    const edgeLayer = svgEl("g");
    const nodeLayer = svgEl("g");
    svg.appendChild(edgeLayer);
    svg.appendChild(nodeLayer);

    function drawEdges(v) {
      for (const c of v.children) {
        drawArrowPath(
          edgeLayer,
          `M ${v.x} ${v.y + 18} L ${c.x} ${c.y - 20}`,
          "",
          { x: 0, y: 0 },
          false
        );
        drawEdges(c);
      }
    }

    function drawNodes(v) {
      const isLeaf = v.node.op === "SYM" || v.node.op === "EPS";
      const fill = isLeaf ? PALETTE.astSymFill : PALETTE.astOpFill;
      const stroke = isLeaf ? PALETTE.astSymBorder : PALETTE.astOpBorder;

      const g = svgEl("g");
      g.appendChild(
        svgEl("circle", {
          cx: v.x,
          cy: v.y,
          r: 18,
          fill,
          stroke,
          "stroke-width": 2,
        })
      );
      const txt = svgEl("text", {
        x: v.x,
        y: v.y + 0.5,
        "text-anchor": "middle",
        "dominant-baseline": "central",
        "font-family": "Consolas, monospace",
        "font-size": 14,
        "font-weight": "700",
        fill: "#0F172A",
      });
      txt.textContent = v.node.label;
      g.appendChild(txt);

      if (v.node.nfa_start && v.node.nfa_accept) {
        const spanTxt = `${v.node.nfa_start}→${v.node.nfa_accept}`;
        const pw = Math.max(50, spanTxt.length * 6.8 + 14);
        const by = v.y + 29;
        g.appendChild(
          svgEl("rect", {
            x: v.x - pw / 2,
            y: by - 8.5,
            width: pw,
            height: 17,
            rx: 6,
            fill: PALETTE.astSpanBg,
            stroke: "#E2E8F0",
            "stroke-width": 1,
          })
        );
        const sTxt = svgEl("text", {
          x: v.x,
          y: by + 0.5,
          "text-anchor": "middle",
          "dominant-baseline": "central",
          "font-family": "Consolas, monospace",
          "font-size": 10.5,
          fill: PALETTE.astSpanFg,
        });
        sTxt.textContent = spanTxt;
        g.appendChild(sTxt);
      }

      nodeLayer.appendChild(g);
      for (const c of v.children) drawNodes(c);
    }

    drawEdges(visRoot);
    drawNodes(visRoot);
  }

  // ---------------------------------------------------------------------------
  // Renderer 4: Transition Table
  // ---------------------------------------------------------------------------

  function renderTransitionTable(tableEl, nfa) {
    const symbols = [...nfa.alphabet, EPSILON];
    const lookup = new Map();
    for (const tr of nfa.transitions) {
      const k = `${tr.src}|||${tr.symbol}`;
      if (!lookup.has(k)) lookup.set(k, []);
      lookup.get(k).push(tr.dst);
    }

    let html = "<thead><tr><th>State</th><th>Role</th>";
    for (const sym of symbols) {
      html += `<th>${escapeHtml(sym)}</th>`;
    }
    html += "</tr></thead><tbody>";

    for (const st of nfa.states) {
      const isS = st === nfa.start_state;
      const isA = nfa.accept_states.includes(st);
      const role = isS && isA ? "→* Both" : isS ? "→ Start" : isA ? "* Accept" : "—";
      html += `<tr><td><strong>${escapeHtml(st)}</strong></td><td>${escapeHtml(role)}</td>`;
      for (const sym of symbols) {
        const dsts = (lookup.get(`${st}|||${sym}`) || []).slice().sort(compareStates);
        const cell = dsts.length ? `{ ${dsts.join(", ")} }` : "—";
        html += `<td>${escapeHtml(cell)}</td>`;
      }
      html += "</tr>";
    }
    html += "</tbody>";
    tableEl.innerHTML = html;
  }

  // ---------------------------------------------------------------------------
  // UI Refreshers & Simulation Controls
  // ---------------------------------------------------------------------------

  function currentSimParams() {
    if (!state.simResult || !state.simResult.frames.length) {
      return { frame: null, isFinal: false, accepted: null };
    }
    const idx = Math.max(0, Math.min(state.simStepIdx, state.simResult.frames.length - 1));
    return {
      frame: state.simResult.frames[idx],
      isFinal: idx === state.simResult.frames.length - 1,
      accepted: state.simResult.accepted,
    };
  }

  function renderInputTape() {
    const raw = el.testInput.value;
    const text = raw === EPSILON ? "" : raw;
    if (!text.length) {
      el.inputTape.innerHTML = `<span class="tape-cell ${state.simResult ? "current" : ""}">ε</span>`;
      return;
    }
    const { frame } = currentSimParams();
    const activeCharIdx = frame ? frame.char_index : -1;
    let html = "";
    for (let i = 0; i < text.length; i++) {
      let cls = "tape-cell";
      if (frame) {
        if (i === activeCharIdx) cls += " current";
        else if (i < activeCharIdx) cls += " done";
      }
      html += `<span class="${cls}">${escapeHtml(text[i])}</span>`;
    }
    el.inputTape.innerHTML = html;
  }

  function updateVerdict() {
    const pill = el.verdictPill;
    pill.className = "verdict-pill";
    if (!state.simResult) {
      pill.textContent = "READY";
      return;
    }
    const total = state.simResult.frames.length - 1;
    if (state.simStepIdx < total) {
      pill.textContent = `STEP ${state.simStepIdx}/${total}`;
      pill.classList.add("step");
    } else if (state.simResult.accepted) {
      pill.textContent = "ACCEPTED";
      pill.classList.add("accepted");
    } else {
      pill.textContent = "REJECTED";
      pill.classList.add("rejected");
    }
  }

  function refreshVisuals(refit = true) {
    if (!state.conversion) return;
    const { nfa, ast } = state.conversion;
    const { frame, isFinal, accepted } = currentSimParams();

    el.splitView.hidden = state.viewMode !== "split";
    el.singleView.hidden = !["graph", "tree", "syntax"].includes(state.viewMode);
    el.tableView.hidden = state.viewMode !== "table";

    const hideZoom = state.viewMode === "table";
    el.zoomOutBtn.disabled = hideZoom;
    el.zoomFitBtn.disabled = hideZoom;
    el.zoomInBtn.disabled = hideZoom;

    if (state.viewMode === "split") {
      renderStateGraph(el.splitGraphSvg, nfa, frame, isFinal, accepted, refit);
      renderNFATree(el.splitTreeSvg, nfa, frame, isFinal, accepted, refit);
    } else if (state.viewMode === "graph") {
      el.singleBadge.textContent = "ε-NFA — State Diagram";
      renderStateGraph(el.singleSvg, nfa, frame, isFinal, accepted, refit);
    } else if (state.viewMode === "tree") {
      el.singleBadge.textContent = "ε-NFA — Graphical Transition Tree";
      renderNFATree(el.singleSvg, nfa, frame, isFinal, accepted, refit);
    } else if (state.viewMode === "syntax") {
      el.singleBadge.textContent = "Regex Syntax Tree (AST + Thompson Spans)";
      renderSyntaxTree(el.singleSvg, ast, refit);
    } else if (state.viewMode === "table") {
      renderTransitionTable(el.transitionTable, nfa);
    }
  }

  function formatConsoleLines(text) {
    return text
      .split("\n")
      .map((line) => {
        const safe = escapeHtml(line);
        if (
          line.startsWith("PHASE ") ||
          line.startsWith("SIMULATION TRACE") ||
          line.startsWith("SAMPLE BATCH")
        ) {
          return `<div class="log-phase">${safe}</div>`;
        }
        if (line.startsWith("----")) {
          return `<div class="log-divider">${safe}</div>`;
        }
        if (
          line.startsWith("Step ") ||
          line.startsWith("Formal 5-Tuple") ||
          line.startsWith("Per-State")
        ) {
          return `<div class="log-step">${safe}</div>`;
        }
        if (line.includes("ACCEPTED")) {
          return `<div class="log-accept">${safe}</div>`;
        }
        if (line.includes("REJECTED")) {
          return `<div class="log-reject">${safe}</div>`;
        }
        return `<div>${safe || "&nbsp;"}</div>`;
      })
      .join("");
  }

  function refreshOutputConsole() {
    if (!state.conversion) return;
    let text = "";
    if (state.outputTab === "sim") {
      const parts = [];
      if (state.sampleReport) parts.push(state.sampleReport);
      if (state.simResult) parts.push(state.simResult.trace_text);
      text = parts.length
        ? parts.join("\n\n")
        : "SIMULATION OUTPUT\n" +
          "-".repeat(60) +
          "\nEnter a test string above and click 'Simulate', 'Step ▶', or 'Sample Tests'.";
    } else {
      text = state.conversion.manual_steps[state.outputTab] || state.conversion.manual_steps.all;
      if (state.outputTab === "all" && state.simResult) {
        text += "\n\n" + state.simResult.trace_text;
      }
    }
    el.outputConsole.innerHTML = formatConsoleLines(text);
  }

  function updateActivePills() {
    document.querySelectorAll(".view-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === state.viewMode);
    });
    document.querySelectorAll(".out-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === state.outputTab);
    });
  }

  function refreshAll(refit = true) {
    updateActivePills();
    renderInputTape();
    updateVerdict();
    refreshVisuals(refit);
    refreshOutputConsole();
  }

  // ---------------------------------------------------------------------------
  // API Calls & Actions
  // ---------------------------------------------------------------------------

  async function apiPost(endpoint, payload) {
    const resp = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || "Request failed.");
    }
    return data;
  }

  function stopAuto() {
    if (state.autoTimer !== null) {
      clearInterval(state.autoTimer);
      state.autoTimer = null;
    }
    el.autoBtn.textContent = "Auto ▶";
  }

  function showError(msg) {
    if (msg) {
      el.errorBanner.textContent = `Syntax Error: ${msg}`;
      el.errorBanner.hidden = false;
    } else {
      el.errorBanner.textContent = "";
      el.errorBanner.hidden = true;
    }
  }

  async function convertCurrent() {
    stopAuto();
    showError("");
    try {
      const data = await apiPost("/api/convert", {
        regex: el.regexInput.value,
        plus_as_union: el.plusUnion.checked,
      });
      state.conversion = data;
      state.simResult = null;
      state.simStepIdx = 0;
      state.sampleReport = null;
      state.outputTab = "all";

      const nfa = data.nfa;
      el.nfaInfo.textContent =
        `ε-NFA  •  States: ${nfa.states.length}  •  ` +
        `Transitions: ${nfa.transition_count}  •  ` +
        `Start: ${nfa.start_state}  •  Accept: ${nfa.accept_states.join(", ")}`;
      refreshAll(true);
    } catch (err) {
      showError(err.message);
      el.verdictPill.className = "verdict-pill rejected";
      el.verdictPill.textContent = "ERROR";
    }
  }

  async function fetchSimulation() {
    showError("");
    const data = await apiPost("/api/simulate", {
      regex: el.regexInput.value,
      plus_as_union: el.plusUnion.checked,
      test_string: el.testInput.value,
    });
    return data;
  }

  async function runSimulate() {
    stopAuto();
    state.sampleReport = null;
    try {
      const sim = await fetchSimulation();
      state.simResult = sim;
      state.simStepIdx = sim.frames.length - 1;
      state.outputTab = "sim";
      refreshAll(false);
    } catch (err) {
      showError(err.message);
    }
  }

  async function stepSimulation(delta) {
    stopAuto();
    state.sampleReport = null;
    const raw = el.testInput.value;
    const normalized = raw === EPSILON ? "" : raw;
    try {
      if (!state.simResult || state.simResult.input_string !== normalized) {
        state.simResult = await fetchSimulation();
        state.simStepIdx = 0;
      } else {
        const nextIdx = state.simStepIdx + delta;
        if (nextIdx >= 0 && nextIdx < state.simResult.frames.length) {
          state.simStepIdx = nextIdx;
        }
      }
      state.outputTab = "sim";
      refreshAll(false);
    } catch (err) {
      showError(err.message);
    }
  }

  async function toggleAuto() {
    if (state.autoTimer !== null) {
      stopAuto();
      return;
    }
    state.sampleReport = null;
    try {
      state.simResult = await fetchSimulation();
      state.simStepIdx = 0;
      state.outputTab = "sim";
      el.autoBtn.textContent = "Pause";
      refreshAll(false);

      state.autoTimer = setInterval(() => {
        if (!state.simResult || state.simStepIdx >= state.simResult.frames.length - 1) {
          stopAuto();
          return;
        }
        state.simStepIdx += 1;
        refreshAll(false);
      }, 650);
    } catch (err) {
      showError(err.message);
    }
  }

  function resetSimulation() {
    stopAuto();
    state.simResult = null;
    state.simStepIdx = 0;
    state.sampleReport = null;
    refreshAll(false);
  }

  async function runSampleTests() {
    stopAuto();
    showError("");
    try {
      const data = await apiPost("/api/samples", {
        regex: el.regexInput.value,
        plus_as_union: el.plusUnion.checked,
      });
      const lines = [
        "SAMPLE BATCH TEST (ε-NFA)",
        "-".repeat(60),
        `Regex: ${data.regex}`,
        "",
        `${"Test String".padEnd(18)} ${"Length".padEnd(8)} Verdict`,
        "-".repeat(42),
      ];
      for (const s of data.samples) {
        const verdict = s.accepted ? "ACCEPTED" : "REJECTED";
        lines.push(`${s.display.padEnd(18)} ${String(s.length).padEnd(8)} ${verdict}`);
      }
      state.sampleReport = lines.join("\n");
      state.outputTab = "sim";
      updateActivePills();
      refreshOutputConsole();
    } catch (err) {
      showError(err.message);
    }
  }

  // ---------------------------------------------------------------------------
  // Event Bindings
  // ---------------------------------------------------------------------------

  el.convertBtn.addEventListener("click", convertCurrent);
  el.regexInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") convertCurrent();
  });
  el.plusUnion.addEventListener("change", convertCurrent);

  el.presetSelect.addEventListener("change", () => {
    const val = el.presetSelect.value;
    if (!val) return;
    const sepIdx = val.lastIndexOf("|");
    if (sepIdx !== -1) {
      el.regexInput.value = val.slice(0, sepIdx);
      el.testInput.value = val.slice(sepIdx + 1);
      convertCurrent();
    }
  });

  document.querySelectorAll(".op-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const sym = btn.dataset.insert || "";
      const start = el.regexInput.selectionStart ?? el.regexInput.value.length;
      const end = el.regexInput.selectionEnd ?? el.regexInput.value.length;
      const v = el.regexInput.value;
      el.regexInput.value = v.slice(0, start) + sym + v.slice(end);
      el.regexInput.focus();
      el.regexInput.setSelectionRange(start + sym.length, start + sym.length);
    });
  });

  el.testInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") runSimulate();
  });
  el.testInput.addEventListener("input", renderInputTape);
  el.simBtn.addEventListener("click", runSimulate);
  el.prevBtn.addEventListener("click", () => stepSimulation(-1));
  el.stepBtn.addEventListener("click", () => stepSimulation(1));
  el.autoBtn.addEventListener("click", toggleAuto);
  el.resetBtn.addEventListener("click", resetSimulation);
  el.samplesBtn.addEventListener("click", runSampleTests);

  document.querySelectorAll(".view-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.viewMode = btn.dataset.view;
      updateActivePills();
      refreshVisuals(true);
    });
  });

  document.querySelectorAll(".out-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.outputTab = btn.dataset.tab;
      updateActivePills();
      refreshOutputConsole();
    });
  });

  el.zoomInBtn.addEventListener("click", () => {
    if (state.viewMode === "split") {
      zoomSvgAt(el.splitGraphSvg, 0.85);
      zoomSvgAt(el.splitTreeSvg, 0.85);
    } else if (["graph", "tree", "syntax"].includes(state.viewMode)) {
      zoomSvgAt(el.singleSvg, 0.85);
    }
  });

  el.zoomOutBtn.addEventListener("click", () => {
    if (state.viewMode === "split") {
      zoomSvgAt(el.splitGraphSvg, 1 / 0.85);
      zoomSvgAt(el.splitTreeSvg, 1 / 0.85);
    } else if (["graph", "tree", "syntax"].includes(state.viewMode)) {
      zoomSvgAt(el.singleSvg, 1 / 0.85);
    }
  });

  el.zoomFitBtn.addEventListener("click", () => {
    if (state.viewMode === "split") {
      resetSvgView(el.splitGraphSvg);
      resetSvgView(el.splitTreeSvg);
    } else if (["graph", "tree", "syntax"].includes(state.viewMode)) {
      resetSvgView(el.singleSvg);
    }
  });

  el.copyBtn.addEventListener("click", async () => {
    const text = el.outputConsole.innerText.trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      el.copyBtn.textContent = "Copied!";
      setTimeout(() => {
        el.copyBtn.textContent = "Copy";
      }, 1200);
    } catch {
      // Clipboard API fallback ignored if restricted
    }
  });

  // Initial conversion on page load
  convertCurrent();
})();
