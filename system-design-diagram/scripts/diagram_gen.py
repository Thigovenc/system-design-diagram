#!/usr/bin/env python3
"""
diagram_gen.py - Build system design diagrams from a JSON spec.

Outputs:
  - .excalidraw  (open at excalidraw.com: menu > Open, or drag the file onto the canvas)
  - .mmd         (Mermaid: README/PR/ADR, FigJam via generate_diagram, mermaid.live)

Usage:
  python3 diagram_gen.py spec.json -o out               # writes out.excalidraw and out.mmd
  python3 diagram_gen.py spec.json -o out --only excalidraw
  python3 diagram_gen.py spec.json -o out --lang pt-BR  # override the spec's language
  python3 diagram_gen.py --validate file.excalidraw     # validate an existing file
  python3 diagram_gen.py spec.json -o out --base old.excalidraw   # update, keeping the layout
  python3 diagram_gen.py --list-nodes old.excalidraw    # ids/labels to reuse in an update spec

Spec types ("type" field):
  - "architecture" (default): context, container, component, deployment, data flow...
  - "sequence": participants + messages, with alt/opt/loop/par fragments

See ../references/spec-format.md and ../assets/*.json.
"""
import argparse
import json
import re
import math
import os
import random
import sys
import time
from collections import defaultdict, deque

# --------------------------------------------------------------------------
# Visual language (keep in sync with references/notation.md)
# --------------------------------------------------------------------------
# Colors, shapes and line styles come from a palette file (assets/palette*.json), so the
# skill can be re-themed in one place. _BUILTIN mirrors assets/palette.json and is used
# when that file is missing, so the generator never fails just because a theme is absent.
PALETTE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
_BUILTIN = {
    "name": "default",
    "style": {"stroke": "#1e1e1e", "muted": "#495057", "boundary": "#868e96",
              "roughness": 1, "strokeWidth": 2, "fontFamily": 5},
    "kinds": {k: {"shape": s, "fill": f, "border": b} for k, (s, f, b) in {
        "person": ("ellipse", "#d0bfff", "solid"), "client": ("rectangle", "#a5d8ff", "solid"),
        "gateway": ("rectangle", "#99e9f2", "solid"), "lb": ("rectangle", "#99e9f2", "solid"),
        "cdn": ("rectangle", "#99e9f2", "solid"), "service": ("rectangle", "#b2f2bb", "solid"),
        "worker": ("rectangle", "#b2f2bb", "solid"), "function": ("rectangle", "#b2f2bb", "solid"),
        "component": ("rectangle", "#d3f9d8", "solid"), "database": ("cylinder", "#ffec99", "solid"),
        "storage": ("cylinder", "#ffec99", "solid"), "search": ("rectangle", "#ffec99", "solid"),
        "cache": ("rectangle", "#ffd8a8", "solid"), "queue": ("rectangle", "#ffc9c9", "solid"),
        "topic": ("rectangle", "#ffc9c9", "solid"), "external": ("rectangle", "#e9ecef", "dashed"),
        "system": ("rectangle", "#a5d8ff", "solid"), "decision": ("diamond", "#fff3bf", "solid"),
        "note": ("rectangle", "#fff9db", "dotted")}.items()},
    "edges": {"sync": {"line": "solid", "head": "arrow"}, "async": {"line": "dashed", "head": "arrow"},
              "return": {"line": "dotted", "head": "arrow"}, "data": {"line": "solid", "head": "triangle"}},
}
SHAPES_OK = {"rectangle", "ellipse", "diamond", "cylinder"}
GEN_MARK = "sdd"   # customData key on every element the generator creates
LINES_OK = {"solid", "dashed", "dotted"}
KINDS, EDGE_STYLES = {}, {}
STROKE = MUTED = BOUNDARY = None
ROUGHNESS, STROKE_W, FONT = 1, 2, 5


def available_palettes():
    names = []
    for f in sorted(os.listdir(PALETTE_DIR)) if os.path.isdir(PALETTE_DIR) else []:
        if f == "palette.json":
            names.append("default")
        elif f.startswith("palette-") and f.endswith(".json"):
            names.append(f[len("palette-"):-len(".json")])
    return sorted(names, key=lambda n: (n != "default", n))


def load_palette(ref=None, base_dir=None):
    """ref: None/"default", a palette name ("high-contrast") or a path to a JSON file
    (relative paths are resolved against base_dir, normally the spec's folder)."""
    if not ref or ref == "default":
        path = os.path.join(PALETTE_DIR, "palette.json")
        if not os.path.exists(path):
            return _BUILTIN
    elif ref.endswith(".json"):
        path = ref if os.path.isabs(ref) else os.path.join(base_dir or os.getcwd(), ref)
    else:
        path = os.path.join(PALETTE_DIR, f"palette-{ref}.json")
    if not os.path.exists(path):
        raise ValueError(f"Palette {ref!r} not found ({path}). "
                         f"Available: {', '.join(available_palettes()) or 'default'}")
    with open(path, encoding="utf-8") as f:
        pal = json.load(f)
    # fill gaps from the built-in palette so a custom theme can override only a few kinds
    merged = {"name": pal.get("name", ref), "style": dict(_BUILTIN["style"], **pal.get("style", {})),
              "kinds": dict(_BUILTIN["kinds"], **pal.get("kinds", {})),
              "edges": dict(_BUILTIN["edges"], **pal.get("edges", {}))}
    for k, v in merged["kinds"].items():
        if v.get("shape") not in SHAPES_OK or v.get("border") not in LINES_OK:
            raise ValueError(f"Palette {merged['name']!r}, kind {k!r}: shape must be one of "
                             f"{sorted(SHAPES_OK)} and border one of {sorted(LINES_OK)}")
    for k, v in merged["edges"].items():
        if v.get("line") not in LINES_OK:
            raise ValueError(f"Palette {merged['name']!r}, edge style {k!r}: line must be one of "
                             f"{sorted(LINES_OK)}")
    return merged


def apply_palette(pal):
    global STROKE, MUTED, BOUNDARY, ROUGHNESS, STROKE_W, FONT
    KINDS.clear()
    KINDS.update({k: (v["shape"], v["fill"], v["border"]) for k, v in pal["kinds"].items()})
    EDGE_STYLES.clear()
    EDGE_STYLES.update({k: (v["line"], v["head"]) for k, v in pal["edges"].items()})
    st = pal["style"]
    STROKE, MUTED, BOUNDARY = st["stroke"], st["muted"], st["boundary"]
    ROUGHNESS, STROKE_W, FONT = st["roughness"], st["strokeWidth"], st["fontFamily"]


apply_palette(load_palette())

I18N = {
    "en": {
        "kinds": {
            "person": "Person", "client": "Client", "gateway": "Gateway",
            "lb": "Load Balancer", "cdn": "CDN", "service": "Service", "worker": "Worker",
            "function": "Function", "component": "Component", "database": "Database",
            "storage": "Object Storage", "search": "Search Index", "cache": "Cache",
            "queue": "Queue", "topic": "Topic / Stream", "external": "External System",
            "system": "Software System", "decision": "Decision", "note": "Note",
        },
        "edges": {
            "sync": "Synchronous call (request/response)",
            "async": "Asynchronous (event/message)",
            "return": "Return / response",
            "data": "Data flow / replication",
        },
        "legend": "Legend", "diagram": "Diagram", "sequence": "Sequence diagram",
        "activation": "Active (processing)", "fragment": "Fragment (alt / opt / loop / par)",
    },
    "pt-BR": {
        "kinds": {
            "person": "Pessoa", "client": "Cliente", "gateway": "Gateway",
            "lb": "Load Balancer", "cdn": "CDN", "service": "Serviço", "worker": "Worker",
            "function": "Função", "component": "Componente", "database": "Banco de dados",
            "storage": "Object Storage", "search": "Índice de busca", "cache": "Cache",
            "queue": "Fila", "topic": "Tópico / Stream", "external": "Sistema externo",
            "system": "Sistema de software", "decision": "Decisão", "note": "Nota",
        },
        "edges": {
            "sync": "Chamada síncrona (request/response)",
            "async": "Assíncrono (evento/mensagem)",
            "return": "Retorno / resposta",
            "data": "Fluxo de dados / replicação",
        },
        "legend": "Legenda", "diagram": "Diagrama", "sequence": "Diagrama de sequência",
        "activation": "Ativo (processando)", "fragment": "Fragmento (alt / opt / loop / par)",
    },
}
LANG_ALIASES = {"pt": "pt-BR", "pt-br": "pt-BR", "pt_br": "pt-BR", "en-us": "en", "en-gb": "en"}

NODE_W, NODE_H = 240, 110
GAP_X, GAP_Y = 140, 70
MARGIN_X, MARGIN_Y = 80, 160
FONT_SIZE = 18
EDGE_FONT = 15
LINE_H = 1.25
BOUNDARY_PAD = 40
BOUNDARY_HEADER = 34


def tr(lang):
    lang = LANG_ALIASES.get((lang or "en").lower(), lang or "en")
    return I18N.get(lang, I18N["en"])


def _rid():
    return random.randint(1, 2**31 - 1)


def _now():
    return int(time.time() * 1000)


def _base(eid, etype, x, y, w, h, **kw):
    el = {
        "id": eid, "type": etype, "x": x, "y": y, "width": w, "height": h,
        "angle": 0, "strokeColor": STROKE, "backgroundColor": "transparent",
        "fillStyle": "solid", "strokeWidth": STROKE_W, "strokeStyle": "solid",
        "roughness": ROUGHNESS, "opacity": 100, "groupIds": [], "frameId": None,
        "roundness": None, "seed": _rid(), "version": 1, "versionNonce": _rid(),
        "isDeleted": False, "boundElements": None, "updated": _now(),
        "link": None, "locked": False,
        # marks elements this generator owns, so --base can tell them from hand-made ones
        "customData": {GEN_MARK: True},
    }
    el.update(kw)
    return el


def _text_size(text, size):
    lines = text.split("\n")
    w = max(len(l) for l in lines) * size * 0.6
    h = len(lines) * size * LINE_H
    return w, h


def _text(eid, text, x, y, size=FONT_SIZE, container=None, align="center",
          valign="middle", color=None, font=None):
    w, h = _text_size(text, size)
    return _base(eid, "text", x, y, w, h,
                 strokeColor=color or STROKE, text=text, originalText=text,
                 fontSize=size, fontFamily=font or FONT, textAlign=align,
                 verticalAlign=valign, containerId=container,
                 lineHeight=LINE_H, autoResize=True, baseline=int(size * 0.9))


def _seg_rect(p, q, box):
    """True if segment p-q passes through the inside of box (x0, y0, x1, y1): Liang-Barsky."""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    lo, hi = 0.0, 1.0
    for d, a, b in ((dx, p[0] - x0, x1 - p[0]), (dy, p[1] - y0, y1 - p[1])):
        if abs(d) < 1e-9:
            if a < 0 or b < 0:
                return False
            continue
        t1, t2 = -a / d, b / d
        if d < 0:
            t1, t2 = t2, t1
        lo, hi = max(lo, t1), min(hi, t2)
        if lo > hi:
            return False
    return True


def _label_anchor(route):
    """Where Excalidraw centers a bound label: the middle point of an odd-length route,
    else the midpoint of the middle segment."""
    n = len(route)
    if n % 2:
        return route[n // 2]
    a, b = route[n // 2 - 1], route[n // 2]
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _label_options(route, w, h):
    """Candidate (route, label center) pairs, best first. Excalidraw always centers a bound
    label on the middle of the route, so to move a label along its arrow we add collinear
    points that shift the middle; the drawn line stays the same."""
    opts = [(route, _label_anchor(route))]
    segs = sorted(range(len(route) - 1), key=lambda k: -math.dist(route[k], route[k + 1]))
    for k in segs:
        a, b = route[k], route[k + 1]
        length = math.dist(a, b)
        room = (w if abs(b[1] - a[1]) < 1 else h) / 2 + 10    # keep the label on its segment
        if length < 2 * room:
            continue
        for t in (0.5, 0.35, 0.65, 0.2, 0.8):
            d = room + (length - 2 * room) * t
            q = (a[0] + (b[0] - a[0]) * d / length, a[1] + (b[1] - a[1]) * d / length)
            # Q becomes the middle point when as many points come before it as after it:
            # pad the shorter side with collinear points between Q and its neighbour
            n_before, n_after = k + 1, len(route) - k - 1
            m = abs(n_before - n_after)
            if n_before < n_after:
                pad = [(a[0] + (q[0] - a[0]) * i / (m + 1), a[1] + (q[1] - a[1]) * i / (m + 1))
                       for i in range(1, m + 1)]
                r = route[:k + 1] + pad + [q] + route[k + 1:]
            else:
                pad = [(q[0] + (b[0] - q[0]) * i / (m + 1), q[1] + (b[1] - q[1]) * i / (m + 1))
                       for i in range(1, m + 1)]
                r = route[:k + 1] + [q] + pad + route[k + 1:]
            if math.dist(_label_anchor(r), q) < 0.5:
                opts.append((r, q))
    return opts


def place_edge_labels(els):
    """Move each arrow label off other arrows' lines, off boxes and off other labels when
    it can, by sliding it along its own arrow."""
    by = {e["id"]: e for e in els}
    arrows = [e for e in els if e["type"] == "arrow"]
    def route_of(a):
        return [(a["x"] + p[0], a["y"] + p[1]) for p in a["points"]]

    routes = {a["id"]: route_of(a) for a in arrows}
    placed = []
    for a in arrows:
        lab = next((by[b["id"]] for b in a.get("boundElements") or []
                    if by.get(b["id"], {}).get("type") == "text"), None)
        if not lab:
            continue
        w, h = lab["width"], lab["height"]

        def cost(q):
            box = (q[0] - w / 2 - 4, q[1] - h / 2 - 4, q[0] + w / 2 + 4, q[1] + h / 2 + 4)
            c = 0
            for oid, r in routes.items():
                if oid != a["id"] and any(_seg_rect(r[k], r[k + 1], box) for k in range(len(r) - 1)):
                    c += 1
            for e in els:
                if e["type"] not in ("rectangle", "ellipse", "diamond") \
                        or str(e["id"]).startswith(("legend", "boundary")) \
                        or not e.get("boundElements") or e.get("backgroundColor") == "transparent":
                    continue
                if min(box[2], e["x"] + e["width"]) + 2 > max(box[0], e["x"]) and \
                        min(box[3], e["y"] + e["height"]) + 2 > max(box[1], e["y"]):
                    c += 2                           # any box, its own two included
            for pb in placed:
                if min(box[2], pb[2]) > max(box[0], pb[0]) - 4 and min(box[3], pb[3]) > max(box[1], pb[1]) - 4:
                    c += 2
            return c

        best = None
        for route, q in _label_options(routes[a["id"]], w, h):
            c = cost(q)
            if best is None or c < best[0]:
                best = (c, route, q)
            if c == 0:
                break
        _, route, q = best
        if route is not routes[a["id"]]:
            sx, sy = route[0]
            a["points"] = [[px - sx, py - sy] for px, py in route]
            routes[a["id"]] = route
        lab["x"], lab["y"] = q[0] - w / 2, q[1] - h / 2
        placed.append((lab["x"], lab["y"], lab["x"] + w, lab["y"] + h))


def _arrow(eid, x, y, pts, **kw):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    base = dict(points=pts, lastCommittedPoint=None, startBinding=None, endBinding=None,
                startArrowhead=None, endArrowhead="arrow", elbowed=False)
    base.update(kw)
    return _base(eid, "arrow", x, y, max(xs) - min(xs), max(ys) - min(ys), **base)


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


def _edge_label(e):
    label = e.get("label", "")
    if e.get("protocol"):
        label = f"{label}\n[{e['protocol']}]" if label else f"[{e['protocol']}]"
    if e.get("step") is not None:
        label = f"{e['step']}. {label}"
    return label


# --------------------------------------------------------------------------
# Layout (left-to-right layers, simplified Sugiyama)
# --------------------------------------------------------------------------
def _dag_edges(ids, edges):
    """Forward edges only: drops return edges and DFS back-edges (breaks cycles)."""
    adj = defaultdict(list)
    for e in edges:
        if e.get("style") == "return" or e["from"] == e["to"]:
            continue
        if e["from"] in ids and e["to"] in ids:
            adj[e["from"]].append(e["to"])
    state, keep = {}, []
    sys.setrecursionlimit(10000)

    def dfs(u):
        state[u] = 1
        for v in adj[u]:
            if state.get(v) == 1:
                continue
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


def _longest_path(ids, dag, explicit, minimum):
    out, indeg = defaultdict(list), {i: 0 for i in ids}
    for u, v in dag:
        out[u].append(v)
        indeg[v] += 1
    layer = {i: explicit.get(i, minimum.get(i, 0)) for i in ids}
    q = deque([i for i in ids if indeg[i] == 0])
    while q:  # longest path in topological order
        u = q.popleft()
        for v in out[u]:
            if v not in explicit:
                layer[v] = max(layer[v], layer[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return layer, out


def _sibling_order(nodes, dag, boundaries, layer=None):
    """Pairs (A, B) of sibling boundaries with arrows from inside A to inside B. Between two
    siblings the direction most arrows take wins; on a tie, the one whose boxes start
    further left. Pairs that would close a cycle are dropped."""
    bparent = {b["id"]: b.get("parent") if b.get("parent") in {x["id"] for x in boundaries}
               else None for b in boundaries}

    def chain(nid_boundary):
        out, b, seen = [], nid_boundary, set()
        while b in bparent and b not in seen:
            out.append(b)
            seen.add(b)
            b = bparent[b]
        return out[::-1]                     # outermost first

    where = {n["id"]: chain(n.get("boundary")) for n in nodes}
    count, first = defaultdict(int), {}
    for u, v in dag:
        cu, cv = where.get(u, []), where.get(v, [])
        k = 0
        while k < len(cu) and k < len(cv) and cu[k] == cv[k]:
            k += 1
        if k < len(cu) and k < len(cv):      # first boundaries where the two chains differ
            count[(cu[k], cv[k])] += 1
    start = defaultdict(lambda: 10 ** 6)
    if layer:
        for n in nodes:
            for b in where[n["id"]]:
                start[b] = min(start[b], layer.get(n["id"], 0))
    pairs = []
    for (a, b), n in count.items():
        back = count.get((b, a), 0)
        if n > back or (n == back and (start[a], a) < (start[b], b)):
            pairs.append((n - back, a, b))
    succ, out = defaultdict(set), []

    def reaches(x, y, seen=None):
        seen = seen or set()
        if x == y:
            return True
        seen.add(x)
        return any(reaches(z, y, seen) for z in succ[x] if z not in seen)

    for _, a, b in sorted(pairs, key=lambda p: -p[0]):   # strongest first
        if not reaches(b, a):
            succ[a].add(b)
            out.append((a, b))
    return out


def compute_layers(nodes, edges, boundaries=()):
    ids = [n["id"] for n in nodes]
    explicit = {n["id"]: n["layer"] for n in nodes if "layer" in n}
    if len(explicit) == len(ids):
        return explicit
    by = {n["id"]: n for n in nodes}
    dag = _dag_edges(set(ids), edges)
    # People start the flow: everything else goes at least one column to their right
    has_person = any(n.get("kind") == "person" for n in nodes)
    minimum = {i: (0 if by[i].get("kind") == "person" or not has_person else 1) for i in ids}
    layer, out = _longest_path(ids, dag, explicit, minimum)
    # Things outside every boundary that lead into the system (people, a global CDN) stay
    # left of all boundaries, so a boundary's box never swallows them
    if any(n.get("boundary") for n in nodes):
        preds = defaultdict(list)
        for u, v in dag:
            preds[v].append(u)
        outside = {i for i in ids if not by[i].get("boundary") and not preds[i]}
        grew = True
        while grew:
            grew = False
            for u, v in dag:
                if u in outside and v not in outside and not by[v].get("boundary") \
                        and all(p in outside for p in preds[v]):
                    outside.add(v)
                    grew = True
        lead = [layer[i] for i in outside if out[i]]
        if lead:
            floor = max(lead) + 1
            for i in ids:
                if by[i].get("boundary"):
                    minimum[i] = max(minimum[i], floor)
            layer, out = _longest_path(ids, dag, explicit, minimum)
    # Sibling boundaries never share a column: a boundary that an arrow enters from a
    # sibling starts one column after that sibling ends. Otherwise their rectangles,
    # which span every column their members use, overlap.
    order = _sibling_order(nodes, dag, boundaries, layer)
    if order:
        members = defaultdict(set)
        bparent = {b["id"]: b.get("parent") for b in boundaries}
        for n in nodes:
            b = n.get("boundary")
            seen = set()
            while b and b not in seen:
                members[b].add(n["id"])
                seen.add(b)
                b = bparent.get(b)
        # Once A comes before B, an arrow from B back into A (a callback, a reply) is a
        # backward arrow: it must not push A's boxes after B's, or the two rules fight
        back = {(u, v) for a, b in order for u, v in dag if u in members[b] and v in members[a]}
        if back:
            dag = [d for d in dag if d not in back]
            layer, out = _longest_path(ids, dag, explicit, minimum)
        for _ in range(len(boundaries) + 1):
            changed = False
            for a, b in order:
                if not members[a] or not members[b]:
                    continue
                floor = max(layer[i] for i in members[a]) + 1
                for i in members[b]:
                    if minimum[i] < floor:
                        minimum[i] = floor
                        changed = True
            if not changed:
                break
            layer, out = _longest_path(ids, dag, explicit, minimum)
    # A box nothing points at (a worker, a cron job) sits right before the first thing it
    # uses, instead of being stranded in the first column
    indeg = defaultdict(int)
    for u, v in dag:
        indeg[v] += 1
    for i in ids:
        if i not in explicit and not indeg[i] and by[i].get("kind") != "person" and out[i]:
            layer[i] = max(layer[i], min(layer[v] for v in out[i]) - 1)
    return layer


def _order_columns(cols, nodes, edges, layers):
    """Barycenter heuristic (2 sweeps) to reduce crossings."""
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


def _boundary_depths(spec):
    """Nesting depth of each boundary (0 = outermost)."""
    bmap = {b["id"]: b for b in spec.get("boundaries", [])}
    depth = {}

    def d(bid, seen=()):
        if bid in depth:
            return depth[bid]
        p = bmap[bid].get("parent")
        if not p or p not in bmap or p in seen:
            depth[bid] = 0
        else:
            depth[bid] = d(p, seen + (bid,)) + 1
        return depth[bid]
    for bid in bmap:
        d(bid)
    return depth


def _node_chain(n, bmap):
    """List of boundaries enclosing a node, innermost first."""
    chain, b = [], n.get("boundary")
    while b and b in bmap and b not in chain:
        chain.append(b)
        b = bmap[b].get("parent")
    return chain


# --- Icons from an Excalidraw library (.excalidrawlib) the user downloaded -------------
ICON_SIZE = 48
ICON_PAD = 10
# Library item names that are plain words: matching them against a box's tech would put a
# random icon on it ("Service", "Task"...)
GENERIC_ITEMS = {
    "agent", "alarm", "artifact", "attachment", "automation", "backup", "batch", "canvas",
    "config", "connect", "container", "container2", "dashboard", "data center", "discovery",
    "documents", "endpoint", "event", "event bus", "forecast", "image", "instance",
    "instances", "logs", "model", "notebook", "permissions", "region", "registry", "resolver",
    "role", "rule", "scheduler", "service", "stream", "support", "task", "train", "aws cloud",
    "aws account", "cloud", "server", "database", "user", "users", "client", "mobile",
}


def load_libraries(paths):
    """[(name, elements)] from .excalidrawlib files (version 1 or 2)."""
    items = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if "libraryItems" in d:
            for it in d["libraryItems"]:
                if it.get("name") and it.get("elements"):
                    items.append((it["name"], it["elements"]))
        else:                                    # version 1: unnamed arrays of elements
            for k, els in enumerate(d.get("library", [])):
                texts = [e.get("text", "") for e in els if e.get("type") == "text"]
                if texts:
                    items.append((texts[-1].strip(), els))
    return items


def match_library_icons(spec, items):
    """Give each box the library item named in its tech ("ECS Fargate" -> ECS), if any.
    Returns (matched node ids, unmatched node ids)."""
    usable = []
    for name, els in items:
        key = " ".join(name.lower().split())
        if key in GENERIC_ITEMS or len(key) < 2:
            continue
        usable.append((re.compile(r"(?<![a-z0-9])" + re.escape(key).replace(r"\ ", r"[\s-]*")
                                  + r"(?![a-z0-9])", re.I), name, els))
    hit, miss = [], []
    for n in spec.get("nodes", []):
        if n.get("kind") == "person" or n.get("icon") is False:
            continue
        tech = n.get("tech", "")
        wanted = n.get("icon")                    # explicit item name wins
        best = None
        for rx, name, els in usable:
            if wanted:
                if name.lower() == str(wanted).lower():
                    best = (0, 0, name, els)
                    break
                continue
            m = rx.search(tech)
            if m and (best is None or (m.start(), -len(name)) < best[:2]):
                best = (m.start(), -len(name), name, els)
        if best:
            n["_icon"] = (best[2], best[3])
            hit.append(n["id"])
        else:
            miss.append(n["id"])
    return hit, miss


def icon_elements(nid, item, x, y, size, group):
    """The library item's drawing, without its caption, scaled to fit a size x size square
    with its top-left corner at (x, y). New ids; grouped with the box."""
    name, src = item
    shapes = [e for e in src if not e.get("isDeleted")]
    body = [e for e in shapes if e.get("type") != "text"]
    if not body:
        return []
    bx0 = min(e["x"] for e in body)
    by0 = min(e["y"] for e in body)
    bx1 = max(e["x"] + e["width"] for e in body)
    by1 = max(e["y"] + e["height"] for e in body)
    keep = [e for e in shapes if e.get("type") != "text" or (
        e.get("text", "").strip().lower() != name.lower() and e["y"] < by1 - 2)]
    k = size / max(bx1 - bx0, by1 - by0, 1)
    ox = x + (size - (bx1 - bx0) * k) / 2
    oy = y + (size - (by1 - by0) * k) / 2
    out = []
    for j, e in enumerate(keep):
        c = json.loads(json.dumps(e))
        c.update(id=f"{nid}-icon-{j}", x=ox + (e["x"] - bx0) * k, y=oy + (e["y"] - by0) * k,
                 width=e["width"] * k, height=e["height"] * k, groupIds=list(group),
                 boundElements=None, frameId=None, locked=False, link=None,
                 customData={GEN_MARK: True, "icon": name})
        if "points" in c:
            c["points"] = [[px * k, py * k] for px, py in e["points"]]
        for key in ("startBinding", "endBinding"):
            if key in c:
                c[key] = None
        if c.get("type") == "text":
            c["fontSize"] = max(6, e.get("fontSize", 16) * k)
            c["containerId"] = None
        c["strokeWidth"] = max(0.5, min(e.get("strokeWidth", 1), 1))
        out.append(c)
    return out


def node_size(n, t, c4=True):
    """Box grows to fit its text; ellipses need extra room for their curved sides."""
    if "width" in n and "height" in n:
        return n["width"], n["height"]
    shape = KINDS.get(n.get("kind", "service"), KINDS["service"])[0]
    tw, th = _text_size(node_label(n, t, c4), n.get("fontSize", FONT_SIZE))
    k = 1.45 if shape in ("ellipse", "diamond") else 1.0
    w = max(NODE_W, tw * k + 36)
    h = max(NODE_H, th * k + (40 if shape == "cylinder" else 28))
    if n.get("_icon"):                    # room for the icon above the text
        h += ICON_SIZE + ICON_PAD
        w = max(w, ICON_SIZE + 2 * ICON_PAD)
    return n.get("width", w), n.get("height", h)


def layout(spec, t):
    nodes, edges = spec["nodes"], spec.get("edges", [])
    c4 = spec.get("c4Labels", True)
    sizes = {n["id"]: node_size(n, t, c4) for n in nodes}
    layers = compute_layers(nodes, edges, spec.get("boundaries", []))
    cols = defaultdict(list)
    for n in nodes:
        cols[layers[n["id"]]].append(n)
    _order_columns(cols, nodes, edges, layers)
    max_rows = max(len(v) for v in cols.values())

    # column gap grows with the widest label crossing it, and with boundary nesting
    bmap = {b["id"]: b for b in spec.get("boundaries", [])}
    chains = {n["id"]: _node_chain(n, bmap) for n in nodes}
    max_layer = max(cols)
    gaps = {k: GAP_X for k in range(max_layer + 1)}
    for e in edges:
        a, b = layers.get(e["from"]), layers.get(e["to"])
        if a is None or b is None or a == b:
            continue
        lo, hi = min(a, b), max(a, b)
        lw, _ = _text_size(_edge_label(e) or " ", EDGE_FONT)
        # Excalifont runs ~15% wider than the 0.6 em estimate; 70px keeps the arrowhead
        # and a little line visible on both sides of the label
        need = (lw * 1.15 + 70) / (hi - lo) - NODE_W * (hi - lo - 1) / (hi - lo)
        for k in range(lo, hi):
            gaps[k] = max(gaps[k], need)
    for k in range(max_layer):
        left = [chains[n["id"]] for n in cols.get(k, [])]
        right = [chains[n["id"]] for n in cols.get(k + 1, [])]
        # boundaries that close between column k and k+1 need room for their padding
        closing = max([len([b for b in c if all(b not in r for r in right)]) for c in left] or [0])
        opening = max([len([b for b in c if all(b not in l for l in left)]) for c in right] or [0])
        gaps[k] = max(gaps[k], (closing + opening) * BOUNDARY_PAD + 60 if closing + opening else 0)
    col_w = {k: max([sizes[n["id"]][0] for n in cols.get(k, [])] or [NODE_W])
             for k in range(max_layer + 1)}
    col_x, x = {}, MARGIN_X
    for k in range(max_layer + 1):
        col_x[k] = x
        x += col_w[k] + gaps[k]

    max_h = max(h for _, h in sizes.values())
    row_h = max_h + GAP_Y + (BOUNDARY_HEADER if spec.get("boundaries") else 0)
    pos = {}
    for k, col in cols.items():
        offset = (max_rows - len(col)) * row_h / 2
        for r, n in enumerate(col):
            r_eff = n.get("row", r) if "row" in n else r
            y = MARGIN_Y + (0 if "row" in n else offset) + r_eff * row_h
            w, h = sizes[n["id"]]
            pos[n["id"]] = (col_x[k] + (col_w[k] - w) / 2, y + (max_h - h) / 2, w, h)
    # Second pass: a gap crossed by several bending arrows needs one lane per overlapping
    # vertical run, each as wide as its label. Widen those gaps and shift columns right.
    if spec.get("arrows", "elbow") != "straight":
        per_gap = defaultdict(list)
        for i, e in enumerate(edges):
            a, b2 = layers.get(e["from"]), layers.get(e["to"])
            if a is None or b2 is None or abs(a - b2) != 1:
                continue
            ya = pos[e["from"]][1] + pos[e["from"]][3] / 2
            yb = pos[e["to"]][1] + pos[e["to"]][3] / 2
            if abs(ya - yb) > 2:
                yl, yr = (ya, yb) if a < b2 else (yb, ya)
                per_gap[min(a, b2)].append((i, yl, yr, label_width(e)))
        shift, extra = 0, {}
        for k in range(max_layer + 1):
            extra[k] = shift
            runs = per_gap.get(k)
            if runs and len(runs) > 1:
                _, n = pack_lanes([(r[0], r[1], r[2]) for r in runs])
                need = n * (max(r[3] for r in runs) + LANE_MARGIN) + 60
                if need > gaps[k]:
                    shift += need - gaps[k]
        if shift:
            pos = {nid: (x + extra[layers[nid]], y, w, h) for nid, (x, y, w, h) in pos.items()}
    return _keep_out_of_foreign_boundaries(spec, pos, chains)


def _keep_out_of_foreign_boundaries(spec, pos, chains):
    """A boundary's rectangle spans every column its members use, so a box from elsewhere
    in one of those columns can end up drawn inside it (an external API inside the cloud
    region). Move such boxes out, up or down, whichever is the shorter trip."""
    if not spec.get("boundaries"):
        return pos
    pos = dict(pos)
    parent = {b["id"]: b.get("parent") for b in spec["boundaries"]}
    direction = {}                    # a box keeps moving the way it first moved

    def sibling_conflict(nid, bid):
        # the box lives in a sibling of bid: the column order separates those; moving
        # boxes of two siblings out of each other would only stretch both
        return any(parent.get(c) == parent.get(bid) for c in chains[nid])

    for _ in range(4 * len(pos)):
        rects, _ = _boundary_rects(spec, pos)
        hit = None
        for nid, (x, y, w, h) in pos.items():
            for bid, (rx, ry, rw, rh) in rects.items():
                if bid not in chains[nid] and not sibling_conflict(nid, bid) \
                        and x < rx + rw and rx < x + w and y < ry + rh and ry < y + h:
                    hit = (nid, ry, ry + rh)
                    break
            if hit:
                break
        if not hit:
            return pos
        nid, top, bottom = hit
        x, y, w, h = pos[nid]
        down, up = bottom + GAP_Y / 2, top - GAP_Y / 2 - h
        if nid not in direction:
            direction[nid] = 1 if down - y <= y - up else -1
        new_y = down if direction[nid] > 0 else up
        step = direction[nid]
        while any(o != nid and _overlaps((x, new_y, w, h), pos[o]) for o in pos):
            new_y += step * 20
        pos[nid] = (x, new_y, w, h)
    return pos


# --------------------------------------------------------------------------
# Architecture -> Excalidraw
# --------------------------------------------------------------------------
def node_label(n, t, c4=True):
    kind = n.get("kind", "service")
    parts = [n["label"]]
    tech = n.get("tech")
    tlabel = n.get("typeLabel") or t["kinds"].get(kind, kind.title())
    if c4:
        parts.append(f"[{tlabel}{': ' + tech if tech else ''}]")
    elif tech:
        parts.append(f"[{tech}]")
    if n.get("desc"):
        parts.append(_wrap(n["desc"]))
    return "\n".join(parts)


def edge_sides(a, b):
    """Which side of a the edge leaves from and which side of b it enters."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if bx >= ax + aw:
        return "R", "L"
    if bx + bw <= ax:
        return "L", "R"
    if by >= ay + ah:
        return "B", "T"
    return "T", "B"


def side_point(box, side, frac=0.5):
    x, y, w, h = box
    return {"R": (x + w, y + h * frac), "L": (x, y + h * frac),
            "B": (x + w * frac, y + h), "T": (x + w * frac, y)}[side]


PORT_PAD = 14   # keep ports this far from a box's corners
PORT_GAP = 16   # minimum distance between two arrows on the same side of a box


def _spread(desired, lo, hi):
    """Positions as close as possible to `desired` (sorted), at least PORT_GAP apart,
    inside [lo, hi]."""
    if not desired:
        return []
    if hi - lo < PORT_GAP * (len(desired) - 1):          # crowded side: even spacing
        step = (hi - lo) / max(1, len(desired) - 1)
        return [lo + k * step if len(desired) > 1 else (lo + hi) / 2 for k in range(len(desired))]
    p = [min(max(d, lo), hi) for d in desired]
    for k in range(1, len(p)):
        p[k] = max(p[k], p[k - 1] + PORT_GAP)
    if p[-1] > hi:
        p[-1] = hi
        for k in range(len(p) - 2, -1, -1):
            p[k] = min(p[k], p[k + 1] - PORT_GAP)
    return p


def assign_ports(edges, pos):
    """Pick where each arrow leaves and enters its boxes. Each end aims at the other end,
    so boxes in the same row get a straight arrow; ends sharing a side are kept apart.
    Returns {(edge index, "s"|"t"): ((x, y), side, fraction along the side)}."""
    ends = defaultdict(list)                     # (node, side) -> [(edge, end, other node)]
    for i, e in enumerate(edges):
        if e["from"] not in pos or e["to"] not in pos or e["from"] == e["to"]:
            continue
        s_side, t_side = edge_sides(pos[e["from"]], pos[e["to"]])
        ends[(e["from"], s_side)].append((i, "s", e["to"]))
        ends[(e["to"], t_side)].append((i, "t", e["from"]))

    def axis(side):                               # coordinate that varies along a side
        return 1 if side in "LR" else 0

    def center(nid, ax):
        x, y, w, h = pos[nid]
        return (x + w / 2, y + h / 2)[ax]

    coord = {}                                    # (edge, end) -> coordinate along its side
    for (nid, side), items in ends.items():       # pass 1: aim at the other box's center
        for i, end, other in items:
            coord[(i, end)] = center(other, axis(side))
    for _ in range(4):                            # next passes: aim at the other end's port
        new = {}
        for (nid, side), items in ends.items():
            x, y, w, h = pos[nid]
            ax = axis(side)
            lo, hi = ((y, y + h) if ax else (x, x + w))
            lo, hi = lo + PORT_PAD, hi - PORT_PAD
            raw = {(i, end): (coord.get((i, "t" if end == "s" else "s"), center(other, ax)), other)
                   for i, end, other in items}
            # arrows to the same neighbour stay together, in edge order on both boxes, so a
            # request and its response run side by side instead of crossing
            group = defaultdict(list)
            for key, (want, other) in raw.items():
                group[other].append(want)
            wants = sorted((sum(group[other]) / len(group[other]), key[0], want, key)
                           for key, (want, other) in raw.items())
            n_grp = {o: len(v) for o, v in group.items()}
            desired, k = [], 0
            while k < len(wants):                 # members of a group fan out around its mean
                g = wants[k][0]
                members = [w_ for w_ in wants[k:] if w_[0] == g]
                for j, w_ in enumerate(members):
                    desired.append(g + (j - (len(members) - 1) / 2) * PORT_GAP)
                k += len(members)
            for w_, got in zip(wants, _spread(desired, lo, hi)):
                new[w_[3]] = got
        coord = new
    ports = {}
    for (nid, side), items in ends.items():
        x, y, w, h = pos[nid]
        for i, end, _ in items:
            c = coord[(i, end)]
            frac = (c - y) / h if side in "LR" else (c - x) / w
            ports[(i, end)] = (side_point(pos[nid], side, frac), side, frac)
    return ports


ELBOW_GAP = 6
LID_H = 28      # height of a cylinder's lid ellipse; half of it rises above the box


def _is_cylinder(n):
    return KINDS.get(n.get("kind", "service"), KINDS["service"])[0] == "cylinder"   # same gap the bindings declare, so Excalidraw doesn't re-snap the endpoints


def fixed_point(side, frac):
    """Excalidraw fixedPoint: where on the box (0..1 of width, 0..1 of height) an elbow
    arrow attaches."""
    return {"R": [1, frac], "L": [0, frac], "T": [frac, 0], "B": [frac, 1]}[side]


def _push(pt, side, d=ELBOW_GAP):
    x, y = pt
    return {"R": (x + d, y), "L": (x - d, y), "T": (x, y - d), "B": (x, y + d)}[side]


CHANNEL_GAP = 18   # px between parallel vertical runs that share the space between columns


LANE_MARGIN = 16   # px between neighbouring lanes beyond the widest label they carry
LABEL_H = 2 * EDGE_FONT * LINE_H + 8   # a two-line label (verb + [protocol]) plus air


def pack_lanes(runs):
    """runs: [(key, y_left, y_right)] vertical stretches inside one gap, with the y where
    each arrow meets the gap's left and right side. Lanes go left to right in an order that
    keeps neighbours from crossing: rising runs first, then falling ones; among falling
    runs the lower one bends first, among rising runs the upper one. A run shares the
    current lane only when it doesn't overlap the runs already in it (label height
    included). Returns ({key: lane index}, number of lanes)."""
    def order(r):
        _, yl, yr = r
        return (0, yl) if yr < yl else (1, -yl)
    lanes, lane_of = [], {}
    for key, yl, yr in sorted(runs, key=order):
        lo, hi = min(yl, yr), max(yl, yr)
        if lanes and all(hi + LABEL_H / 2 <= l0 or lo >= h0 + LABEL_H / 2 for l0, h0 in lanes[-1]):
            lanes[-1].append((lo, hi))
        else:
            lanes.append([(lo, hi)])
        lane_of[key] = len(lanes) - 1
    return lane_of, len(lanes)


def label_width(e):
    # Excalifont renders ~15% wider than the 0.6 em estimate
    return _text_size(_edge_label(e) or " ", EDGE_FONT)[0] * 1.15


def assign_channels(edges, ports):
    """Give each left/right elbow route its own vertical lane inside the gap it crosses.
    Without this, every arrow crossing the same gap bends at the gap's center and the
    vertical runs pile up on one line."""
    runs = []
    for i, e in enumerate(edges):
        if (i, "s") not in ports:
            continue
        (sx, sy), s_side, _ = ports[(i, "s")]
        (tx, ty), _, _ = ports[(i, "t")]
        if s_side in "LR" and abs(ty - sy) >= 1:
            runs.append([i, (sx + tx) / 2, sy, ty, sx < tx])
    runs.sort(key=lambda r: r[1])
    clusters, cur = [], []
    for r in runs:                       # runs whose default lane is within 40px share a gap
        if cur and r[1] - cur[-1][1] > 40:
            clusters.append(cur)
            cur = []
        cur.append(r)
    if cur:
        clusters.append(cur)
    lanes = {}
    for c in clusters:
        center = sum(r[1] for r in c) / len(c)
        lane_of, n = pack_lanes([(r[0], r[2], r[3]) if r[4] else (r[0], r[3], r[2]) for r in c])
        # lanes are spaced by the widest label in the gap so labels never overlap; packing
        # keeps the number of lanes (and the gap's width) as small as the overlaps allow
        step = max(CHANNEL_GAP, max(label_width(edges[r[0]]) for r in c) + LANE_MARGIN) if n > 1 else 0
        for r in c:
            lanes[r[0]] = center + (lane_of[r[0]] - (n - 1) / 2) * step
    return lanes


def orthogonal_route(s, s_side, t, t_side, lane=None):
    """Absolute points of a right-angled path from s to t; lane = x of the vertical run."""
    (sx, sy), (tx, ty) = s, t
    if s_side in "LR":
        if abs(ty - sy) < 1:
            return [(sx, sy), (tx, sy)]
        mx = lane if lane is not None else (sx + tx) / 2
        return [(sx, sy), (mx, sy), (mx, ty), (tx, ty)]
    if abs(tx - sx) < 1:
        return [(sx, sy), (sx, ty)]
    my = (sy + ty) / 2
    return [(sx, sy), (sx, my), (tx, my), (tx, ty)]


def _side_of(pt, box):
    x, y, w, h = box
    return "T" if abs(pt[1] - y) < 1 else "B" if abs(pt[1] - (y + h)) < 1 else \
        "L" if abs(pt[0] - x) < 1 else "R"


def _seg_hits_box(p, q, box, pad=8):
    """Does segment p->q cross rectangle box (x, y, w, h) inflated by pad?"""
    x, y, w, h = box
    x0, y0, x1, y1 = x - pad, y - pad, x + w + pad, y + h + pad
    n = 40
    for i in range(1, n):
        t = i / n
        px, py = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if x0 < px < x1 and y0 < py < y1:
            return True
    return False


# --- Repair pass: rip up and reroute -----------------------------------------------------
# Arrows are routed one at a time, each seeing only the ones before it. Afterwards, every
# arrow that crosses a box or runs on top of another one is drawn again: candidate routes
# with the same two ends are scored against all the other arrows, and the best one stays.
REPAIR_BOX = 100000     # a route through a box
REPAIR_STACK = 20000    # running on top of another arrow (closer than 8px for > 30px)
REPAIR_HUG = 400        # running alongside one (closer than 16px)
REPAIR_CROSS = 120      # crossing one
REPAIR_BEND = 40
LANE_STEP = 18
_DIR = {"R": (1, 0), "L": (-1, 0), "B": (0, 1), "T": (0, -1)}


def _clean(route):
    """Drop repeated points and middle points of straight runs."""
    out = []
    for p in route:
        if out and abs(p[0] - out[-1][0]) < 0.5 and abs(p[1] - out[-1][1]) < 0.5:
            continue
        out.append(p)
    k = 1
    while k < len(out) - 1:
        a, b, c = out[k - 1], out[k], out[k + 1]
        if (abs(a[0] - b[0]) < 0.5 and abs(b[0] - c[0]) < 0.5) or \
                (abs(a[1] - b[1]) < 0.5 and abs(b[1] - c[1]) < 0.5):
            out.pop(k)
        else:
            k += 1
    return out


def _leaves_right(route, s_side, t_side):
    """First segment heads out of the start side; last one heads into the end side."""
    if len(route) < 2:
        return False
    (ax, ay), (bx, by) = route[0], route[1]
    dx, dy = _DIR[s_side]
    if (bx - ax) * dx + (by - ay) * dy <= 0 or (dx and abs(by - ay) > 0.5) or (dy and abs(bx - ax) > 0.5):
        return False
    (ax, ay), (bx, by) = route[-2], route[-1]
    dx, dy = _DIR[t_side]                         # arriving means moving against the side
    if (bx - ax) * -dx + (by - ay) * -dy <= 0 or (dx and abs(by - ay) > 0.5) or (dy and abs(bx - ax) > 0.5):
        return False
    return all(abs(route[k][0] - route[k + 1][0]) < 0.5 or abs(route[k][1] - route[k + 1][1]) < 0.5
               for k in range(len(route) - 1))


def _segments_cost(route, others, boxes, own):
    """Score a route against the other arrows' segments and the boxes."""
    cost = sum(math.dist(route[k], route[k + 1]) for k in range(len(route) - 1))
    cost += REPAIR_BEND * (len(route) - 2)
    for k in range(len(route) - 1):
        p1, p2 = route[k], route[k + 1]
        for bid, (x, y, w, h) in boxes.items():
            if bid in own:
                hit = _seg_rect(p1, p2, (x + 1, y + 1, x + w - 1, y + h - 1))
            else:
                hit = _seg_rect(p1, p2, (x - 8, y - 8, x + w + 8, y + h + 8))
            if hit:
                cost += REPAIR_BOX
        horiz = abs(p1[1] - p2[1]) < 0.5
        for r in others:
            for j in range(len(r) - 1):
                q1, q2 = r[j], r[j + 1]
                q_h = abs(q1[1] - q2[1]) < 0.5
                if horiz == q_h:
                    ax_ = 1 if horiz else 0          # the coordinate that stays fixed
                    d = abs(p1[ax_] - q1[ax_])
                    if d < 16:
                        o = 1 - ax_
                        lo = max(min(p1[o], p2[o]), min(q1[o], q2[o]))
                        hi = min(max(p1[o], p2[o]), max(q1[o], q2[o]))
                        if hi - lo > 30:
                            cost += REPAIR_STACK if d < 8 else REPAIR_HUG
                else:
                    h1, h2, v1, v2 = (p1, p2, q1, q2) if horiz else (q1, q2, p1, p2)
                    if min(h1[0], h2[0]) < v1[0] < max(h1[0], h2[0]) and \
                            min(v1[1], v2[1]) < h1[1] < max(v1[1], v2[1]):
                        cost += REPAIR_CROSS
    return cost


def _candidate_routes(s, s_side, t, t_side, boxes, lanes_hint):
    """Orthogonal routes from s to t that leave and arrive on the right sides."""
    xs = [b[0] for b in boxes.values()] + [b[0] + b[2] for b in boxes.values()]
    ys = [b[1] for b in boxes.values()] + [b[1] + b[3] for b in boxes.values()]
    top, bottom, left, right = min(ys), max(ys), min(xs), max(xs)

    def free_lines(axis):
        """Coordinates between boxes along an axis (gap centres) plus outside lines."""
        spans = sorted((b[axis] - 10, b[axis] + b[axis + 2] + 10) for b in boxes.values())
        out, cur = [], None
        for a, b in spans:
            if cur is not None and a > cur + 20:
                mid = (cur + a) / 2
                out += [mid, mid - LANE_STEP, mid + LANE_STEP]
            cur = b if cur is None else max(cur, b)
        lo, hi = (top, bottom) if axis == 1 else (left, right)
        out += [lo - 40 - k * LANE_STEP for k in range(3)] + [hi + 40 + k * LANE_STEP for k in range(3)]
        return out

    gy, gx = free_lines(1), free_lines(0)
    near_s = [s[0] + _DIR[s_side][0] * d for d in (20, 38, 56, 74)] if s_side in "LR" else \
             [s[1] + _DIR[s_side][1] * d for d in (20, 38, 56, 74)]
    near_t = [t[0] + _DIR[t_side][0] * d for d in (20, 38, 56, 74)] if t_side in "LR" else \
             [t[1] + _DIR[t_side][1] * d for d in (20, 38, 56, 74)]
    def nearest(lines, v, k=3):
        return sorted(set(lines), key=lambda c: abs(c - v))[:k]

    cands = []
    # Two-lane routes for any pair of sides: out of the box, into the nearest column gap
    # (or row gap), along a free line or around the whole diagram, back through the gap
    # next to the other end, and in.
    s_out = near_s[:2]
    t_in = near_t[:2]
    if s_side in "TB":
        gaps_s, gaps_t = nearest(gx, s[0]), nearest(gx, t[0])
        for y1 in s_out:
            for x1 in gaps_s:
                for y in gy:
                    for x2 in gaps_t:
                        if t_side in "TB":
                            for y2 in t_in:
                                cands.append([s, (s[0], y1), (x1, y1), (x1, y), (x2, y), (x2, y2), (t[0], y2), t])
                        else:
                            cands.append([s, (s[0], y1), (x1, y1), (x1, y), (x2, y), (x2, t[1]), t])
    else:
        gaps_s, gaps_t = nearest(gy, s[1]), nearest(gy, t[1])
        for x1 in s_out:
            for y1 in gaps_s:
                for x in gx:
                    for y2 in gaps_t:
                        if t_side in "LR":
                            for x2 in t_in:
                                cands.append([s, (x1, s[1]), (x1, y1), (x, y1), (x, y2), (x2, y2), (x2, t[1]), t])
                        else:
                            cands.append([s, (x1, s[1]), (x1, y1), (x, y1), (x, y2), (t[0], y2), t])
    if s_side in "LR" and t_side in "LR":
        for x in set(gx + near_s + near_t + lanes_hint):
            cands.append([s, (x, s[1]), (x, t[1]), t])
        for x1 in near_s:
            for x2 in near_t:
                for y in gy:
                    cands.append([s, (x1, s[1]), (x1, y), (x2, y), (x2, t[1]), t])
    elif s_side in "TB" and t_side in "TB":
        for y in set(gy + near_s + near_t):
            cands.append([s, (s[0], y), (t[0], y), t])
        for y1 in near_s:
            for y2 in near_t:
                for x in gx:
                    cands.append([s, (s[0], y1), (x, y1), (x, y2), (t[0], y2), t])
    elif s_side in "LR":                                  # horizontal out, vertical in
        cands.append([s, (t[0], s[1]), t])
        for x1 in near_s:
            for y in near_t + gy:
                cands.append([s, (x1, s[1]), (x1, y), (t[0], y), t])
    else:                                                 # vertical out, horizontal in
        cands.append([s, (s[0], t[1]), t])
        for y1 in near_s:
            for x in near_t + gx:
                cands.append([s, (s[0], y1), (x, y1), (x, t[1]), t])
    return [r for r in (_clean(c) for c in cands) if _leaves_right(r, s_side, t_side)]


def repair_routes(els, pos, nodes):
    """Reroute arrows that cross boxes or sit on other arrows (see the notes above)."""
    boxes = {}
    for nid, (x, y, w, h) in pos.items():
        lid = LID_H / 2 if _is_cylinder(nodes[nid]) else 0
        boxes[nid] = (x, y - lid, w, h + lid)
    arrows = [e for e in els if e["type"] == "arrow" and e.get("elbowed")]
    if not arrows:
        return
    route = {a["id"]: [(a["x"] + p[0], a["y"] + p[1]) for p in a["points"]] for a in arrows}
    owner = lambda b: b["elementId"].removesuffix("-lid")          # noqa: E731

    def side_of(fp):
        fx, fy = fp
        return "L" if fx <= 0.01 else "R" if fx >= 0.99 else "T" if fy <= 0.01 else "B"

    def cost_of(aid, r):
        a = by[aid]
        own = {owner(a["startBinding"]), owner(a["endBinding"])}
        return _segments_cost(r, [route[o] for o in route if o != aid], boxes, own)

    by = {a["id"]: a for a in arrows}
    for _ in range(3):
        improved = False
        for a in sorted(arrows, key=lambda a: -cost_of(a["id"], route[a["id"]])):
            aid = a["id"]
            current = cost_of(aid, route[aid])
            length = sum(math.dist(route[aid][k], route[aid][k + 1]) for k in range(len(route[aid]) - 1))
            if current - length - REPAIR_BEND * (len(route[aid]) - 2) < REPAIR_HUG:
                continue                                  # nothing serious to fix
            s_side = side_of(a["startBinding"]["fixedPoint"])
            t_side = side_of(a["endBinding"]["fixedPoint"])
            r0 = route[aid]
            hint = [p[0] for p in r0[1:-1]]
            best, best_cost = None, current
            for cand in _candidate_routes(r0[0], s_side, r0[-1], t_side, boxes, hint):
                c = cost_of(aid, cand)
                if c < best_cost - 1:
                    best, best_cost = cand, c
            if best:
                route[aid] = best
                improved = True
        if not improved:
            break
    # Label pass: an arrow whose label has no clear spot anywhere along it (every position
    # sits on another line or on a box) tries the other routes, accepting a somewhat longer
    # one if its label then fits
    els_by = {e["id"]: e for e in els}
    label_of = {}
    for a in arrows:
        lab = next((els_by[b["id"]] for b in a.get("boundElements") or []
                    if els_by.get(b["id"], {}).get("type") == "text"), None)
        if lab:
            label_of[a["id"]] = (lab["width"], lab["height"])

    def label_trouble(aid, r):
        if aid not in label_of:
            return 0
        w, h = label_of[aid]
        others = [route[o] for o in route if o != aid]
        best = None
        for _, q in _label_options(r, w, h):
            box = (q[0] - w / 2 - 2, q[1] - h / 2 - 2, q[0] + w / 2 + 2, q[1] + h / 2 + 2)
            c = sum(1 for o in others for k in range(len(o) - 1) if _seg_rect(o[k], o[k + 1], box))
            c += sum(2 for (x, y, bw, bh) in boxes.values()
                     if min(box[2], x + bw) + 6 > max(box[0], x) and min(box[3], y + bh) + 6 > max(box[1], y))
            if best is None or c < best:
                best = c
            if c == 0:
                return 0
        return best or 0

    for a in arrows:
        aid = a["id"]
        trouble = label_trouble(aid, route[aid])
        if not trouble:
            continue
        base_cost = cost_of(aid, route[aid])
        s_side = side_of(a["startBinding"]["fixedPoint"])
        t_side = side_of(a["endBinding"]["fixedPoint"])
        r0 = route[aid]
        scored = []
        for cand in _candidate_routes(r0[0], s_side, r0[-1], t_side, boxes, [p[0] for p in r0[1:-1]]):
            c = cost_of(aid, cand)
            if c <= base_cost + 800:                  # no new box hits or stacking
                scored.append((c, cand))
        best = None
        for c, cand in sorted(scored, key=lambda x: x[0])[:150]:
            lt = label_trouble(aid, cand)
            if lt < trouble and (best is None or (lt, c) < best[:2]):
                best = (lt, c, cand)
                if lt == 0:
                    break
        if best:
            route[aid] = best[2]

    for a in arrows:
        r = route[a["id"]]
        sx, sy = r[0]
        a["x"], a["y"] = sx, sy
        a["points"] = [[px - sx, py - sy] for px, py in r]
        a["width"] = max(p[0] for p in a["points"]) - min(p[0] for p in a["points"])
        a["height"] = max(p[1] for p in a["points"]) - min(p[1] for p in a["points"])


def _route_cost(route, drawn):
    """Lower is better: length, bends, and heavy penalties for crossing or running right
    alongside arrows already drawn."""
    def cross(p1, p2, q1, q2):
        def side(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return side(q1, q2, p1) * side(q1, q2, p2) < 0 and side(p1, p2, q1) * side(p1, p2, q2) < 0
    cost = sum(math.dist(route[k], route[k + 1]) for k in range(len(route) - 1))
    cost += 60 * (len(route) - 2)
    for r in drawn:
        for k in range(len(route) - 1):
            p1, p2 = route[k], route[k + 1]
            for j in range(len(r) - 1):
                q1, q2 = r[j], r[j + 1]
                if cross(p1, p2, q1, q2):
                    cost += 400
                for ax in (0, 1):                 # parallel and closer than 14px
                    o = 1 - ax
                    if abs(p1[ax] - p2[ax]) < 1 and abs(q1[ax] - q2[ax]) < 1 and abs(p1[ax] - q1[ax]) < 14:
                        lo = max(min(p1[o], p2[o]), min(q1[o], q2[o]))
                        hi = min(max(p1[o], p2[o]), max(q1[o], q2[o]))
                        if hi - lo > 20:
                            cost += 600
                        elif hi - lo > -30:       # touching end to end on the same line
                            cost += 300
    return cost


def _corridor(s, s_side, t, t_side, a, b, others, used, drawn=()):
    """Route an arrow that skips columns through the free horizontal gap between rows of
    the columns in between, nearest to its two ends. None if there is no such gap."""
    if {s_side, t_side} != {"L", "R"}:
        return None
    (sx, sy), (tx, ty) = s, t
    if (s_side == "R") != (tx > sx):
        return None
    x_lo, x_hi = min(sx, tx), max(sx, tx)
    pad = 14
    mids = [o for o in others if o[0] < x_hi and o[0] + o[2] > x_lo]
    if not mids:
        return None
    # free y-intervals across the boxes in between
    spans = sorted((o[1] - pad, o[1] + o[3] + pad) for o in mids)
    free, cur = [], -1e9
    for y0, y1 in spans:
        if y0 > cur:
            free.append((cur, y0))
        cur = max(cur, y1)
    free.append((cur, 1e9))
    best = None
    for g0, g1 in free:
        if g1 - g0 < 24:
            continue
        for want in (sy, ty, (sy + ty) / 2):
            yc = min(max(want, g0 + 12), g1 - 12)
            for _ in range(6):                    # step past corridors already taken
                if not any(abs(yc - uy) < 14 and ux0 < x_hi and ux1 > x_lo for uy, ux0, ux1 in used):
                    break
                yc += 16
            if not (g0 + 4 < yc < g1 - 4):
                continue
            cost = abs(yc - sy) + abs(yc - ty)
            if best is None or cost < best[0]:
                best = (cost, yc)
    if best is None:
        return None
    yc = best[1]

    def lane(x_from, toward):                  # vertical run in the gap next to an end box
        near = [o for o in others if min(sy, ty, yc) - pad < o[1] + o[3] and o[1] < max(sy, ty, yc) + pad]
        if toward > 0:
            edge = min([o[0] for o in near if o[0] > x_from] or [x_from + 120])
        else:
            edge = max([o[0] + o[2] for o in near if o[0] + o[2] < x_from] or [x_from - 120])
        x = x_from + (edge - x_from) / 2
        taken = list(used_lanes) + [(r[k][0], r[k][1], r[k + 1][1]) for r in drawn
                                    for k in range(len(r) - 1) if abs(r[k][0] - r[k + 1][0]) < 1]
        y_lo, y_hi = min(sy, ty, yc) - 30, max(sy, ty, yc) + 30
        for _ in range(8):
            if not any(abs(x - ux) < 12 and min(uy0, uy1) < y_hi and max(uy0, uy1) > y_lo
                       for ux, uy0, uy1 in taken):
                break
            x -= 18 * toward                        # step back toward the end box
        return x
    d = 1 if tx > sx else -1
    l1, l2 = lane(sx, d), lane(tx, -d)
    route = [(sx, sy)]
    if abs(yc - sy) >= 1:
        route += [(l1, sy), (l1, yc)]
    if abs(yc - ty) >= 1:
        route += [(l2, yc), (l2, ty)]
    else:
        route += [(tx, yc)] if route[-1][1] == yc else []
    route.append((tx, ty))
    if any(_seg_hits_box(route[k], route[k + 1], o) for k in range(len(route) - 1) for o in others):
        return None
    used.append((yc, x_lo, x_hi))
    used_lanes.extend([(l1, sy, yc), (l2, yc, ty)])
    return route


used_lanes = []


def _detour(a, b, pos, others, k, prefer_below=False):
    """Try U-shaped routes above and below; return ((sx, sy), pts) avoiding boxes."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    lo, hi = min(ax, bx), max(ax + aw, bx + bw)
    span = [p for p in pos.values() if p[0] + p[2] >= lo and p[0] <= hi]
    d = 10 if bx > ax else -10
    cands = []
    yd = min(p[1] for p in span) - 45 - k * 22
    cands.append(((ax + aw / 2 + d, ay), (bx + bw / 2 - d, by), yd))
    yd = max(p[1] + p[3] for p in span) + 45 + k * 22
    cands.append(((ax + aw / 2 + d, ay + ah), (bx + bw / 2 - d, by + bh), yd))
    if prefer_below:
        cands.reverse()
    for (sx, sy), (tx, ty), yd in cands:
        abs_pts = [(sx, sy), (sx, yd), (tx, yd), (tx, ty)]
        if not any(_seg_hits_box(abs_pts[i], abs_pts[i + 1], o)
                   for i in range(3) for o in others):
            return (sx, sy), [[px - sx, py - sy] for px, py in abs_pts]
    (sx, sy), (tx, ty), yd = cands[0]
    abs_pts = [(sx, sy), (sx, yd), (tx, yd), (tx, ty)]
    return (sx, sy), [[px - sx, py - sy] for px, py in abs_pts]


def _boundary_rects(spec, pos):
    """Rectangles for (possibly nested) boundaries, inner ones computed first."""
    bmap = {b["id"]: b for b in spec.get("boundaries", [])}
    depth = _boundary_depths(spec)
    rects = {}
    for bid in sorted(bmap, key=lambda b: -depth[b]):      # innermost first
        boxes = [pos[n["id"]] for n in spec["nodes"] if n.get("boundary") == bid]
        boxes += [rects[c] for c, b in bmap.items() if b.get("parent") == bid and c in rects]
        if not boxes:
            continue
        x0 = min(b[0] for b in boxes) - BOUNDARY_PAD
        y0 = min(b[1] for b in boxes) - BOUNDARY_PAD - BOUNDARY_HEADER
        x1 = max(b[0] + b[2] for b in boxes) + BOUNDARY_PAD
        y1 = max(b[1] + b[3] for b in boxes) + BOUNDARY_PAD
        rects[bid] = (x0, y0, x1 - x0, y1 - y0)
    return rects, depth


def _overlaps(a, b, gap=20):
    return not (a[0] + a[2] + gap <= b[0] or b[0] + b[2] + gap <= a[0]
                or a[1] + a[3] + gap <= b[1] or b[1] + b[3] + gap <= a[1])


def apply_base_positions(pos, base):
    """Keep where the user put existing nodes; slide new nodes down until they're clear."""
    if not base:
        return pos, set()
    old = {e["id"]: e for e in base.get("elements", [])
           if not e.get("isDeleted") and e.get("type") in ("rectangle", "ellipse", "diamond")}
    kept = {}
    for nid, (x, y, w, h) in pos.items():
        if nid in old:
            o = old[nid]
            # keep a size the user enlarged, never shrink below what the text needs
            kept[nid] = (o["x"], o["y"], max(w, o["width"]), max(h, o["height"]))
    out = dict(kept)
    for nid, box in pos.items():
        if nid in kept:
            continue
        x, y, w, h = box
        while any(_overlaps((x, y, w, h), b) for b in out.values()):
            y += 40
        out[nid] = (x, y, w, h)
    return out, set(kept)


def merge_user_elements(els, base):
    """Append hand-made elements from the base file (those without the generator's mark),
    dropping references to elements that no longer exist."""
    if not base:
        return els, 0
    user = [dict(e) for e in base.get("elements", []) if not e.get("isDeleted")
            and not (e.get("customData") or {}).get(GEN_MARK)]
    if not user:
        return els, 0
    ids = {e["id"] for e in els} | {e["id"] for e in user}
    by = {e["id"]: e for e in els}
    kept = []
    for e in user:
        if e.get("containerId") and e["containerId"] not in ids:
            continue                      # its container was removed with a node
        for k in ("startBinding", "endBinding"):
            if e.get(k) and e[k].get("elementId") not in ids:
                e[k] = None
        if e.get("boundElements"):
            e["boundElements"] = [b for b in e["boundElements"] if b["id"] in ids]
        for k in ("startBinding", "endBinding"):   # a user arrow bound to a generated node
            tgt = by.get((e.get(k) or {}).get("elementId"))
            if tgt is not None:
                refs = tgt.get("boundElements") or []
                if e["id"] not in [r["id"] for r in refs]:
                    tgt["boundElements"] = refs + [{"id": e["id"], "type": e["type"]}]
        c = by.get(e.get("containerId"))           # user text placed inside a generated shape
        if c is not None:
            refs = c.get("boundElements") or []
            if e["id"] not in [r["id"] for r in refs]:
                c["boundElements"] = refs + [{"id": e["id"], "type": "text"}]
        kept.append(e)
    return els + kept, len(kept)


def build_architecture(spec, t, base=None):
    els = []
    pos, kept_ids = apply_base_positions(layout(spec, t), base)
    nodes = {n["id"]: n for n in spec["nodes"]}
    c4 = spec.get("c4Labels", True)
    bound_refs = defaultdict(list)

    title = spec.get("title", t["diagram"])
    els.append(_text("title", title, MARGIN_X, 30, size=32, align="left", valign="top"))
    meta = spec.get("subtitle", "")
    if meta:
        els.append(_text("subtitle", meta, MARGIN_X, 80, size=18, align="left",
                         valign="top", color=MUTED))

    # Boundaries go first so they are painted behind; outer before inner
    rects, depth = _boundary_rects(spec, pos)
    for b in sorted(spec.get("boundaries", []), key=lambda b: depth.get(b["id"], 0)):
        if b["id"] not in rects:
            continue
        x0, y0, w, h = rects[b["id"]]
        bid = f"boundary-{b['id']}"
        color = b.get("color", BOUNDARY)
        els.append(_base(bid, "rectangle", x0, y0, w, h, strokeStyle="dashed",
                         strokeColor=color, strokeWidth=1, roundness={"type": 3}))
        label = b["label"] + (f" [{b['type']}]" if b.get("type") else "")
        els.append(_text(f"{bid}-label", label, x0 + 12, y0 + 8, size=16,
                         align="left", valign="top", color=MUTED))

    # Nodes
    for nid, n in nodes.items():
        x, y, w, h = pos[nid]
        shape, bg, sstyle = KINDS.get(n.get("kind", "service"), KINDS["service"])
        bg = n.get("color", bg)
        group = []
        if shape == "cylinder" or n.get("_icon"):
            group = [f"g-{nid}"]
            els.append(_base(nid, "rectangle", x, y, w, h, backgroundColor=bg,
                             strokeStyle=sstyle, groupIds=group))
        else:
            els.append(_base(nid, shape, x, y, w, h, backgroundColor=bg, strokeStyle=sstyle,
                             roundness={"type": 3} if shape == "rectangle" else
                             ({"type": 2} if shape == "diamond" else None)))
        label = node_label(n, t, c4)
        tid = f"{nid}-text"
        size = n.get("fontSize", FONT_SIZE)
        tw, th = _text_size(label, size)
        dy = 8 if shape == "cylinder" else 0
        if n.get("_icon"):        # icon on top, text at the bottom of the box
            text_el = _text(tid, label, x + (w - tw) / 2, y + h - th - 5, size=size,
                            container=nid, valign="bottom")
        else:
            text_el = _text(tid, label, x + (w - tw) / 2, y + (h - th) / 2 + dy, size=size,
                            container=nid)
        text_el["groupIds"] = group
        els.append(text_el)
        bound_refs[nid].append({"id": tid, "type": "text"})
        if shape == "cylinder":   # lid drawn over the top edge -> reads as a cylinder
            els.append(_base(f"{nid}-lid", "ellipse", x, y - LID_H / 2, w, LID_H, backgroundColor=bg,
                             strokeStyle=sstyle, groupIds=group))
        if n.get("_icon"):
            top = y + ICON_PAD + (LID_H / 2 if shape == "cylinder" else 0)
            els.extend(icon_elements(nid, n["_icon"], x + (w - ICON_SIZE) / 2, top, ICON_SIZE, group))

    # Edges
    detours = 0
    elbow = spec.get("arrows", "elbow") != "straight"
    if spec.get("arrows", "elbow") not in ("elbow", "straight"):
        raise ValueError(f'"arrows" must be "elbow" or "straight", got {spec["arrows"]!r}')
    all_edges = spec.get("edges", [])
    ports = assign_ports(all_edges, pos)
    channels = assign_channels(all_edges, ports) if elbow else {}
    corridors, drawn = [], []
    used_lanes.clear()
    for i, e in enumerate(all_edges):
        if e["from"] not in pos or e["to"] not in pos:
            raise ValueError(f"Edge {i} references an unknown node: {e}")
        if e["from"] == e["to"]:
            raise ValueError(f"Edge {i}: self-relations are not supported in architecture "
                             f"diagrams; use a note")
        style = e.get("style", "sync")
        sstyle, head = EDGE_STYLES.get(style, EDGE_STYLES["sync"])
        (s_pt, s_side, s_frac), (t_pt, t_side, t_frac) = ports[(i, "s")], ports[(i, "t")]
        others = [p for k, p in pos.items() if k not in (e["from"], e["to"])]
        a_box, b_box = pos[e["from"]], pos[e["to"]]
        if elbow:
            route = orthogonal_route(s_pt, s_side, t_pt, t_side, channels.get(i))
        else:
            route = [s_pt, t_pt]
        blocked = any(_seg_hits_box(route[k], route[k + 1], b)
                      for k in range(len(route) - 1) for b in others)
        if blocked:
            # two ways around the boxes in between: a corridor between their rows, or a
            # U-turn above/below everything; keep the one that tangles least with the
            # arrows already drawn
            snap_c, snap_l = list(corridors), list(used_lanes)
            via = _corridor(s_pt, s_side, t_pt, t_side, a_box, b_box, others, corridors, drawn) \
                if elbow else None
            cyl = any(_is_cylinder(nodes[n]) for n in (e["from"], e["to"]))
            (dx, dy), rel = _detour(a_box, b_box, pos, others, detours, prefer_below=cyl)
            around = [(dx + p[0], dy + p[1]) for p in rel]
            if via and _route_cost(via, drawn) <= _route_cost(around, drawn):
                route, blocked = via, False
            else:
                corridors[:], used_lanes[:] = snap_c, snap_l
        if blocked:
            detours += 1
            route = around
            s_side, t_side = _side_of(route[0], a_box), _side_of(route[-1], b_box)
            s_frac = (route[0][0] - a_box[0]) / a_box[2]
            t_frac = (route[-1][0] - b_box[0]) / b_box[2]
        aid = f"edge-{i}"
        s_el, t_el = e["from"], e["to"]
        # A cylinder's lid sits over its top edge: arrows arriving from above bind to the
        # lid so the arrowhead stops on the lid instead of inside it
        if s_side == "T" and _is_cylinder(nodes[e["from"]]):
            s_el = f"{e['from']}-lid"
            route[0] = (route[0][0], route[0][1] - LID_H / 2)
        if t_side == "T" and _is_cylinder(nodes[e["to"]]):
            t_el = f"{e['to']}-lid"
            route[-1] = (route[-1][0], route[-1][1] - LID_H / 2)
        s_bind = {"elementId": s_el, "focus": 0, "gap": ELBOW_GAP}
        t_bind = {"elementId": t_el, "focus": 0, "gap": ELBOW_GAP}
        extra = {}
        if elbow:
            route[0], route[-1] = _push(route[0], s_side), _push(route[-1], t_side)
            if len(route) == 2:      # keep a straight elbow arrow axis-aligned after the push
                route[1] = (route[1][0], route[0][1]) if s_side in "LR" else (route[0][0], route[1][1])
            s_bind["fixedPoint"] = fixed_point(s_side, s_frac)
            t_bind["fixedPoint"] = fixed_point(t_side, t_frac)
            extra = {"elbowed": True, "fixedSegments": None, "startIsSpecial": None,
                     "endIsSpecial": None}
        drawn.append(list(route))
        sx, sy = route[0]
        pts = [[px - sx, py - sy] for px, py in route]
        els.append(_arrow(
            aid, sx, sy, pts, strokeStyle=sstyle,
            roundness=None if (elbow or len(pts) > 2) else {"type": 2},
            startBinding=s_bind, endBinding=t_bind, endArrowhead=head, **extra))
        bound_refs[s_el].append({"id": aid, "type": "arrow"})
        bound_refs[t_el].append({"id": aid, "type": "arrow"})
        label = _edge_label(e)
        if label:
            lid = f"{aid}-label"
            lw, lh = _text_size(label, EDGE_FONT)
            if len(pts) > 2:     # Excalidraw centers labels on the middle segment
                mid = len(pts) // 2
                mx = sx + (pts[mid - 1][0] + pts[mid][0]) / 2
                my = sy + (pts[mid - 1][1] + pts[mid][1]) / 2
            else:
                mx, my = sx + pts[-1][0] / 2, sy + pts[-1][1] / 2
            els.append(_text(lid, label, mx - lw / 2, my - lh / 2, size=EDGE_FONT,
                             container=aid))
            bound_refs[aid].append({"id": lid, "type": "text"})

    for el in els:
        if el["id"] in bound_refs:
            el["boundElements"] = bound_refs[el["id"]]
    if elbow:
        repair_routes(els, pos, nodes)
    place_edge_labels(els)

    # title above everything (including routed arrows and boundaries)
    body_top = min(_min_y(el) for el in els if el["id"] not in ("title", "subtitle"))
    for el in els:
        if el["id"] == "title":
            el["y"] = body_top - (120 if meta else 80)
        elif el["id"] == "subtitle":
            el["y"] = body_top - 70
    els, n_user = merge_user_elements(els, base)
    if base:
        print(f"Updated from base: kept positions of {len(kept_ids)} node(s), placed "
              f"{len(pos) - len(kept_ids)} new, kept {n_user} hand-made element(s)", file=sys.stderr)
    if spec.get("legend", True):
        kinds = list(dict.fromkeys(n.get("kind", "service") for n in spec["nodes"]))
        styles = list(dict.fromkeys(e.get("style", "sync") for e in all_edges))
        els += build_legend(t, kinds, styles, max(_max_y(el) for el in els))
    return els


def _min_y(el):
    if el["type"] in ("arrow", "line"):
        return el["y"] + min(p[1] for p in el["points"])
    return el["y"]


def _max_y(el):
    if el["type"] in ("arrow", "line"):
        return el["y"] + max(p[1] for p in el["points"])
    return el["y"] + el["height"]


def build_legend(t, kinds, styles, bottom, extras=()):
    x0, y0 = MARGIN_X, bottom + 80
    els = [_text("legend-title", t["legend"], x0, y0, size=20, align="left", valign="top")]
    y = y0 + 44
    for i, k in enumerate(kinds):
        shape, bg, sstyle = KINDS.get(k, KINDS["service"])
        col, row = i % 4, i // 4
        lx, ly = x0 + col * 240, y + row * 52
        if shape == "cylinder":
            g = [f"g-legend-{k}"]
            els.append(_base(f"legend-k-{k}", "rectangle", lx, ly + 4, 40, 28,
                             backgroundColor=bg, strokeStyle=sstyle, groupIds=g))
            els.append(_base(f"legend-k-{k}-lid", "ellipse", lx, ly - 2, 40, 12,
                             backgroundColor=bg, strokeStyle=sstyle, groupIds=g))
        else:
            els.append(_base(f"legend-k-{k}", shape, lx, ly, 40, 30, backgroundColor=bg,
                             strokeStyle=sstyle,
                             roundness={"type": 3} if shape == "rectangle" else None))
        els.append(_text(f"legend-k-{k}-t", t["kinds"].get(k, k), lx + 52, ly + 4, size=16,
                         align="left", valign="top"))
    y += ((len(kinds) + 3) // 4) * 52 + 10
    for j, s in enumerate(styles):
        sstyle, head = EDGE_STYLES.get(s, EDGE_STYLES["sync"])
        ly = y + j * 36
        els.append(_arrow(f"legend-e-{s}", x0, ly + 10, [[0, 0], [70, 0]],
                          strokeStyle=sstyle, endArrowhead=head, roundness={"type": 2}))
        els.append(_text(f"legend-e-{s}-t", t["edges"][s], x0 + 85, ly, size=16,
                         align="left", valign="top"))
    y += len(styles) * 36
    for j, (eid, make, label) in enumerate(extras):
        ly = y + j * 36
        els += make(x0, ly)
        els.append(_text(f"{eid}-t", label, x0 + 85, ly, size=16, align="left", valign="top"))
    return els


# --------------------------------------------------------------------------
# Sequence -> Excalidraw
# --------------------------------------------------------------------------
FRAGMENTS = ("alt", "opt", "loop", "par", "critical", "break")


def _flatten(items, depth=0, out=None, frames=None):
    """Turn nested messages/fragments into rows.
    Row kinds: ("msg", m), ("note", m), ("open", frag, depth), ("else", label, frag), ("close", frag)."""
    out = [] if out is None else out
    frames = [] if frames is None else frames
    for m in items:
        if m.get("fragment"):
            if m["fragment"] not in FRAGMENTS:
                raise ValueError(f"Unknown fragment {m['fragment']!r}; use one of {FRAGMENTS}")
            frag = {"spec": m, "depth": depth, "rows": []}
            frames.append(frag)
            out.append(("open", frag))
            _flatten(m.get("messages", []), depth + 1, out, frames)
            for alt in m.get("else", []):
                out.append(("else", alt.get("label", ""), frag))
                _flatten(alt.get("messages", []), depth + 1, out, frames)
            out.append(("close", frag))
        elif m.get("note"):
            out.append(("note", m))
        else:
            out.append(("msg", m))
    return out, frames


def _participants_in(m, acc):
    if m.get("fragment"):
        for x in m.get("messages", []):
            _participants_in(x, acc)
        for alt in m.get("else", []):
            for x in alt.get("messages", []):
                _participants_in(x, acc)
    elif m.get("note"):
        acc.add(m.get("over"))
    else:
        acc.update([m["from"], m["to"]])
    return acc


def _activations(rows):
    """Activation intervals: a sync call A->B keeps B active until B's last return to A
    before A calls B again (so alt/else branches with several returns stay covered)."""
    msgs = [(i, r[1]) for i, r in enumerate(rows) if r[0] == "msg"]
    acts, used = [], set()
    for k, (i, m) in enumerate(msgs):
        if m.get("style", "sync") != "sync" or m["from"] == m["to"]:
            continue
        end = None
        for j, m2 in msgs[k + 1:]:
            if (m2.get("style", "sync") == "sync" and m2["from"] == m["from"]
                    and m2["to"] == m["to"]):
                break
            if (j not in used and m2.get("style") == "return"
                    and m2["from"] == m["to"] and m2["to"] == m["from"]):
                end = j
        if end is not None:
            used.update(j for j, m2 in msgs[k + 1:] if j <= end and m2.get("style") == "return"
                        and m2["from"] == m["to"] and m2["to"] == m["from"])
        acts.append((m["to"], i, end, m))
    return acts


def build_sequence(spec, t):
    els = []
    parts = spec["participants"]
    col_w, box_w, box_h = 270, 200, 70
    top = MARGIN_Y
    step_h, frame_h = 62, 44
    els.append(_text("title", spec.get("title", t["sequence"]), MARGIN_X, 30, size=32,
                     align="left", valign="top"))
    if spec.get("subtitle"):
        els.append(_text("subtitle", spec["subtitle"], MARGIN_X, 80, size=18, align="left",
                         valign="top", color=MUTED))
    pid = [p["id"] for p in parts]
    rows, frames = _flatten(spec["messages"])
    for r in rows:
        if r[0] == "msg":
            for k in ("from", "to"):
                if r[1][k] not in pid:
                    raise ValueError(f"Message references unknown participant {r[1][k]!r}")

    # vertical position of each row
    ys, y = [], top + box_h + 64
    for r in rows:
        ys.append(y)
        y += {"msg": step_h, "note": step_h, "open": frame_h, "else": frame_h,
              "close": 26}[r[0]]
    life_end = y + 30
    xs = {p["id"]: MARGIN_X + i * col_w + box_w / 2 for i, p in enumerate(parts)}

    for p in parts:
        cx = xs[p["id"]]
        shape, bg, sstyle = KINDS.get(p.get("kind", "service"), KINDS["service"])
        shape = "rectangle" if shape == "cylinder" else shape
        bid = f"p-{p['id']}"
        label = p["label"] + (f"\n[{p['tech']}]" if p.get("tech") else "")
        tw, th = _text_size(label, 16)
        els.append(_base(bid, shape, cx - box_w / 2, top, box_w, box_h, backgroundColor=bg,
                         strokeStyle=sstyle,
                         roundness={"type": 3} if shape == "rectangle" else None,
                         boundElements=[{"id": bid + "-t", "type": "text"}]))
        els.append(_text(bid + "-t", label, cx - tw / 2, top + (box_h - th) / 2, size=16,
                         container=bid))
        els.append(_base(f"life-{p['id']}", "line", cx, top + box_h, 0, life_end - top - box_h,
                         strokeStyle="dashed", strokeColor=BOUNDARY, strokeWidth=1,
                         points=[[0, 0], [0, life_end - top - box_h]], lastCommittedPoint=None,
                         startBinding=None, endBinding=None, startArrowhead=None,
                         endArrowhead=None))

    # fragments (frames), drawn behind messages; their tags go on top later
    tags = []

    def tag_box(eid, text, x, y):
        tw, th = _text_size(text, 14)
        box = _base(eid, "rectangle", x, y, tw + 16, th + 8, backgroundColor="#ffffff",
                    strokeColor=MUTED, strokeWidth=1, roughness=0,
                    boundElements=[{"id": eid + "-t", "type": "text"}])
        txt = _text(eid + "-t", text, x + 8, y + 4, size=14, container=eid,
                    color=MUTED, font=3)
        return [box, txt]
    open_at = {}
    else_at = defaultdict(list)
    for i, r in enumerate(rows):
        if r[0] == "open":
            open_at[id(r[1])] = i
        elif r[0] == "else":
            else_at[id(r[2])].append((i, r[1]))
        elif r[0] == "close":
            frag = r[1]
            s = frag["spec"]
            who = _participants_in(s, set()) - {None}
            xs_in = [xs[w] for w in who if w in xs] or list(xs.values())
            inset = 18 * frag["depth"]
            x0 = min(xs_in) - box_w / 2 + 10 + inset
            x1 = max(xs_in) + box_w / 2 - 10 - inset
            y0 = ys[open_at[id(frag)]] - 8
            y1 = ys[i] + 10
            fid = f"frag-{len([e for e in els if e['id'].startswith('frag-') and e['type'] == 'rectangle'])}"
            els.append(_base(fid, "rectangle", x0, y0, x1 - x0, y1 - y0, strokeColor=MUTED,
                             strokeWidth=1, roundness=None))
            tag = s["fragment"] + (f" [{s['label']}]" if s.get("label") else "")
            tags += tag_box(f"{fid}-tag", tag, x0, y0)
            for j, (row_i, lab) in enumerate(else_at.get(id(frag), [])):
                ly = ys[row_i] + 4
                els.append(_base(f"{fid}-else-{j}", "line", x0, ly, x1 - x0, 0,
                                 strokeStyle="dashed", strokeColor=MUTED, strokeWidth=1,
                                 points=[[0, 0], [x1 - x0, 0]], lastCommittedPoint=None,
                                 startBinding=None, endBinding=None, startArrowhead=None,
                                 endArrowhead=None))
                word = "and" if s["fragment"] == "par" else "else"
                tags += tag_box(f"{fid}-else-{j}-tag",
                                f"{word} [{lab}]" if lab else word, x0, ly)

    # activation bars
    acts = _activations(rows)
    bars = defaultdict(list)          # participant -> [(y0, y1)]
    for k, (who, i, end, _) in enumerate(acts):
        y0 = ys[i] - 4
        y1 = ys[end] + 4 if end is not None else ys[i] + 34
        bars[who].append((y0, y1))
        els.append(_base(f"act-{k}", "rectangle", xs[who] - 7, y0, 14, y1 - y0,
                         backgroundColor="#ffffff", strokeWidth=1, roughness=0))

    els += tags

    def active(who, yy):
        return any(a <= yy <= b for a, b in bars.get(who, []))

    n = 0
    for i, r in enumerate(rows):
        y = ys[i]
        if r[0] == "note":
            m = r[1]
            nx = xs.get(m.get("over"), xs[pid[0]])
            tw, th = _text_size(m["note"], 14)
            els.append(_base(f"note-{i}", "rectangle", nx - tw / 2 - 10, y - 14, tw + 20,
                             th + 14, backgroundColor="#fff9db", strokeStyle="dotted",
                             strokeWidth=1))
            els.append(_text(f"note-{i}-t", m["note"], nx - tw / 2, y - 7, size=14))
            continue
        if r[0] != "msg":
            continue
        m = r[1]
        n += 1
        style = m.get("style", "sync")
        sstyle, head = EDGE_STYLES.get(style, EDGE_STYLES["sync"])
        x1, x2 = xs[m["from"]], xs[m["to"]]
        aid = f"msg-{i}"
        label = f"{n}. {m['label']}" if spec.get("autonumber", True) else m["label"]
        if x1 == x2:
            pts = [[0, 0], [60, 0], [60, 30], [0, 30]]
            sx = x1 + (7 if active(m["from"], y) else 0)
        else:
            d = 1 if x2 > x1 else -1
            sx = x1 + d * (7 if active(m["from"], y) else 0)
            ex = x2 - d * (7 if active(m["to"], y) else 0)
            pts = [[0, 0], [ex - sx, 0]]
        els.append(_arrow(aid, sx, y, pts, strokeStyle=sstyle, endArrowhead=head,
                          roundness=None, groupIds=[f"g-{aid}"]))
        tw, th = _text_size(label, EDGE_FONT)
        mid = (x1 + x2) / 2 if x1 != x2 else x1 + 70 + tw / 2
        lab = _text(aid + "-label", label, mid - tw / 2, y - th - 4, size=EDGE_FONT)
        lab["groupIds"] = [f"g-{aid}"]     # grouped: label moves with its arrow
        els.append(lab)

    if spec.get("legend", True):
        styles = list(dict.fromkeys(r[1].get("style", "sync") for r in rows if r[0] == "msg"))
        extras = []
        if acts:
            extras.append(("legend-act", lambda x, y: [
                _base("legend-act", "rectangle", x + 28, y - 2, 14, 28,
                      backgroundColor="#ffffff", strokeWidth=1, roughness=0)],
                t["activation"]))
        if frames:
            extras.append(("legend-frag", lambda x, y: [
                _base("legend-frag", "rectangle", x, y, 70, 24, strokeColor=MUTED,
                      strokeWidth=1)], t["fragment"]))
        els += build_legend(t, [], styles, life_end, extras)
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


ELK_MIN_NODES = 13       # "auto" turns ELK on for flowcharts with more boxes than 12
MERMAID_LAYOUTS = ("auto", "elk", "dagre", "none")


def mermaid_layout(spec):
    """Layout engine to request in the Mermaid frontmatter, or None to leave it out.
    auto: ELK for large diagrams, where Dagre tangles edges; nothing for small ones, so
    the renderer's default applies. elk / dagre: always that engine. none: no config at
    all (for tools that build their own layout, such as Figma's generate_diagram)."""
    choice = spec.get("mermaid_layout", "auto")
    if choice not in MERMAID_LAYOUTS:
        raise ValueError(f'"mermaid_layout" must be one of {", ".join(MERMAID_LAYOUTS)}, '
                         f'not {choice!r}')
    if choice == "auto":
        return "elk" if len(spec.get("nodes", [])) >= ELK_MIN_NODES else None
    return None if choice == "none" else choice


def to_mermaid_architecture(spec, t):
    direction = spec.get("direction", "LR")
    out = ["---", f"title: {_yaml_str(spec.get('title', t['diagram']))}"]
    layout = mermaid_layout(spec)
    if layout:
        # Mermaid 12+ bundles ELK; on 11 a renderer needs @mermaid-js/layout-elk, and one
        # without it ignores the line and falls back to its default layout
        out += ["config:", f"  layout: {layout}"]
    out += ["---", f"flowchart {direction}"]
    nodes = spec["nodes"]
    bmap = {b["id"]: b for b in spec.get("boundaries", [])}

    def node_line(n, indent):
        o, c = MM_SHAPES.get(n.get("kind"), ('["', '"]'))
        label = f"<b>{n['label']}</b>"
        if n.get("tech"):
            label += f"<br/>[{n['tech']}]"
        if n.get("desc"):
            label += f"<br/><i>{n['desc']}</i>"
        return f"{indent}{_mm_id(n['id'])}{o}{_mm_txt(label)}{c}"

    def emit(bid, depth):
        ind = "    " * (depth + 1)
        for n in nodes:
            if n.get("boundary") == bid:
                out.append(node_line(n, ind))
        for cid, b in bmap.items():
            parent = b.get("parent") if b.get("parent") in bmap else None
            if parent == bid:
                out.append(f'{ind}subgraph {_mm_id("b_" + cid)}["{_mm_txt(b["label"])}"]')
                emit(cid, depth + 1)
                out.append(f"{ind}end")
    emit(None, 0)
    for n in nodes:   # nodes pointing at an unknown boundary
        if n.get("boundary") and n["boundary"] not in bmap:
            out.append(node_line(n, "    "))
    for e in spec.get("edges", []):
        arrow = {"sync": "-->", "async": "-.->", "return": "-.->", "data": "==>"}[
            e.get("style", "sync")]
        label = _edge_label(e).replace("\n", " ").strip()
        lab = f'|"{_mm_txt(label)}"|' if label else ""
        out.append(f"    {_mm_id(e['from'])} {arrow}{lab} {_mm_id(e['to'])}")
    used = list(dict.fromkeys(n.get("kind", "service") for n in nodes))
    for k in used:   # classDefs by role (some renderers, e.g. FigJam, may drop them)
        _, bg, sstyle = KINDS.get(k, KINDS["service"])
        dash = ",stroke-dasharray:5 5" if sstyle == "dashed" else ""
        out.append(f"    classDef {k} fill:{bg},stroke:{STROKE},color:#000{dash}")
    for k in used:
        ids = ",".join(_mm_id(n["id"]) for n in nodes if n.get("kind", "service") == k)
        out.append(f"    class {ids} {k}")
    return "\n".join(out) + "\n"


ICON_MODES = ("logos", "builtin")
ICONS_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           "..", "assets", "icons.json"))


def _load_icons():
    with open(ICONS_FILE, encoding="utf-8") as f:
        d = json.load(f)
    return ([(re.compile(rx, re.I), icon) for rx, icon in d["rules"]], d["kinds"],
            [(re.compile(rx, re.I), icon) for rx, icon in d["groups"]])


def _arch_txt(text):
    """Text for a [title] or -[label]-: no brackets, no line breaks."""
    return " ".join(str(text).replace("[", "(").replace("]", ")").split())


def _arch_sides(a, b):
    """Sides for an architecture-beta edge. Mermaid reads them as placement: R--L puts the
    two services in one row, B--T in one column, and a 90-degree pair such as R--T puts the
    second one to the right and below. So sides follow where the boxes really are; giving
    R--L to boxes in different rows squeezes them into one line."""
    ax, ay = a[0] + a[2] / 2, a[1] + a[3] / 2
    bx, by = b[0] + b[2] / 2, b[1] + b[3] / 2
    dx, dy = bx - ax, by - ay
    same_row = abs(dy) < max(a[3], b[3]) / 2
    same_col = abs(dx) < max(a[2], b[2]) / 2
    if same_row or (not same_col and abs(dx) > 3 * abs(dy) and abs(dy) < max(a[3], b[3])):
        return ("R", "L") if dx > 0 else ("L", "R")
    if same_col:
        return ("B", "T") if dy > 0 else ("T", "B")
    return ("R" if dx > 0 else "L"), ("T" if dy > 0 else "B")


def to_mermaid_icons(spec, t, mode="logos"):
    """Mermaid architecture diagram (architecture-beta) with an icon per box. An extra to
    the flowchart .mmd, never a replacement: static Markdown renderers (GitHub, GitLab)
    don't load icon packs, and this diagram type has no dashed lines or shapes."""
    if mode not in ICON_MODES:
        raise ValueError(f'"icons" must be one of {", ".join(ICON_MODES)}, not {mode!r}')
    rules, kinds, group_rules = _load_icons()
    nodes = spec["nodes"]
    bmap = {b["id"]: b for b in spec.get("boundaries", [])}

    def icon_of(n):
        if mode == "logos":
            for field in (n.get("tech", ""), n.get("label", "")):
                for rx, icon in rules:
                    if field and rx.search(field):
                        return icon
        return kinds.get(n.get("kind", "service"), "server")

    def group_icon(b):
        if mode == "logos":
            text = f'{b.get("label", "")} {b.get("type", "")}'
            for rx, icon in group_rules:
                if rx.search(text):
                    return icon
        return "cloud"

    out = ["---", f"title: {_yaml_str(spec.get('title', t['diagram']))}", "---", "architecture-beta"]
    done, order = set(), []

    def visit(bid, seen=()):                     # parents before children
        if bid in done or bid in seen:
            return
        parent = bmap[bid].get("parent")
        if parent in bmap:
            visit(parent, seen + (bid,))
        done.add(bid)
        order.append(bid)
    for bid in bmap:
        visit(bid)
    for bid in order:
        b = bmap[bid]
        parent = b.get("parent")
        inside = f" in {_mm_id('g_' + parent)}" if parent in bmap else ""
        out.append(f"    group {_mm_id('g_' + bid)}({group_icon(b)})[{_arch_txt(b['label'])}]{inside}")
    for n in nodes:
        inside = f" in {_mm_id('g_' + n['boundary'])}" if n.get("boundary") in bmap else ""
        out.append(f"    service {_mm_id(n['id'])}({icon_of(n)})[{_arch_txt(n['label'])}]{inside}")
    # Sides come from the Excalidraw layout, so both drawings agree on what sits where
    # This diagram type has one connection point per side of a service, so arrows that
    # share a side meet in one spot and their labels pile up. Keep it to the topology:
    # no response arrows (the flowchart has them), one arrow per pair of services, and
    # the verb alone as the label.
    pos = layout(spec, t)
    seen_pairs = set()
    for e in spec.get("edges", []):
        if e["from"] not in pos or e["to"] not in pos or e["from"] == e["to"]:
            continue
        pair = frozenset((e["from"], e["to"]))
        if e.get("style") == "return" or pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        s_side, t_side = _arch_sides(pos[e["from"]], pos[e["to"]])
        label = _arch_txt(e.get("label", ""))
        line = f"-[{label}]->" if label else "-->"
        out.append(f"    {_mm_id(e['from'])}:{s_side} {line} {t_side}:{_mm_id(e['to'])}")
    return "\n".join(out) + "\n"


def to_mermaid_sequence(spec, t):
    out = []
    if spec.get("title"):
        out += ["---", f"title: {_yaml_str(spec['title'])}", "---"]
    out.append("sequenceDiagram")
    if spec.get("autonumber", True):
        out.append("    autonumber")
    for p in spec["participants"]:
        kw = "actor" if p.get("kind") == "person" else "participant"
        label = p["label"] + (f" ({p['tech']})" if p.get("tech") else "")
        out.append(f"    {kw} {_mm_id(p['id'])} as {label}")
    rows, _ = _flatten(spec["messages"])
    acts = _activations(rows)
    opens = {i for _, i, end, _ in acts if end is not None}
    closes = {end for _, _, end, _ in acts if end is not None}
    depth = 1
    for i, r in enumerate(rows):
        ind = "    " * depth
        if r[0] == "open":
            s = r[1]["spec"]
            out.append(f"{ind}{s['fragment']} {s.get('label', '')}".rstrip())
            depth += 1
        elif r[0] == "else":
            word = "and" if r[2]["spec"]["fragment"] == "par" else "else"
            out.append(f"{'    ' * (depth - 1)}{word} {r[1]}".rstrip())
        elif r[0] == "close":
            depth -= 1
            out.append(f"{'    ' * depth}end")
        elif r[0] == "note":
            over = r[1].get("over", spec["participants"][0]["id"])
            out.append(f"{ind}Note over {_mm_id(over)}: {r[1]['note']}")
        else:
            m = r[1]
            arrow = {"sync": "->>", "async": "-)", "return": "-->>", "data": "->>"}[
                m.get("style", "sync")]
            mark = "+" if i in opens else ("-" if i in closes else "")
            out.append(f"{ind}{_mm_id(m['from'])}{arrow}{mark}{_mm_id(m['to'])}: {m['label']}")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def validate(doc):
    errs = []
    if doc.get("type") != "excalidraw":
        errs.append("type != excalidraw")
    els = doc.get("elements", [])
    ids = [e["id"] for e in els]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errs.append(f"duplicate ids: {sorted(dup)}")
    by_id = {e["id"]: e for e in els}
    for e in els:
        if e.get("containerId"):
            c = by_id.get(e["containerId"])
            if not c:
                errs.append(f"{e['id']}: unknown containerId {e['containerId']}")
            elif e["id"] not in [b["id"] for b in (c.get("boundElements") or [])]:
                errs.append(f"{e['id']}: container {e['containerId']} does not list it "
                            f"in boundElements")
        for k in ("startBinding", "endBinding"):
            b = e.get(k)
            if b:
                tgt = by_id.get(b["elementId"])
                if not tgt:
                    errs.append(f"{e['id']}: {k} points to an unknown element")
                elif e["id"] not in [x["id"] for x in (tgt.get("boundElements") or [])]:
                    errs.append(f"{e['id']}: {b['elementId']} does not list the arrow in "
                                f"boundElements")
        for b in e.get("boundElements") or []:
            if b["id"] not in by_id:
                errs.append(f"{e['id']}: boundElements references unknown {b['id']}")
        if e["type"] in ("arrow", "line") and len(e.get("points", [])) < 2:
            errs.append(f"{e['id']}: arrow/line with fewer than 2 points")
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
    ap.add_argument("--only", choices=["excalidraw", "mermaid", "icons"])
    ap.add_argument("--icons", choices=ICON_MODES,
                    help="also write <out>.arch.mmd, a Mermaid architecture diagram with icons: "
                         "logos (Iconify 'logos' pack, built-in icon when no match) or builtin")
    ap.add_argument("--lang", help="en (default) or pt-BR; overrides the spec's \"lang\"")
    ap.add_argument("--palette", help="palette name (default, high-contrast) or path to a palette "
                                      "JSON; overrides the spec's \"palette\"")
    ap.add_argument("--base", metavar="FILE", help="existing .excalidraw to update: keeps node "
                    "positions and hand-made elements; overrides the spec's \"base\"")
    ap.add_argument("--validate", metavar="FILE")
    ap.add_argument("--list-nodes", metavar="FILE", help="print the id, kind hint and label of "
                    "every labeled box in a .excalidraw, to write a spec that updates it")
    ap.add_argument("--mermaid-layout", choices=MERMAID_LAYOUTS,
                    help="layout engine for the .mmd: auto (default: ELK above 12 boxes), elk, "
                         "dagre, or none (no config block, e.g. for Figma generate_diagram)")
    ap.add_argument("--library", action="append", default=[], metavar="FILE",
                    help="an .excalidrawlib (e.g. AWS Architecture Icons from "
                         "libraries.excalidraw.com): boxes whose tech names an item get its "
                         "icon. Repeatable")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    random.seed(a.seed)

    if a.list_nodes:
        with open(a.list_nodes, encoding="utf-8") as f:
            els = [e for e in json.load(f).get("elements", []) if not e.get("isDeleted")]
        by = {e["id"]: e for e in els}
        print("id\tshape\tgenerated\tlabel")
        for e in els:
            if e["type"] not in ("rectangle", "ellipse", "diamond") or str(e["id"]).startswith("legend"):
                continue
            txt = next((by[b["id"]]["text"] for b in e.get("boundElements") or []
                        if b["type"] == "text" and b["id"] in by), None)
            if txt:
                gen = "yes" if (e.get("customData") or {}).get(GEN_MARK) else "no"
                print(f"{e['id']}\t{e['type']}\t{gen}\t{' | '.join(txt.splitlines())}")
        return
    if a.validate:
        with open(a.validate, encoding="utf-8") as f:
            errs = validate(json.load(f))
        print("OK" if not errs else "\n".join(errs))
        sys.exit(1 if errs else 0)
    if not a.spec:
        ap.error("pass a JSON spec")

    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    t = tr(a.lang or spec.get("lang"))
    try:
        apply_palette(load_palette(a.palette or spec.get("palette"),
                                   os.path.dirname(os.path.abspath(a.spec))))
    except ValueError as ex:
        print(f"Spec error: {ex}", file=sys.stderr)
        sys.exit(2)
    is_seq = spec.get("type") == "sequence"
    spec_dir = os.path.dirname(os.path.abspath(a.spec))
    libs = list(a.library) + [p if os.path.isabs(p) else os.path.join(spec_dir, p)
                              for p in spec.get("libraries", [])]
    if libs and not is_seq:
        try:
            hit, miss = match_library_icons(spec, load_libraries(libs))
        except (OSError, ValueError, KeyError) as ex:
            print(f"Spec error: cannot read library: {ex}", file=sys.stderr)
            sys.exit(2)
        print(f"Library icons: {len(hit)} box(es)"
              + (f"; no item for: {', '.join(miss)} (set \"icon\" to an item name)" if miss else ""),
              file=sys.stderr)
    if a.mermaid_layout:
        spec["mermaid_layout"] = a.mermaid_layout
    written = []
    try:
        if a.only in (None, "excalidraw"):
            base = None
            base_ref = a.base or spec.get("base")
            if base_ref:
                bp = base_ref if os.path.isabs(base_ref) or a.base else os.path.join(
                    os.path.dirname(os.path.abspath(a.spec)), base_ref)
                if not os.path.exists(bp):
                    raise ValueError(f"Base file not found: {bp}")
                with open(bp, encoding="utf-8") as f:
                    base = json.load(f)
                if is_seq:
                    print("Note: --base is ignored for sequence diagrams (they are re-laid out "
                          "from the message order)", file=sys.stderr)
            doc = wrap_doc(build_sequence(spec, t) if is_seq else build_architecture(spec, t, base))
            errs = validate(doc)
            if errs:
                print("Validation errors:\n" + "\n".join(errs), file=sys.stderr)
                sys.exit(1)
            p = a.out + ".excalidraw"
            with open(p, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=2)
            written.append(p)
        if a.only in (None, "mermaid"):
            mm = to_mermaid_sequence(spec, t) if is_seq else to_mermaid_architecture(spec, t)
            p = a.out + ".mmd"
            with open(p, "w", encoding="utf-8") as f:
                f.write(mm)
            written.append(p)
        icons = a.icons or spec.get("icons") or ("logos" if a.only == "icons" else None)
        if icons and not is_seq and a.only in (None, "mermaid", "icons"):
            p = a.out + ".arch.mmd"
            with open(p, "w", encoding="utf-8") as f:
                f.write(to_mermaid_icons(spec, t, icons))
            written.append(p)
            if len(spec.get("nodes", [])) > 10:
                print("Note: Mermaid 11 lays out architecture diagrams with a force layout that "
                      "tangles above ~10 boxes; Mermaid 13 places them on a grid from the edge "
                      "sides and renders this one cleanly (icons need @mermaid-js/plugin-icons "
                      "there)", file=sys.stderr)
        elif icons and is_seq:
            print("Note: icons apply to architecture diagrams only", file=sys.stderr)
    except (KeyError, ValueError) as ex:
        print(f"Spec error: {ex}", file=sys.stderr)
        sys.exit(2)
    print("Wrote: " + ", ".join(written))


if __name__ == "__main__":
    main()
