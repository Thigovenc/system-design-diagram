"""Tests for the optional icon outputs: Mermaid architecture diagram (--icons) and icons
from an Excalidraw library (--library).

Run: python3 -m unittest discover tests
"""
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
IMPORT = os.path.join(SKILL, "scripts", "import_spec.py")
ICONS = os.path.join(SKILL, "assets", "icons.json")
ECO = os.path.join(ROOT, "examples", "ecommerce-platform.json")
US = os.path.join(ROOT, "examples", "url-shortener.json")
SEQ = os.path.join(SKILL, "assets", "example-sequence.json")
TF = os.path.join(ROOT, "evals", "fixtures", "terraform", "show.json")
LIB = os.path.join(ROOT, "tests", "fixtures", "mini.excalidrawlib")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
from render_png import lint  # noqa: E402

BUILTIN = {"cloud", "database", "disk", "internet", "server"}


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


def services(mmd):
    return dict(re.findall(r"^\s*service (\S+?)\(([^)]+)\)", mmd, re.M))


class MermaidIconsTest(unittest.TestCase):
    def gen(self, spec, *extra):
        out = os.path.join(tempfile.mkdtemp(), "d")
        r = run(GEN, spec, "-o", out, *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out, r

    def test_mapping_file_is_well_formed(self):
        with open(ICONS, encoding="utf-8") as f:
            d = json.load(f)
        for rx, icon in d["rules"] + d["groups"]:
            re.compile(rx)
            self.assertRegex(icon, r"^logos:[a-z0-9-]+$")
        self.assertTrue(set(d["kinds"].values()) <= BUILTIN)

    def test_logos_icons_from_tech(self):
        out, _ = self.gen(ECO, "--icons", "logos")
        with open(out + ".arch.mmd", encoding="utf-8") as f:
            mmd = f.read()
        self.assertTrue(os.path.exists(out + ".mmd"))           # the flowchart stays
        self.assertIn("architecture-beta", mmd)
        s = services(mmd)
        self.assertEqual(s["catdb"], "logos:postgresql")
        self.assertEqual(s["bus"], "logos:kafka-icon")
        self.assertEqual(s["stripe"], "logos:stripe")
        self.assertEqual(s["buyer"], "internet")                  # no rule -> built-in by kind
        self.assertIn("group g_aws(logos:aws)", mmd)
        self.assertIn("group g_shop(cloud)[Shop] in g_aws", mmd)

    def test_sides_follow_placement(self):
        out, _ = self.gen(ECO, "--only", "icons")
        with open(out + ".arch.mmd", encoding="utf-8") as f:
            mmd = f.read()
        edges = re.findall(r"^\s*(\S+):([LRTB]) .*?([LRTB]):(\S+)$", mmd, re.M)
        self.assertTrue(edges)
        # a box above or below the gateway must not get R--L (that forces one row)
        diag = [e for e in edges if e[0] == "gw" and e[3] in ("catalog", "cart")]
        self.assertTrue(diag and all(e[2] in "TB" for e in diag), diag)

    def test_topology_only(self):
        out, _ = self.gen(US, "--only", "icons")
        with open(out + ".arch.mmd", encoding="utf-8") as f:
            mmd = f.read()
        self.assertNotIn("302", mmd)                              # response arrow dropped
        self.assertNotIn("[HTTP", mmd)                            # verb-only labels
        pairs = re.findall(r"^\s*(\S+):[LRTB] .*?[LRTB]:(\S+)$", mmd, re.M)
        self.assertEqual(len(pairs), len({frozenset(p) for p in pairs}))

    def test_builtin_mode_and_errors(self):
        out, _ = self.gen(ECO, "--only", "icons", "--icons", "builtin")
        with open(out + ".arch.mmd", encoding="utf-8") as f:
            mmd = f.read()
        self.assertTrue(set(services(mmd).values()) <= BUILTIN)
        self.assertNotIn("logos:", mmd)
        _, r = self.gen(SEQ, "--icons", "logos")
        self.assertIn("architecture diagrams only", r.stderr)
        _, r = self.gen(ECO, "--only", "icons")
        self.assertIn("Mermaid 13", r.stderr)                    # >10 boxes: layout note


class LibraryIconsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.spec = os.path.join(cls.tmp, "tf.json")
        assert run(IMPORT, TF, "-o", cls.spec).returncode == 0

    def build(self, spec, *extra):
        out = os.path.join(self.tmp, f"d{len(os.listdir(self.tmp))}")
        r = run(GEN, spec, "-o", out, "--only", "excalidraw", "--library", LIB, *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.last = out + ".excalidraw"
        with open(self.last, encoding="utf-8") as f:
            return json.load(f), r

    def icons_by_node(self, doc):
        got = {}
        for e in doc["elements"]:
            if "-icon-" in e["id"]:
                got.setdefault(e["id"].split("-icon-")[0], set()).add(e["customData"]["icon"])
        return got

    def test_tech_picks_the_item(self):
        doc, r = self.build(self.spec)
        with open(self.spec, encoding="utf-8") as f:
            nodes = {n["id"]: n for n in json.load(f)["nodes"]}
        got = self.icons_by_node(doc)
        for nid, names in got.items():
            self.assertEqual(len(names), 1)
            name = next(iter(names))
            self.assertIn(name.lower(), nodes[nid]["tech"].lower())
            self.assertNotEqual(name, "Service")                 # generic names never match
        self.assertEqual({next(iter(v)) for v in got.values()}, {"Lambda", "S3", "SQS", "Aurora"})
        self.assertIn("Library icons:", r.stderr)

    def test_icon_is_grouped_marked_and_lint_clean(self):
        doc, _ = self.build(self.spec)
        by = {e["id"]: e for e in doc["elements"]}
        icons = [e for e in doc["elements"] if "-icon-" in e["id"]]
        self.assertTrue(icons)
        for e in icons:
            owner = by[e["id"].split("-icon-")[0]]
            self.assertTrue(e["customData"]["sdd"])
            self.assertEqual(e["groupIds"], owner["groupIds"])
            self.assertTrue(owner["x"] <= e["x"] and e["x"] + e["width"] <= owner["x"] + owner["width"] + 0.5)
            self.assertLessEqual(e["width"], 48.5)
        self.assertFalse([e for e in icons if e["type"] == "text"])  # caption removed
        self.assertEqual(lint(doc), [])
        self.assertEqual(run(GEN, "--validate", self.last).returncode, 0)

    def test_explicit_icon_and_opt_out(self):
        with open(self.spec, encoding="utf-8") as f:
            spec = json.load(f)
        api = next(n for n in spec["nodes"] if "ECS" in n.get("tech", ""))
        api["icon"] = "Lambda"
        fn = next(n for n in spec["nodes"] if "Lambda" in n.get("tech", ""))
        fn["icon"] = False
        p = os.path.join(self.tmp, "explicit.json")
        with open(p, "w") as f:
            json.dump(spec, f)
        got = self.icons_by_node(self.build(p)[0])
        self.assertEqual(got.get(api["id"]), {"Lambda"})
        self.assertNotIn(fn["id"], got)


@unittest.skipUnless(__import__("shutil").which("node"), "node not installed")
class FlattenGradientsTest(unittest.TestCase):
    def test_gradients_become_their_average_colour(self):
        js = os.path.join(SKILL, "assets", "flatten-icon-gradients.mjs")
        body = ('<defs><linearGradient id="a" x1="0"><stop offset="0" stop-color="#C8511B"/>'
                '<stop offset="1" stop-color="#FF9900"/></linearGradient>'
                '<linearGradient id="b" href="#a"/></defs>'
                '<path fill="url(#a)" d="M0 0h10v10z"/><path fill="url(#b)" d="M1 1z"/>'
                '<path fill="#123456" d="M2 2z"/>')
        code = (f"import {{ flattenGradients }} from {json.dumps(js)};"
                f"const p = flattenGradients({{prefix:'t', icons:{{x:{{body:{json.dumps(body)}}}}}}});"
                "console.log(p.icons.x.body);")
        r = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        self.assertNotIn("url(", out)
        self.assertNotIn("Gradient", out)
        self.assertEqual(out.count('fill="#e4750e"'), 2)       # own stops and borrowed ones
        self.assertIn('fill="#123456"', out)                    # solid paints untouched


if __name__ == "__main__":
    unittest.main()
