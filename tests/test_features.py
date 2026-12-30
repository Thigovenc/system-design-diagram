"""Tests for palettes, elbow arrows, updating with --base, --list-nodes and the layout lint.

Run: python3 -m unittest discover tests
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "system-design-diagram")
GEN = os.path.join(SKILL, "scripts", "diagram_gen.py")
RENDER = os.path.join(SKILL, "scripts", "render_png.py")
ASSETS = os.path.join(SKILL, "assets")
ARCH = os.path.join(ASSETS, "example-architecture.json")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "evals"))
from render_png import lint  # noqa: E402
from grade import run_checks  # noqa: E402


def read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def gen(spec, tmp, *extra, name="out"):
    """spec: a path or a dict. Returns (excalidraw doc, CompletedProcess)."""
    if isinstance(spec, dict):
        p = os.path.join(tmp, f"{name}-spec.json")
        write_json(spec, p)
        spec = p
    out = os.path.join(tmp, name)
    r = subprocess.run([sys.executable, GEN, spec, "-o", out, *extra], capture_output=True, text=True)
    doc = read_json(out + ".excalidraw") if r.returncode == 0 else None
    return doc, r


def by_id(doc):
    return {e["id"]: e for e in doc["elements"]}


class TestPalette(unittest.TestCase):
    def test_notation_table_matches_default_palette(self):
        pal = read_json(os.path.join(ASSETS, "palette.json"))
        with open(os.path.join(SKILL, "references", "notation.md"), encoding="utf-8") as f:
            table = f.read()
        for kind, v in pal["kinds"].items():
            row = next((l for l in table.splitlines() if f"`{kind}`" in l and l.startswith("|")), None)
            self.assertIsNotNone(row, f"notation.md has no row for {kind}")
            self.assertIn(v["fill"], row, f"{kind}: fill differs between palette.json and notation.md")

    def test_high_contrast_changes_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _ = gen(ARCH, tmp, name="d")
            h, _ = gen(ARCH, tmp, "--palette", "high-contrast", name="h")
            dd, hh = by_id(d), by_id(h)
            self.assertNotEqual(dd["orders"]["backgroundColor"], hh["orders"]["backgroundColor"])
            self.assertEqual(hh["orders"]["roughness"], 0)
            self.assertEqual(hh["orders-text"]["fontFamily"], 2)

    def test_partial_custom_palette_from_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_json({"name": "acme", "kinds": {"service": {"shape": "rectangle",
                       "fill": "#123456", "border": "solid"}}}, os.path.join(tmp, "acme.json"))
            spec = dict(read_json(ARCH), palette="acme.json")
            doc, r = gen(spec, tmp)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(by_id(doc)["orders"]["backgroundColor"], "#123456")
            self.assertEqual(by_id(doc)["db"]["backgroundColor"], "#ffec99")   # untouched kinds

    def test_bad_palettes_fail_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, r = gen(ARCH, tmp, "--palette", "nope")
            self.assertEqual(r.returncode, 2)
            self.assertIn("high-contrast", r.stderr)
            write_json({"kinds": {"service": {"shape": "hexagon", "fill": "#fff", "border": "solid"}}},
                       os.path.join(tmp, "bad.json"))
            _, r = gen(ARCH, tmp, "--palette", os.path.join(tmp, "bad.json"))
            self.assertEqual(r.returncode, 2)
            self.assertIn("shape must be one of", r.stderr)


class TestElbowArrows(unittest.TestCase):
    def test_elbow_by_default_with_fixed_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = gen(ARCH, tmp)
            arrows = [e for e in doc["elements"] if e["type"] == "arrow" and e["id"].startswith("edge-")]
            self.assertTrue(arrows)
            for a in arrows:
                self.assertTrue(a["elbowed"], a["id"])
                for k in ("startBinding", "endBinding"):
                    fp = a[k]["fixedPoint"]
                    self.assertTrue(0 <= fp[0] <= 1 and 0 <= fp[1] <= 1, fp)
                    self.assertTrue(fp[0] in (0, 1) or fp[1] in (0, 1), "fixedPoint must be on a side")
                pts = a["points"]
                for p, q in zip(pts, pts[1:]):        # every segment axis-aligned
                    self.assertTrue(abs(p[0] - q[0]) < 0.01 or abs(p[1] - q[1]) < 0.01, a["id"])

    def test_straight_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = gen(dict(read_json(ARCH), arrows="straight"), tmp)
            self.assertFalse(any(e.get("elbowed") for e in doc["elements"]))
            _, r = gen(dict(read_json(ARCH), arrows="curvy"), tmp)
            self.assertEqual(r.returncode, 2)

    def test_lanes_do_not_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = gen(os.path.join(ROOT, "examples", "url-shortener.json"), tmp)
            self.assertFalse([i for i in lint(doc) if "on top of each other" in i])

    def test_arrow_from_above_binds_to_cylinder_lid(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = gen(os.path.join(ROOT, "examples", "deployment-multi-az.json"), tmp)
            ends = {e["endBinding"]["elementId"] for e in doc["elements"]
                    if e["type"] == "arrow" and e.get("endBinding")}
            self.assertIn("s3-lid", ends)
            lid = by_id(doc)["s3-lid"]
            self.assertTrue(any(b["type"] == "arrow" for b in lid["boundElements"]))


class TestUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.v1, _ = gen(ARCH, self.tmp, name="v1")
        edited = copy.deepcopy(self.v1)
        b = by_id(edited)
        for eid in ("psp", "psp-text"):          # the user drags a box
            b[eid]["y"] += 150
        note = copy.deepcopy(b["title"])
        note.update(id="user-note", text="TODO: check", originalText="TODO: check",
                    customData=None, y=b["psp"]["y"] + 140)
        edited["elements"].append(note)
        self.edited_path = os.path.join(self.tmp, "v1-edited.excalidraw")
        write_json(edited, self.edited_path)
        self.edited = edited
        spec = read_json(ARCH)
        spec["nodes"] = [n for n in spec["nodes"] if n["id"] != "redis"]
        spec["edges"] = [e for e in spec["edges"] if "redis" not in (e["from"], e["to"])]
        spec["nodes"].append({"id": "mail", "label": "SendGrid", "kind": "external", "layer": 6, "row": 4})
        spec["edges"].append({"from": "payment", "to": "mail", "label": "Sends receipt"})
        self.spec = spec

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_generated_elements_are_marked(self):
        self.assertTrue(all((e.get("customData") or {}).get("sdd") for e in self.v1["elements"]))

    def test_update_keeps_layout_and_hand_made_elements(self):
        v2, r = gen(self.spec, self.tmp, "--base", self.edited_path, name="v2")
        self.assertEqual(r.returncode, 0, r.stderr)
        old, new = by_id(self.edited), by_id(v2)
        for nid in ("customer", "spa", "gw", "orders", "db", "topic", "payment", "psp"):
            self.assertEqual((old[nid]["x"], old[nid]["y"]), (new[nid]["x"], new[nid]["y"]), nid)
        self.assertNotIn("redis", new)
        self.assertIn("mail", new)
        self.assertIn("user-note", new)
        self.assertIn("kept 1 hand-made", r.stderr)
        r = subprocess.run([sys.executable, GEN, "--validate", os.path.join(self.tmp, "v2.excalidraw")],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "OK")
        for nid, (x, y, w, h) in ((n, (e["x"], e["y"], e["width"], e["height"])) for n, e in new.items()
                                  if n == "mail"):
            for other in ("psp", "payment"):
                o = new[other]
                self.assertFalse(x < o["x"] + o["width"] and o["x"] < x + w
                                 and y < o["y"] + o["height"] and o["y"] < y + h, other)

    def test_missing_base_is_a_spec_error(self):
        _, r = gen(self.spec, self.tmp, "--base", os.path.join(self.tmp, "nope.excalidraw"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("Base file not found", r.stderr)

    def test_list_nodes(self):
        r = subprocess.run([sys.executable, GEN, "--list-nodes", self.edited_path],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"(?m)^psp\trectangle\tyes\tPayment provider")
        self.assertNotIn("legend", r.stdout)

    def test_update_eval_rewards_update_and_punishes_redraw(self):
        evals = {e["id"]: e for e in read_json(os.path.join(ROOT, "evals", "evals.json"))["evals"]}
        ev = evals["update-orders-en"]
        fixture = os.path.join(ROOT, "evals", "fixtures", "orders.excalidraw")
        ws_good, ws_bad = os.path.join(self.tmp, "good"), os.path.join(self.tmp, "bad")
        os.makedirs(ws_good)
        os.makedirs(ws_bad)
        spec = read_json(ARCH)
        spec["nodes"] = [n for n in spec["nodes"] if n["id"] != "redis"]
        spec["edges"] = [e for e in spec["edges"] if "redis" not in (e["from"], e["to"])]
        spec["nodes"] += [{"id": "notify", "label": "Notification Service", "kind": "service",
                           "tech": "Node.js", "boundary": "aws", "layer": 5, "row": 3},
                          {"id": "sg", "label": "SendGrid", "kind": "external", "layer": 6, "row": 3}]
        spec["edges"] += [{"from": "topic", "to": "notify", "label": "Consumes", "style": "async"},
                          {"from": "notify", "to": "sg", "label": "Sends email", "protocol": "HTTPS"}]
        p = os.path.join(self.tmp, "upd.json")
        write_json(spec, p)
        subprocess.run([sys.executable, GEN, p, "-o", os.path.join(ws_good, "orders"), "--base", fixture],
                       check=True, capture_output=True)
        subprocess.run([sys.executable, GEN, p, "-o", os.path.join(ws_bad, "orders")],
                       check=True, capture_output=True)                     # redrawn from scratch
        good = {c["check"] for c in run_checks(ev, ws_good) if not c["pass"]}
        bad = {c["check"] for c in run_checks(ev, ws_bad) if not c["pass"]}
        self.assertEqual(good, set())
        self.assertIn("keeps_positions", bad)
        self.assertTrue(any(c.startswith("keeps 'TODO") for c in bad))


class TestLint(unittest.TestCase):
    def test_examples_are_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            specs = [os.path.join(ASSETS, f) for f in os.listdir(ASSETS)
                     if f.startswith("example-") and f.endswith(".json")]
            specs += [os.path.join(ROOT, "examples", f) for f in os.listdir(os.path.join(ROOT, "examples"))]
            for i, sp in enumerate(specs):
                with self.subTest(spec=os.path.basename(sp)):
                    doc, r = gen(sp, tmp, name=f"s{i}")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(lint(doc), [])

    def test_lint_flags_overlap_overflow_and_crossing(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = gen(ARCH, tmp)
            b = by_id(doc)
            b["db"]["x"], b["db"]["y"] = b["redis"]["x"] + 30, b["redis"]["y"] + 20
            b["gw"]["width"] = 40
            issues = "\n".join(lint(doc))
            self.assertIn("Boxes overlap", issues)
            self.assertIn("Text overflows", issues)
            self.assertRegex(issues, r"crosses|overlap")

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            gen(ARCH, tmp)
            path = os.path.join(tmp, "out.excalidraw")
            r = subprocess.run([sys.executable, RENDER, path, "--lint-only"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("no problems", r.stdout)
            doc = read_json(path)
            by_id(doc)["db"]["x"] = by_id(doc)["redis"]["x"]
            by_id(doc)["db"]["y"] = by_id(doc)["redis"]["y"]
            write_json(doc, path)
            r = subprocess.run([sys.executable, RENDER, path, "--lint-only"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            r = subprocess.run([sys.executable, RENDER, os.path.join(tmp, "missing.excalidraw")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)


class TestLabelPlacement(unittest.TestCase):
    def test_every_option_puts_the_label_where_excalidraw_will(self):
        from diagram_gen import _label_options, _label_anchor
        routes = [[(0, 0), (300, 0)],
                  [(0, 0), (150, 0), (150, 80), (400, 80)],
                  [(0, 0), (0, 200), (300, 200)],
                  [(0, 0), (120, 0), (120, -90), (260, -90), (260, 40), (500, 40)]]
        for r in routes:
            opts = _label_options(r, 80, 38)
            self.assertGreater(len(opts), 1, r)
            for route, q in opts:
                self.assertAlmostEqual(_label_anchor(route)[0], q[0], places=3)
                self.assertAlmostEqual(_label_anchor(route)[1], q[1], places=3)
                # added points are collinear: the drawn path is unchanged
                pts = [p for p in route if p not in r]
                self.assertTrue(all(any(min(a[0], b[0]) - 1e-6 <= p[0] <= max(a[0], b[0]) + 1e-6
                                        and min(a[1], b[1]) - 1e-6 <= p[1] <= max(a[1], b[1]) + 1e-6
                                        for a, b in zip(r, r[1:])) for p in pts))

    def test_lint_flags_label_on_another_arrow_and_crossing_pair(self):
        def arrow(i, pts, s, t):
            return {"id": i, "type": "arrow", "x": 0, "y": 0, "points": pts,
                    "startBinding": {"elementId": s}, "endBinding": {"elementId": t},
                    "boundElements": [{"id": i + "-l", "type": "text"}]}

        def box(i, x, y):
            return {"id": i, "type": "rectangle", "x": x, "y": y, "width": 100, "height": 100,
                    "boundElements": [{"id": i + "-t", "type": "text"}]}

        def text(i, x, y, c):
            return {"id": i, "type": "text", "x": x, "y": y, "width": 40, "height": 20,
                    "text": i, "containerId": c}
        els = [box("A", 0, 0), box("B", 400, 0), text("A-t", 30, 40, "A"), text("B-t", 430, 40, "B"),
               arrow("e1", [[100, 20], [250, 20], [250, 80], [400, 80]], "A", "B"),
               arrow("e2", [[400, 30], [220, 30], [220, 70], [100, 70]], "B", "A"),
               text("e1-l", 200, 40, "e1"), text("e2-l", 300, 120, "e2")]
        issues = "\n".join(lint({"elements": els}))
        self.assertIn("sits on the line of arrow", issues)
        self.assertIn("cross each other", issues)


class TestLargeDiagrams(unittest.TestCase):
    ECO = os.path.join(ROOT, "examples", "ecommerce-platform.json")

    def gen(self, spec_path, *extra):
        out = os.path.join(tempfile.mkdtemp(), "d")
        r = subprocess.run([sys.executable, GEN, spec_path, "-o", out, *extra],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out + ".mmd", encoding="utf-8") as f:
            mmd = f.read()
        return out, mmd

    def frontmatter(self, mmd):
        return mmd.split("---")[1]

    def test_elk_turns_on_above_twelve_boxes(self):
        _, mmd = self.gen(self.ECO)
        self.assertIn("config:\n  layout: elk", self.frontmatter(mmd))
        _, small = self.gen(ARCH)
        self.assertNotIn("config:", self.frontmatter(small))

    def test_layout_can_be_forced_or_removed(self):
        _, mmd = self.gen(ARCH, "--mermaid-layout", "dagre")
        self.assertIn("layout: dagre", self.frontmatter(mmd))
        _, mmd = self.gen(self.ECO, "--mermaid-layout", "none")
        self.assertNotIn("config:", self.frontmatter(mmd))
        spec = read_json(ARCH)
        spec["mermaid_layout"] = "fast"
        path = os.path.join(tempfile.mkdtemp(), "bad.json")
        with open(path, "w") as f:
            json.dump(spec, f)
        r = subprocess.run([sys.executable, GEN, path, "-o", path[:-5]], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_sibling_boundaries_and_outsiders_stay_apart(self):
        out, _ = self.gen(self.ECO)
        doc = read_json(out + ".excalidraw")
        by = {e["id"]: e for e in doc["elements"]}

        def box(e):
            return e["x"], e["y"], e["x"] + e["width"], e["y"] + e["height"]

        def meet(a, b):
            return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])
        self.assertFalse(meet(box(by["boundary-shop"]), box(by["boundary-data"])))
        for ext in ("stripe", "mail"):
            self.assertFalse(meet(box(by[ext]), box(by["boundary-aws"])), ext)
        self.assertEqual(lint(doc), [])


if __name__ == "__main__":
    unittest.main()
