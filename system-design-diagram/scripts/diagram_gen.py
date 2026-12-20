#!/usr/bin/env python3
"""
diagram_gen.py - Gera diagramas de system design a partir de uma spec JSON.

Saídas:
  - .excalidraw  (abre em excalidraw.com: menu > Open, ou arrastar o arquivo)
  - .mmd         (Mermaid: README/PR/ADR, FigJam via generate_diagram, mermaid.live)

Uso:
  python3 diagram_gen.py spec.json -o saida            # gera saida.excalidraw e saida.mmd
  python3 diagram_gen.py spec.json -o saida --only excalidraw
  python3 diagram_gen.py --validate arquivo.excalidraw  # só valida um arquivo existente

Tipos de spec suportados (campo "type"):
  - "architecture" (default): context, container, component, deployment, dataflow...
  - "sequence": participantes + mensagens (UML-like)

Veja ../assets/example-architecture.json e ../assets/example-sequence.json.
"""
import argparse
import json
import random
import sys
import time
from collections import defaultdict, deque

# --------------------------------------------------------------------------
# Visual language (mantenha em sincronia com references/notation.md)
# --------------------------------------------------------------------------
STROKE = "#1e1e1e"
KINDS = {
    # kind: (shape, background, stroke_style, c4_type_label)
    "person":    ("ellipse",   "#d0bfff", "solid",  "Person"),
    "client":    ("rectangle", "#a5d8ff", "solid",  "Client"),
    "gateway":   ("rectangle", "#99e9f2", "solid",  "Gateway"),
    "lb":        ("rectangle", "#99e9f2", "solid",  "Load Balancer"),
    "cdn":       ("rectangle", "#99e9f2", "solid",  "CDN"),
    "service":   ("rectangle", "#b2f2bb", "solid",  "Service"),
    "worker":    ("rectangle", "#b2f2bb", "solid",  "Worker"),
    "function":  ("rectangle", "#b2f2bb", "solid",  "Function"),
    "component": ("rectangle", "#d3f9d8", "solid",  "Component"),
    "database":  ("rectangle", "#ffec99", "solid",  "Database"),
    "cache":     ("rectangle", "#ffd8a8", "solid",  "Cache"),
    "storage":   ("rectangle", "#ffec99", "solid",  "Object Storage"),
    "search":    ("rectangle", "#ffec99", "solid",  "Search Index"),
    "queue":     ("rectangle", "#ffc9c9", "solid",  "Queue"),
    "topic":     ("rectangle", "#ffc9c9", "solid",  "Topic / Stream"),
    "external":  ("rectangle", "#e9ecef", "dashed", "External System"),
    "system":    ("rectangle", "#a5d8ff", "solid",  "Software System"),
    "decision":  ("diamond",   "#fff3bf", "solid",  "Decision"),
    "note":      ("rectangle", "#fff9db", "dotted", "Note"),
}
EDGE_STYLES = {
    # style: (strokeStyle, endArrowhead, legend text)
    "sync":   ("solid",  "arrow", "Chamada síncrona (request/response)"),
    "async":  ("dashed", "arrow", "Assíncrono (evento/mensagem)"),
    "return": ("dotted", "arrow", "Retorno / resposta"),
    "data":   ("solid",  "triangle", "Fluxo de dados / replicação"),
}

NODE_W, NODE_H = 240, 110
GAP_X, GAP_Y = 140, 70
MARGIN_X, MARGIN_Y = 80, 160
FONT = 5        # 5 = Excalifont (padrão atual, mão-livre); 1 = Virgil; 2 = Helvetica; 3 = Cascadia
FONT_SIZE = 18
LINE_H = 1.25


def _rid():
    return random.randint(1, 2**31 - 1)


def _now():
    return int(time.time() * 1000)


def _base(eid, etype, x, y, w, h, **kw):
    el = {
        "id": eid, "type": etype, "x": x, "y": y, "width": w, "height": h,
        "angle": 0, "strokeColor": STROKE, "backgroundColor": "transparent",
        "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid",
        "roughness": 1, "opacity": 100, "groupIds": [], "frameId": None,
        "roundness": None, "seed": _rid(), "version": 1, "versionNonce": _rid(),
        "isDeleted": False, "boundElements": None, "updated": _now(),
        "link": None, "locked": False,
    }
    el.update(kw)
    return el


def _text_size(text, size):
    lines = text.split("\n")
    w = max(len(l) for l in lines) * size * 0.6
    h = len(lines) * size * LINE_H
    return w, h


def _text(eid, text, x, y, size=FONT_SIZE, container=None, align="center",
          valign="middle", color=STROKE, font=FONT):
    w, h = _text_size(text, size)
    return _base(eid, "text", x, y, w, h,
                 strokeColor=color, text=text, originalText=text,
                 fontSize=size, fontFamily=font, textAlign=align,
                 verticalAlign=valign, containerId=container,
                 lineHeight=LINE_H, autoResize=True, baseline=int(size * 0.9))


def _wrap(s, width=26):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Layout (camadas da esquerda p/ direita, estilo Sugiyama simplificado)
# --------------------------------------------------------------------------
def _dag_edges(ids, edges):
    """Arestas 'para frente' (sem retornos e sem back-edges de ciclos, via DFS)."""
    adj = defaultdict(list)
    for e in edges:
        if e.get("style") == "return" or e["from"] == e["to"]:
            continue  # retorno não define hierarquia
        if e["from"] in ids and e["to"] in ids:
            adj[e["from"]].append(e["to"])
    state, keep = {}, []
    sys.setrecursionlimit(10000)

    def dfs(u):
        state[u] = 1
        for v in adj[u]:
            if state.get(v) == 1:
                continue            # back-edge: ignora (quebra ciclo)
            keep.append((u, v))
            if v not in state:
                dfs(v)
        state[u] = 2
    indeg = defaultdict(int)
    for u in adj:
        for v in adj[u]:
            indeg[v] += 1
    for s in [i for i in ids if indeg[i] == 0] + list(ids):
        if s not in state:
            dfs(s)
    return keep


def compute_layers(nodes, edges):
    ids = [n["id"] for n in nodes]
    explicit = {n["id"]: n["layer"] for n in nodes if "layer" in n}
    if len(explicit) == len(ids):
        return explicit
    dag = _dag_edges(set(ids), edges)
    out, indeg = defaultdict(list), {i: 0 for i in ids}
    for u, v in dag:
        out[u].append(v)
        indeg[v] += 1
    layer = {i: explicit.get(i, 0) for i in ids}
    q = deque([i for i in ids if indeg[i] == 0])
    while q:  # longest path em ordem topológica
        u = q.popleft()
        for v in out[u]:
            if v not in explicit:
                layer[v] = max(layer[v], layer[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return layer


def _order_columns(cols, nodes, edges, layers):
    """Heurística do baricentro (2 varreduras) para reduzir cruzamentos."""
    nbrs = defaultdict(list)
    for e in edges:
        nbrs[e["from"]].append(e["to"])
        nbrs[e["to"]].append(e["from"])
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    rank = {}
    for k in sorted(cols):
        for r, n in enumerate(cols[k]):
            rank[n["id"]] = r
    for _ in range(2):
        for k in sorted(cols):
            def bary(n):
                ps = [rank[m] for m in nbrs[n["id"]] if m in rank and layers[m] != k]
                return sum(ps) / len(ps) if ps else rank[n["id"]]
            cols[k].sort(key=lambda n: (n.get("row", -1) if "row" in n else 999,
                                        bary(n), n.get("boundary") or "", idx[n["id"]]))
            for r, n in enumerate(cols[k]):
                rank[n["id"]] = r


def layout(spec):
    nodes, edges = spec["nodes"], spec.get("edges", [])
    layers = compute_layers(nodes, edges)
    cols = defaultdict(list)
    for n in nodes:
        cols[layers[n["id"]]].append(n)
    _order_columns(cols, nodes, edges, layers)
    max_rows = max(len(v) for v in cols.values())
    pos = {}
    for k, col in cols.items():
        offset = (max_rows - len(col)) * (NODE_H + GAP_Y) / 2
        for r, n in enumerate(col):
            r_eff = n.get("row", r) if "row" in n else r
            x = MARGIN_X + k * (NODE_W + GAP_X)
            y = MARGIN_Y + (0 if "row" in n else offset) + r_eff * (NODE_H + GAP_Y)
            w = n.get("width", NODE_W)
            h = n.get("height", NODE_H)
            pos[n["id"]] = (x, y, w, h)
    return pos


# --------------------------------------------------------------------------
# Architecture -> Excalidraw
# --------------------------------------------------------------------------
def node_label(n, c4=True):
    kind = n.get("kind", "service")
    parts = [n["label"]]
    tech = n.get("tech")
    tlabel = n.get("typeLabel") or KINDS.get(kind, KINDS["service"])[3]
    if c4:
        parts.append(f"[{tlabel}{': ' + tech if tech else ''}]")
    elif tech:
        parts.append(f"[{tech}]")
    if n.get("desc"):
        parts.append(_wrap(n["desc"]))
    return "\n".join(parts)


def edge_anchor(a, b):
    """Retorna ponto de saída em a e de entrada em b (bordas mais próximas)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    acx, acy = ax + aw / 2, ay + ah / 2
    bcx, bcy = bx + bw / 2, by + bh / 2
    if bx >= ax + aw:            # b à direita
        return (ax + aw, acy), (bx, bcy)
    if bx + bw <= ax:            # b à esquerda
        return (ax, acy), (bx + bw, bcy)
    if by >= ay + ah:            # b abaixo
        return (acx, ay + ah), (bcx, by)
    return (acx, ay), (bcx, by + bh)  # b acima


def _seg_hits_box(p, q, box, pad=8):
    """Segmento p->q cruza o retângulo box (x,y,w,h) inflado por pad?"""
    x, y, w, h = box
    x0, y0, x1, y1 = x - pad, y - pad, x + w + pad, y + h + pad
    n = 40
    for i in range(1, n):
        t = i / n
        px, py = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if x0 < px < x1 and y0 < py < y1:
            return True
    return False


def _detour(a, b, pos, others, k):
    """Tenta rotas em U por cima e por baixo; devolve ((sx,sy), pts) sem colisão."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    lo, hi = min(ax, bx), max(ax + aw, bx + bw)
    span = [p for p in pos.values() if p[0] + p[2] >= lo and p[0] <= hi]
    d = 10 if bx > ax else -10
    cands = []
    yd = min(p[1] for p in span) - 45 - k * 22                   # por cima
    cands.append(((ax + aw / 2 + d, ay), (bx + bw / 2 - d, by), yd))
    yd = max(p[1] + p[3] for p in span) + 45 + k * 22            # por baixo
    cands.append(((ax + aw / 2 + d, ay + ah), (bx + bw / 2 - d, by + bh), yd))
    for (sx, sy), (tx, ty), yd in cands:
        abs_pts = [(sx, sy), (sx, yd), (tx, yd), (tx, ty)]
        if not any(_seg_hits_box(abs_pts[i], abs_pts[i + 1], o)
                   for i in range(3) for o in others):
            return (sx, sy), [[px - sx, py - sy] for px, py in abs_pts]
    (sx, sy), (tx, ty), yd = cands[0]
    abs_pts = [(sx, sy), (sx, yd), (tx, yd), (tx, ty)]
    return (sx, sy), [[px - sx, py - sy] for px, py in abs_pts]


def build_architecture(spec):
    els = []
    pos = layout(spec)
    nodes = {n["id"]: n for n in spec["nodes"]}
    c4 = spec.get("c4Labels", True)
    bound_refs = defaultdict(list)

    # Título + subtítulo (C4: título deve dizer tipo e escopo)
    title = spec.get("title", "Diagrama")
    els.append(_text("title", title, MARGIN_X, 30, size=32, align="left", valign="top"))
    meta = spec.get("subtitle", "")
    if meta:
        els.append(_text("subtitle", meta, MARGIN_X, 80, size=18, align="left",
                         valign="top", color="#495057"))

    # Boundaries primeiro (ficam atrás)
    for b in spec.get("boundaries", []):
        members = [pos[i] for i, n in nodes.items() if n.get("boundary") == b["id"]]
        if not members:
            continue
        pad = 40
        x0 = min(m[0] for m in members) - pad
        y0 = min(m[1] for m in members) - pad - 30
        x1 = max(m[0] + m[2] for m in members) + pad
        y1 = max(m[1] + m[3] for m in members) + pad
        bid = f"boundary-{b['id']}"
        els.append(_base(bid, "rectangle", x0, y0, x1 - x0, y1 - y0,
                         strokeStyle="dashed", strokeColor=b.get("color", "#868e96"),
                         strokeWidth=1, roundness={"type": 3}))
        label = b["label"] + (f"\n[{b['type']}]" if b.get("type") else "")
        els.append(_text(f"{bid}-label", label, x0 + 12, y0 + 8, size=16,
                         align="left", valign="top", color=b.get("color", "#495057")))

    # Nós
    for nid, n in nodes.items():
        x, y, w, h = pos[nid]
        shape, bg, sstyle, _ = KINDS.get(n.get("kind", "service"), KINDS["service"])
        els.append(_base(nid, shape, x, y, w, h, backgroundColor=n.get("color", bg),
                         strokeStyle=sstyle,
                         roundness={"type": 3} if shape == "rectangle" else
                         ({"type": 2} if shape != "ellipse" else None)))
        label = node_label(n, c4)
        tid = f"{nid}-text"
        tw, th = _text_size(label, FONT_SIZE)
        t = _text(tid, label, x + (w - tw) / 2, y + (h - th) / 2,
                  size=n.get("fontSize", FONT_SIZE), container=nid)
        els.append(t)
        bound_refs[nid].append({"id": tid, "type": "text"})

    # Arestas
    detours = 0
    for i, e in enumerate(spec.get("edges", [])):
        if e["from"] not in pos or e["to"] not in pos:
            raise ValueError(f"Aresta {i} referencia nó inexistente: {e}")
        if e["from"] == e["to"]:
            raise ValueError(f"Aresta {i}: auto-relação não suportada em arquitetura; use uma nota")
        style = e.get("style", "sync")
        sstyle, head, _ = EDGE_STYLES.get(style, EDGE_STYLES["sync"])
        (sx, sy), (tx, ty) = edge_anchor(pos[e["from"]], pos[e["to"]])
        # ida e volta entre o mesmo par: separa as duas linhas
        if any(o["from"] == e["to"] and o["to"] == e["from"] for o in spec.get("edges", [])):
            off = 12 if e["from"] < e["to"] else -12
            if abs(tx - sx) >= abs(ty - sy):
                sy, ty = sy + off, ty + off
            else:
                sx, tx = sx + off, tx + off
        others = [p for k, p in pos.items() if k not in (e["from"], e["to"])]
        pts = [[0, 0], [tx - sx, ty - sy]]
        if any(_seg_hits_box((sx, sy), (tx, ty), b) for b in others):
            route = _detour(pos[e["from"]], pos[e["to"]], pos, others, detours)
            detours += 1
            if route:
                (sx, sy), pts = route
        xs_ = [p[0] for p in pts]
        ys_ = [p[1] for p in pts]
        aid = f"edge-{i}"
        els.append(_base(
            aid, "arrow", sx, sy, max(xs_) - min(xs_), max(ys_) - min(ys_),
            strokeStyle=sstyle, roundness=None if len(pts) > 2 else {"type": 2},
            points=pts, lastCommittedPoint=None,
            startBinding={"elementId": e["from"], "focus": 0, "gap": 6},
            endBinding={"elementId": e["to"], "focus": 0, "gap": 6},
            startArrowhead=None, endArrowhead=head, elbowed=False))
        bound_refs[e["from"]].append({"id": aid, "type": "arrow"})
        bound_refs[e["to"]].append({"id": aid, "type": "arrow"})
        label = e.get("label", "")
        if e.get("protocol"):
            label = f"{label}\n[{e['protocol']}]" if label else f"[{e['protocol']}]"
        if e.get("step") is not None:
            label = f"{e['step']}. {label}"
        if label:
            lid = f"{aid}-label"
            lw, lh = _text_size(label, 15)
            if len(pts) > 2:
                mx, my = sx + (pts[1][0] + pts[2][0]) / 2, sy + pts[1][1]
            else:
                mx, my = sx + pts[-1][0] / 2, sy + pts[-1][1] / 2
            els.append(_text(lid, label, mx - lw / 2, my - lh / 2,
                             size=15, container=aid))
            bound_refs[aid].append({"id": lid, "type": "text"})

    # boundElements bidirecional
    for el in els:
        if el["id"] in bound_refs:
            el["boundElements"] = bound_refs[el["id"]]

    # título/subtítulo acima de tudo (inclusive desvios de setas)
    def _miny(el):
        if el["type"] in ("arrow", "line"):
            return el["y"] + min(pt[1] for pt in el["points"])
        return el["y"]
    body_top = min(_miny(el) for el in els if el["id"] not in ("title", "subtitle"))
    for el in els:
        if el["id"] == "title":
            el["y"] = body_top - (120 if meta else 80)
        elif el["id"] == "subtitle":
            el["y"] = body_top - 70
    def _maxy(el):
        if el["type"] in ("arrow", "line"):
            return el["y"] + max(pt[1] for pt in el["points"])
        return el["y"] + el["height"]
    if spec.get("legend", True):
        els += build_legend(spec, pos, max(_maxy(el) for el in els))
    return els


def build_legend(spec, pos, bottom=None):
    used_kinds = []
    for n in spec["nodes"]:
        k = n.get("kind", "service")
        if k not in used_kinds:
            used_kinds.append(k)
    used_styles = []
    for e in spec.get("edges", []):
        s = e.get("style", "sync")
        if s not in used_styles:
            used_styles.append(s)
    max_y = bottom if bottom is not None else max(p[1] + p[3] for p in pos.values())
    x0, y0 = MARGIN_X, max_y + 80
    els = [_text("legend-title", "Legenda", x0, y0, size=20, align="left", valign="top")]
    y = y0 + 40
    for i, k in enumerate(used_kinds):
        shape, bg, sstyle, label = KINDS.get(k, KINDS["service"])
        col, row = i % 4, i // 4
        lx, ly = x0 + col * 230, y + row * 50
        els.append(_base(f"legend-k-{k}", shape, lx, ly, 40, 30, backgroundColor=bg,
                         strokeStyle=sstyle,
                         roundness={"type": 3} if shape == "rectangle" else None))
        els.append(_text(f"legend-k-{k}-t", label, lx + 52, ly + 4, size=16,
                         align="left", valign="top"))
    y += ((len(used_kinds) + 3) // 4) * 50 + 10
    for j, s in enumerate(used_styles):
        sstyle, head, label = EDGE_STYLES.get(s, EDGE_STYLES["sync"])
        ly = y + j * 36
        els.append(_base(f"legend-e-{s}", "arrow", x0, ly + 10, 70, 0,
                         strokeStyle=sstyle, points=[[0, 0], [70, 0]],
                         startBinding=None, endBinding=None, startArrowhead=None,
                         endArrowhead=head, roundness={"type": 2},
                         lastCommittedPoint=None, elbowed=False))
        els.append(_text(f"legend-e-{s}-t", label, x0 + 85, ly, size=16,
                         align="left", valign="top"))
    return els


# --------------------------------------------------------------------------
# Sequence -> Excalidraw
# --------------------------------------------------------------------------
def build_sequence(spec):
    els = []
    parts = spec["participants"]
    msgs = spec["messages"]
    col_w, box_w, box_h = 260, 200, 70
    top = MARGIN_Y
    step_h = 70
    els.append(_text("title", spec.get("title", "Diagrama de sequência"), MARGIN_X, 30,
                     size=32, align="left", valign="top"))
    if spec.get("subtitle"):
        els.append(_text("subtitle", spec["subtitle"], MARGIN_X, 80, size=18,
                         align="left", valign="top", color="#495057"))
    xs = {}
    life_end = top + box_h + 40 + len(msgs) * step_h + 40
    for i, p in enumerate(parts):
        cx = MARGIN_X + i * col_w + box_w / 2
        xs[p["id"]] = cx
        shape, bg, sstyle, tl = KINDS.get(p.get("kind", "service"), KINDS["service"])
        bid = f"p-{p['id']}"
        label = p["label"] + (f"\n[{p['tech']}]" if p.get("tech") else "")
        tw, th = _text_size(label, 16)
        els.append(_base(bid, shape, cx - box_w / 2, top, box_w, box_h,
                         backgroundColor=bg, strokeStyle=sstyle,
                         roundness={"type": 3} if shape == "rectangle" else None,
                         boundElements=[{"id": bid + "-t", "type": "text"}]))
        els.append(_text(bid + "-t", label, cx - tw / 2, top + (box_h - th) / 2,
                         size=16, container=bid))
        els.append(_base(f"life-{p['id']}", "line", cx, top + box_h, 0,
                         life_end - top - box_h, strokeStyle="dashed",
                         strokeColor="#868e96", strokeWidth=1,
                         points=[[0, 0], [0, life_end - top - box_h]],
                         lastCommittedPoint=None, startBinding=None, endBinding=None,
                         startArrowhead=None, endArrowhead=None))
    y = top + box_h + 50
    n = 0
    for i, m in enumerate(msgs):
        if m.get("note"):
            nx = xs[m.get("over", parts[0]["id"])]
            tw, th = _text_size(m["note"], 14)
            els.append(_base(f"note-{i}", "rectangle", nx - tw / 2 - 10, y - 10,
                             tw + 20, th + 14, backgroundColor="#fff9db",
                             strokeStyle="dotted", strokeWidth=1))
            els.append(_text(f"note-{i}-t", m["note"], nx - tw / 2, y - 3, size=14))
            y += step_h
            continue
        n += 1
        style = m.get("style", "sync")
        sstyle, head, _ = EDGE_STYLES.get(style, EDGE_STYLES["sync"])
        x1, x2 = xs[m["from"]], xs[m["to"]]
        aid = f"msg-{i}"
        label = f"{n}. {m['label']}" if spec.get("autonumber", True) else m["label"]
        if x1 == x2:  # self call
            pts = [[0, 0], [60, 0], [60, 30], [0, 30]]
            w, h = 60, 30
        else:
            pts = [[0, 0], [x2 - x1, 0]]
            w, h = abs(x2 - x1), 0
        lid = aid + "-label"
        els.append(_base(aid, "arrow", x1, y, w, h, strokeStyle=sstyle,
                         points=pts, lastCommittedPoint=None, startBinding=None,
                         endBinding=None, startArrowhead=None,
                         endArrowhead=("arrow" if style == "async" else head),
                         roundness=None, elbowed=False,
                         boundElements=[{"id": lid, "type": "text"}]))
        tw, th = _text_size(label, 15)
        mid = (x1 + x2) / 2 if x1 != x2 else x1 + 70
        els.append(_text(lid, label, mid - tw / 2, y - th - 2, size=15, container=aid))
        y += step_h
    if spec.get("legend", True):
        styles = []
        for m in msgs:
            s = m.get("style", "sync")
            if not m.get("note") and s not in styles:
                styles.append(s)
        ly = life_end + 50
        els.append(_text("legend-title", "Legenda", MARGIN_X, ly, size=20,
                         align="left", valign="top"))
        for j, s in enumerate(styles):
            sstyle, head, label = EDGE_STYLES[s]
            yy = ly + 40 + j * 36
            els.append(_base(f"legend-e-{s}", "arrow", MARGIN_X, yy + 10, 70, 0,
                             strokeStyle=sstyle, points=[[0, 0], [70, 0]],
                             startBinding=None, endBinding=None, startArrowhead=None,
                             endArrowhead=head, roundness=None,
                             lastCommittedPoint=None, elbowed=False))
            els.append(_text(f"legend-e-{s}-t", label, MARGIN_X + 85, yy, size=16,
                             align="left", valign="top"))
    return els


# --------------------------------------------------------------------------
# Mermaid
# --------------------------------------------------------------------------
def _yaml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mm_id(s):
    return "".join(c if c.isalnum() else "_" for c in s)


def _mm_txt(s):
    return s.replace('"', "'").replace("\n", "<br/>")


MM_SHAPES = {
    "person": ('(["', '"])'), "database": ('[("', '")]'), "storage": ('[("', '")]'),
    "search": ('[("', '")]'), "cache": ('[("', '")]'), "queue": ('[/"', '"/]'),
    "topic": ('[/"', '"/]'), "decision": ('{"', '"}'), "external": ('["', '"]'),
}


def to_mermaid_architecture(spec):
    direction = spec.get("direction", "LR")
    out = ["---", f"title: {_yaml_str(spec.get('title', 'Diagrama'))}", "---",
           f"flowchart {direction}"]
    nodes = spec["nodes"]

    def node_line(n, indent="    "):
        o, c = MM_SHAPES.get(n.get("kind"), ('["', '"]'))
        label = f"<b>{n['label']}</b>"
        if n.get("tech"):
            label += f"<br/>[{n['tech']}]"
        if n.get("desc"):
            label += f"<br/><i>{n['desc']}</i>"
        return f"{indent}{_mm_id(n['id'])}{o}{_mm_txt(label)}{c}"

    in_b = defaultdict(list)
    for n in nodes:
        in_b[n.get("boundary")].append(n)
    for n in in_b.get(None, []):
        out.append(node_line(n))
    for b in spec.get("boundaries", []):
        out.append(f'    subgraph {_mm_id("b_" + b["id"])}["{_mm_txt(b["label"])}"]')
        for n in in_b.get(b["id"], []):
            out.append(node_line(n, "        "))
        out.append("    end")
    for e in spec.get("edges", []):
        style = e.get("style", "sync")
        arrow = {"sync": "-->", "async": "-.->", "return": "-.->", "data": "==>"}[style]
        label = e.get("label", "")
        if e.get("protocol"):
            label += f" [{e['protocol']}]"
        if e.get("step") is not None:
            label = f"{e['step']}. {label}"
        lab = f'|"{_mm_txt(label.strip())}"|' if label.strip() else ""
        out.append(f"    {_mm_id(e['from'])} {arrow}{lab} {_mm_id(e['to'])}")
    # classDefs por papel (ignorado por alguns renderers, ex.: FigJam pode remover)
    used = sorted({n.get("kind", "service") for n in nodes})
    for k in used:
        _, bg, sstyle, _ = KINDS.get(k, KINDS["service"])
        dash = ",stroke-dasharray:5 5" if sstyle == "dashed" else ""
        out.append(f"    classDef {k} fill:{bg},stroke:{STROKE},color:#000{dash}")
    for k in used:
        ids = ",".join(_mm_id(n["id"]) for n in nodes if n.get("kind", "service") == k)
        out.append(f"    class {ids} {k}")
    return "\n".join(out) + "\n"


def to_mermaid_sequence(spec):
    out = ["sequenceDiagram"]
    if spec.get("title"):
        out.insert(0, f"---\ntitle: {_yaml_str(spec['title'])}\n---")
    if spec.get("autonumber", True):
        out.append("    autonumber")
    for p in spec["participants"]:
        kw = "actor" if p.get("kind") == "person" else "participant"
        label = p["label"] + (f" ({p['tech']})" if p.get("tech") else "")
        out.append(f"    {kw} {_mm_id(p['id'])} as {label}")
    for m in spec["messages"]:
        if m.get("note"):
            out.append(f"    Note over {_mm_id(m.get('over', spec['participants'][0]['id']))}: "
                       f"{m['note']}")
            continue
        arrow = {"sync": "->>", "async": "-)", "return": "-->>", "data": "->>"}[
            m.get("style", "sync")]
        out.append(f"    {_mm_id(m['from'])}{arrow}{_mm_id(m['to'])}: {m['label']}")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Validação
# --------------------------------------------------------------------------
def validate(doc):
    errs = []
    if doc.get("type") != "excalidraw":
        errs.append("type != excalidraw")
    els = doc.get("elements", [])
    ids = [e["id"] for e in els]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errs.append(f"ids duplicados: {sorted(dup)}")
    by_id = {e["id"]: e for e in els}
    for e in els:
        if e.get("containerId") and e["containerId"] not in by_id:
            errs.append(f"{e['id']}: containerId inexistente {e['containerId']}")
        if e.get("containerId"):
            c = by_id.get(e["containerId"], {})
            refs = [b["id"] for b in (c.get("boundElements") or [])]
            if e["id"] not in refs:
                errs.append(f"{e['id']}: container {e['containerId']} não lista o texto em boundElements")
        for k in ("startBinding", "endBinding"):
            b = e.get(k)
            if b:
                t = by_id.get(b["elementId"])
                if not t:
                    errs.append(f"{e['id']}: {k} aponta para inexistente")
                elif e["id"] not in [x["id"] for x in (t.get("boundElements") or [])]:
                    errs.append(f"{e['id']}: {b['elementId']} não lista a seta em boundElements")
        for b in e.get("boundElements") or []:
            if b["id"] not in by_id:
                errs.append(f"{e['id']}: boundElements referencia inexistente {b['id']}")
        if e["type"] in ("arrow", "line") and len(e.get("points", [])) < 2:
            errs.append(f"{e['id']}: seta/linha com menos de 2 pontos")
    return errs


def wrap_doc(elements):
    return {"type": "excalidraw", "version": 2, "source": "https://excalidraw.com",
            "elements": elements,
            "appState": {"viewBackgroundColor": "#ffffff", "gridSize": 20},
            "files": {}}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("-o", "--out", default="diagram")
    ap.add_argument("--only", choices=["excalidraw", "mermaid"])
    ap.add_argument("--validate", metavar="FILE")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    random.seed(a.seed)

    if a.validate:
        errs = validate(json.load(open(a.validate, encoding="utf-8")))
        print("OK" if not errs else "\n".join(errs))
        sys.exit(1 if errs else 0)
    if not a.spec:
        ap.error("informe a spec JSON")

    spec = json.load(open(a.spec, encoding="utf-8"))
    is_seq = spec.get("type") == "sequence"
    written = []
    if a.only in (None, "excalidraw"):
        els = build_sequence(spec) if is_seq else build_architecture(spec)
        doc = wrap_doc(els)
        errs = validate(doc)
        if errs:
            print("ERROS de validação:\n" + "\n".join(errs), file=sys.stderr)
            sys.exit(1)
        p = a.out + ".excalidraw"
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        written.append(p)
    if a.only in (None, "mermaid"):
        mm = to_mermaid_sequence(spec) if is_seq else to_mermaid_architecture(spec)
        p = a.out + ".mmd"
        open(p, "w", encoding="utf-8").write(mm)
        written.append(p)
    print("Gerado: " + ", ".join(written))


if __name__ == "__main__":
    main()
