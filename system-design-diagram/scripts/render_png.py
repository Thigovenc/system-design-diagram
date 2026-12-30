#!/usr/bin/env python3
"""
render_png.py - Review a .excalidraw diagram before delivering it.

Two passes:
  1. Layout lint (pure Python, always runs): overlapping boxes, text overflowing its
     box, arrows crossing boxes they don't connect, labels colliding, unlabeled arrows.
  2. PNG render with the real Excalidraw engine in headless Chrome, so you can LOOK at
     the result. Optional: needs Node/npm and Python Playwright with a Chromium browser.

Usage:
  python3 render_png.py diagram.excalidraw                 # lint + diagram.png
  python3 render_png.py diagram.excalidraw -o review.png
  python3 render_png.py diagram.excalidraw --lint-only

Exit codes: 0 clean (and rendered unless --lint-only), 1 lint found problems,
3 lint clean but the PNG could not be rendered (the message says what's missing).

First render installs a small renderer (Excalidraw + esbuild, ~60 MB) into
~/.cache/system-design-diagram/renderer; later renders reuse it.
"""
import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading

SHAPES = {"rectangle", "ellipse", "diamond"}
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "system-design-diagram", "renderer")
# Pinned so the renderer matches the version this skill was tested against
EXCALIDRAW_VERSION = "0.18"
# Wide diagrams get scaled down to this width; ~2400px keeps 15px labels readable
MAX_WIDTH = 2400
# Lint tolerance: shapes that overlap by fewer pixels than this are touching, not colliding
TOUCH = 2

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<script>window.EXCALIDRAW_ASSET_PATH = "/";</script><script src="exc.js"></script>
</head><body style="margin:0;background:#fff"></body></html>"""


# --------------------------------------------------------------------------
# Lint
# --------------------------------------------------------------------------
def _box(e):
    return e["x"], e["y"], e["x"] + e["width"], e["y"] + e["height"]


def _inter(a, b, tol=TOUCH):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return min(ax1, bx1) - max(ax0, bx0) > tol and min(ay1, by1) - max(ay0, by0) > tol


def _inside(a, b):
    """a fully inside b"""
    return a[0] >= b[0] - 1 and a[1] >= b[1] - 1 and a[2] <= b[2] + 1 and a[3] <= b[3] + 1


def _area(b):
    return (b[2] - b[0]) * (b[3] - b[1])


def _nests(a, b):
    """a is a smaller box drawn inside b (e.g. a component inside a container), not a
    duplicate sitting on top of it"""
    return _inside(a, b) and _area(b) > 1.5 * _area(a)


def _seg_hits(p, q, box, pad=4):
    x0, y0, x1, y1 = box[0] + pad, box[1] + pad, box[2] - pad, box[3] - pad
    for i in range(1, 50):
        t = i / 50
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if x0 < x < x1 and y0 < y < y1:
            return True
    return False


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


def lint(doc):
    els = [e for e in doc.get("elements", []) if not e.get("isDeleted")]
    by = {e["id"]: e for e in els}

    def label_of(e):
        for b in e.get("boundElements") or []:
            t = by.get(b["id"])
            if t and t["type"] == "text":
                return t
        return None

    def name(e):
        t = label_of(e)
        return f"'{t['text'].splitlines()[0]}'" if t else e["id"]

    # In a generated file, elements without the generator's mark were added by hand:
    # the lint doesn't ask for labels on those
    has_marks = any((e.get("customData") or {}).get("sdd") for e in els)
    nodes = [e for e in els if e["type"] in SHAPES and label_of(e)
             and not str(e["id"]).startswith("legend")]
    group_of = {}
    for e in els:   # a cylinder lid belongs to its box: arrows may end on it
        for g in e.get("groupIds") or []:
            group_of.setdefault(g, set()).add(e["id"])
    issues = []

    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            ba, bb = _box(a), _box(b)
            if _inter(ba, bb) and not _nests(ba, bb) and not _nests(bb, ba):
                issues.append(f"Boxes overlap: {name(a)} and {name(b)}. Give them different "
                              f"\"row\" or \"layer\" values in the spec.")
    bounds = [e for e in els if e["type"] == "rectangle" and str(e["id"]).startswith("boundary-")]
    for i, a in enumerate(bounds):
        for b in bounds[i + 1:]:
            ba, bb = _box(a), _box(b)
            if _inter(ba, bb) and not _inside(ba, bb) and not _inside(bb, ba):
                issues.append(f"Boundaries overlap: {a['id'][9:]} and {b['id'][9:]}. A box in one "
                              f"of them looks like it belongs to the other; give their nodes "
                              f"separate \"layer\" ranges or nest one in the other.")
    for e in els:
        c = by.get(e.get("containerId"))
        if e["type"] == "text" and c and c["type"] in SHAPES:
            if e["width"] > c["width"] + 2 or e["height"] > c["height"] + 2:
                issues.append(f"Text overflows its box: {name(c)}. Shorten the label/description "
                              f"or remove fixed \"width\"/\"height\".")
    arrows = [e for e in els if e["type"] == "arrow" and (e.get("startBinding") or e.get("endBinding"))]
    for a in arrows:
        ends = set()
        for k in ("startBinding", "endBinding"):
            if a.get(k):
                ends.add(a[k]["elementId"])
        for g_ids in group_of.values():           # lid ↔ box of the same cylinder
            if ends & g_ids:
                ends |= g_ids
        pts = [(a["x"] + p[0], a["y"] + p[1]) for p in a["points"]]
        for n in nodes:
            if n["id"] in ends:
                continue
            if any(_seg_hits(pts[k], pts[k + 1], _box(n)) for k in range(len(pts) - 1)):
                src = by.get((a.get("startBinding") or {}).get("elementId"))
                dst = by.get((a.get("endBinding") or {}).get("elementId"))
                issues.append(f"Arrow {name(src) if src else a['id']} → {name(dst) if dst else '?'} "
                              f"crosses {name(n)}. Move one of them to another \"row\".")
                break
        hand_made = has_marks and not (a.get("customData") or {}).get("sdd")
        if a.get("startBinding") and a.get("endBinding") and not label_of(a) and not hand_made:
            issues.append(f"Arrow {a['id']} has no label. Add \"label\" (verb + object) and "
                          f"\"protocol\".")
    # arrows running along the same line for a stretch read as one arrow
    segs = []
    for a in arrows:
        pts = [(a["x"] + p[0], a["y"] + p[1]) for p in a["points"]]
        for k in range(len(pts) - 1):
            segs.append((a, pts[k], pts[k + 1]))
    shared = set()
    for i, (a, p1, p2) in enumerate(segs):
        for b, q1, q2 in segs[i + 1:]:
            if a is b or (a["id"], b["id"]) in shared:
                continue
            for axis in (0, 1):               # 0: vertical segments (same x), 1: horizontal
                o = 1 - axis
                if (abs(p1[axis] - p2[axis]) < 1 and abs(q1[axis] - q2[axis]) < 1
                        and abs(p1[axis] - q1[axis]) < 6):
                    lo = max(min(p1[o], p2[o]), min(q1[o], q2[o]))
                    hi = min(max(p1[o], p2[o]), max(q1[o], q2[o]))
                    if hi - lo > 30:
                        shared.add((a["id"], b["id"]))
                        issues.append(f"Arrows {a['id']} and {b['id']} run on top of each other "
                                      f"for {int(hi - lo)}px. Spread the nodes (\"row\") or "
                                      f"use \"arrows\": \"straight\".")
    # a request and its response between the same two boxes should run side by side
    def cross(p1, p2, q1, q2):
        def side(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        d1, d2 = side(q1, q2, p1), side(q1, q2, p2)
        d3, d4 = side(p1, p2, q1), side(p1, p2, q2)
        return d1 * d2 < 0 and d3 * d4 < 0
    pair_of = {}
    for a in arrows:
        ends = frozenset((a.get(k) or {}).get("elementId") for k in ("startBinding", "endBinding"))
        pair_of.setdefault(ends, []).append(a)
    for ends, group in pair_of.items():
        for i, a in enumerate(group):
            pa = [(a["x"] + q[0], a["y"] + q[1]) for q in a["points"]]
            for b in group[i + 1:]:
                pb = [(b["x"] + q[0], b["y"] + q[1]) for q in b["points"]]
                if any(cross(pa[k], pa[k + 1], pb[j], pb[j + 1])
                       for k in range(len(pa) - 1) for j in range(len(pb) - 1)):
                    issues.append(f"Arrows {name(a)} and {name(b)} between the same boxes cross "
                                  f"each other. Use \"arrows\": \"straight\" or move a box.")
    labels = [e for e in els if e["type"] == "text" and by.get(e.get("containerId"), {}).get("type") == "arrow"]
    for i, a in enumerate(labels):
        for b in labels[i + 1:]:
            if _inter(_box(a), _box(b), tol=4):
                issues.append(f"Arrow labels collide: '{a['text'].splitlines()[0]}' and "
                              f"'{b['text'].splitlines()[0]}'. Shorten one or spread the nodes "
                              f"apart (different \"row\").")
        ax0, ay0, ax1, ay1 = _box(a)
        inner = (ax0 - 1, ay0 - 1, ax1 + 1, ay1 + 1)
        for o in arrows:
            if o["id"] == a.get("containerId"):
                continue
            pts = [(o["x"] + q[0], o["y"] + q[1]) for q in o["points"]]
            if any(_seg_rect(pts[k], pts[k + 1], inner) for k in range(len(pts) - 1)):
                issues.append(f"Arrow label '{a['text'].splitlines()[0]}' sits on the line of "
                              f"arrow {name(o)}. Spread the nodes apart (\"row\") or shorten "
                              f"the label.")
                break
        for n in nodes:
            if _inter(_box(a), _box(n), tol=6):
                issues.append(f"Arrow label '{a['text'].splitlines()[0]}' sits on {name(n)}. "
                              f"Shorten the label or move the nodes apart.")
                break
    return issues


# --------------------------------------------------------------------------
# Render
# --------------------------------------------------------------------------
def missing_prereqs():
    miss = []
    if not shutil.which("node") or not shutil.which("npm"):
        miss.append("Node.js + npm (https://nodejs.org)")
    try:
        import playwright  # noqa: F401
    except ImportError:
        miss.append("Python Playwright: pip install playwright && python3 -m playwright install chromium")
    return miss


def ensure_renderer():
    """Build the Excalidraw bundle once into the cache folder."""
    bundle = os.path.join(CACHE, "exc.js")
    if os.path.exists(bundle) and os.path.isdir(os.path.join(CACHE, "fonts")):
        return CACHE
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, "package.json"), "w") as f:
        json.dump({"name": "sdd-renderer", "private": True}, f)
    print("Installing the Excalidraw renderer (first run only)…", file=sys.stderr)
    subprocess.run(["npm", "install", "--silent", "--no-audit", "--no-fund",
                    f"@excalidraw/excalidraw@{EXCALIDRAW_VERSION}", "esbuild"],
                   cwd=CACHE, check=True)
    with open(os.path.join(CACHE, "entry.js"), "w") as f:
        f.write('import { exportToSvg } from "@excalidraw/excalidraw";\n'
                "window.exportToSvg = exportToSvg;\n")
    subprocess.run([os.path.join(CACHE, "node_modules", ".bin", "esbuild"), "entry.js", "--bundle",
                    "--format=iife", "--outfile=exc.js", "--loader:.css=empty",
                    "--loader:.woff2=file", '--define:process.env.NODE_ENV="production"',
                    "--minify", "--log-level=error"], cwd=CACHE, check=True)
    fonts = os.path.join(CACHE, "node_modules", "@excalidraw", "excalidraw", "dist", "prod", "fonts")
    shutil.copytree(fonts, os.path.join(CACHE, "fonts"), dirs_exist_ok=True)
    with open(os.path.join(CACHE, "page.html"), "w") as f:
        f.write(PAGE)
    return CACHE


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):        # keep the output to the lint and the result
        pass


def serve(folder):
    handler = functools.partial(_QuietHandler, directory=folder)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def render(doc, out_png):
    from playwright.sync_api import sync_playwright
    folder = ensure_renderer()
    srv = serve(folder)
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(args=["--no-sandbox"])
            except Exception:                       # no bundled Chromium: try installed Chrome
                browser = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{srv.server_address[1]}/page.html")
            w, h = page.evaluate("""async (doc) => {
                const svg = await window.exportToSvg({elements: doc.elements,
                  appState: {...(doc.appState || {}), exportBackground: true,
                             viewBackgroundColor: "#ffffff"}, files: doc.files || {}});
                document.body.appendChild(svg);
                await document.fonts.ready;
                return [parseFloat(svg.getAttribute("width")), parseFloat(svg.getAttribute("height"))];
            }""", doc)
            scale = min(1.0, MAX_WIDTH / w)
            page.set_viewport_size({"width": int(w * scale) + 2, "height": int(h * scale) + 2})
            page.evaluate(f"""() => {{ const s = document.querySelector('svg');
                s.style.width = '{w * scale}px'; s.style.height = '{h * scale}px'; }}""")
            page.wait_for_timeout(200)
            page.locator("svg").first.screenshot(path=out_png)
            browser.close()
    finally:
        srv.shutdown()
    return out_png


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help=".excalidraw file")
    ap.add_argument("-o", "--out", help="PNG path (default: next to the file)")
    ap.add_argument("--lint-only", action="store_true")
    a = ap.parse_args()
    try:
        with open(a.file, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as ex:
        print(f"Cannot read {a.file}: {ex}", file=sys.stderr)
        sys.exit(2)

    issues = lint(doc)
    if issues:
        print(f"Layout lint: {len(issues)} problem(s)")
        for i in issues:
            print(f"  - {i}")
    else:
        print("Layout lint: no problems found")
    if a.lint_only:
        sys.exit(1 if issues else 0)

    miss = missing_prereqs()
    if miss:
        print("PNG not rendered. Missing: " + "; ".join(miss) +
              ". Review the lint above instead, or open the file at excalidraw.com.")
        sys.exit(1 if issues else 3)
    out = a.out or os.path.splitext(a.file)[0] + ".png"
    try:
        render(doc, out)
    except Exception as ex:      # renderer problems must not hide the lint result
        print(f"PNG not rendered: {type(ex).__name__}: {str(ex).splitlines()[0][:200]}. "
              f"If Chromium is missing: python3 -m playwright install chromium")
        sys.exit(1 if issues else 3)
    print(f"Rendered: {out}  (open it and check it against the review list in SKILL.md)")
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
