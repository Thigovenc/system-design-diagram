"""Generator tests: run every example spec and check the output.

Run: python3 -m unittest discover tests
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "system-design-diagram", "scripts", "diagram_gen.py")
SPECS = sorted(glob.glob(os.path.join(ROOT, "system-design-diagram", "assets", "example-*.json"))
               + glob.glob(os.path.join(ROOT, "examples", "*.json")))


def read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_text(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write_json(obj, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def run(*args):
    return subprocess.run([sys.executable, GEN, *args], capture_output=True, text=True)


def generate(spec, tmp, *extra):
    p = os.path.join(tmp, "spec.json")
    write_json(spec, p)
    out = os.path.join(tmp, "out")
    r = run(p, "-o", out, *extra)
    if r.returncode:
        raise AssertionError(r.stderr)
    doc = read_json(out + ".excalidraw")
    return doc, read_text(out + ".mmd")


def texts(doc):
    return [e["text"] for e in doc["elements"] if e["type"] == "text"]


def overlaps(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])


ARCH = {
    "title": "Container diagram: Test",
    "nodes": [
        {"id": "u", "label": "User", "kind": "person"},
        {"id": "api", "label": "API", "kind": "service", "tech": "Go",
         "desc": "A fairly long description that has to wrap inside the box"},
        {"id": "db", "label": "DB", "kind": "database", "tech": "PostgreSQL"},
        {"id": "q", "label": "events", "kind": "topic", "tech": "Kafka"},
    ],
    "edges": [
        {"from": "u", "to": "api", "label": "POST /things", "protocol": "HTTPS"},
        {"from": "api", "to": "db", "label": "Writes", "protocol": "SQL"},
        {"from": "api", "to": "q", "label": "Publishes ThingCreated", "style": "async"},
    ],
}


class TestExamples(unittest.TestCase):
    def test_every_example_generates_valid_files(self):
        self.assertTrue(SPECS, "no specs found")
        with tempfile.TemporaryDirectory() as tmp:
            for spec in SPECS:
                with self.subTest(spec=os.path.basename(spec)):
                    out = os.path.join(tmp, os.path.basename(spec)[:-5])
                    r = run(spec, "-o", out)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    doc = read_json(out + ".excalidraw")
                    self.assertEqual(doc["type"], "excalidraw")
                    r = run("--validate", out + ".excalidraw")
                    self.assertEqual(r.stdout.strip(), "OK", r.stdout)
                    mmd = read_text(out + ".mmd")
                    self.assertTrue(mmd.startswith('---\ntitle: "'),
                                    "Mermaid title must be quoted")


class TestArchitecture(unittest.TestCase):
    def test_language_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = generate(ARCH, tmp)
            self.assertIn("Legend", texts(doc))
            self.assertTrue(any("[Database: PostgreSQL]" in t for t in texts(doc)))
            doc, _ = generate(dict(ARCH, lang="pt-BR"), tmp)
            self.assertIn("Legenda", texts(doc))
            self.assertTrue(any("[Banco de dados: PostgreSQL]" in t for t in texts(doc)))
            doc, _ = generate(ARCH, tmp, "--lang", "pt")
            self.assertIn("Legenda", texts(doc))

    def test_text_fits_in_boxes(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = generate(ARCH, tmp)
            by = {e["id"]: e for e in doc["elements"]}
            for e in doc["elements"]:
                c = by.get(e.get("containerId"))
                if e["type"] == "text" and c and c["type"] != "arrow":
                    self.assertLessEqual(e["width"], c["width"], e["text"])
                    self.assertLessEqual(e["height"], c["height"], e["text"])

    def test_nodes_do_not_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            for spec in [ARCH] + [read_json(s) for s in SPECS]:
                if spec.get("type") == "sequence":
                    continue
                doc, _ = generate(spec, tmp)
                ids = {n["id"] for n in spec["nodes"]}
                boxes = [e for e in doc["elements"] if e["id"] in ids]
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        self.assertFalse(overlaps(a, b), f"{a['id']} overlaps {b['id']}")

    def test_fan_out_uses_distinct_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = generate(ARCH, tmp)
            starts = [(round(e["x"]), round(e["y"])) for e in doc["elements"]
                      if e["type"] == "arrow" and (e.get("startBinding") or {}).get(
                          "elementId") == "api"]
            self.assertEqual(len(starts), len(set(starts)))

    def test_nested_boundaries_contain_children(self):
        spec = dict(ARCH, boundaries=[
            {"id": "region", "label": "Region"},
            {"id": "vpc", "label": "VPC", "parent": "region"}])
        spec["nodes"] = [dict(n, boundary="vpc") if n["id"] in ("api", "db") else n
                         for n in ARCH["nodes"]]
        spec["nodes"][3]["boundary"] = "region"
        with tempfile.TemporaryDirectory() as tmp:
            doc, mmd = generate(spec, tmp)
            by = {e["id"]: e for e in doc["elements"]}
            outer, inner = by["boundary-region"], by["boundary-vpc"]
            self.assertLess(outer["x"], inner["x"])
            self.assertGreater(outer["x"] + outer["width"], inner["x"] + inner["width"])
            for nid in ("api", "db"):
                n = by[nid]
                self.assertTrue(inner["x"] < n["x"] and n["x"] + n["width"] < inner["x"] + inner["width"])
            self.assertLess(doc["elements"].index(outer), doc["elements"].index(inner))
            self.assertRegex(mmd, r"subgraph b_region.*\n\s+.*\n?.*subgraph b_vpc")

    def test_unknown_node_in_edge_fails(self):
        spec = {"title": "x", "nodes": [{"id": "a", "label": "A"}],
                "edges": [{"from": "a", "to": "b"}]}
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "bad.json")
            write_json(spec, p)
            r = run(p, "-o", os.path.join(tmp, "bad"))
            self.assertNotEqual(r.returncode, 0)


SEQ = {
    "type": "sequence", "title": "Sequence: test",
    "participants": [{"id": "c", "label": "Client"}, {"id": "s", "label": "Service"},
                     {"id": "d", "label": "DB", "kind": "database"}],
    "messages": [
        {"from": "c", "to": "s", "label": "request"},
        {"from": "s", "to": "d", "label": "query"},
        {"from": "d", "to": "s", "label": "rows", "style": "return"},
        {"fragment": "alt", "label": "found", "messages": [
            {"from": "s", "to": "c", "label": "200", "style": "return"}],
         "else": [{"label": "missing", "messages": [
             {"from": "s", "to": "c", "label": "404", "style": "return"}]}]},
        {"fragment": "loop", "label": "every 5s", "messages": [
            {"from": "c", "to": "c", "label": "poll"}]},
    ],
}


class TestSequence(unittest.TestCase):
    def test_fragments_and_activations(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, mmd = generate(SEQ, tmp)
            ts = texts(doc)
            self.assertIn("alt [found]", ts)
            self.assertIn("else [missing]", ts)
            self.assertIn("loop [every 5s]", ts)
            acts = [e for e in doc["elements"] if e["id"].startswith("act-")]
            self.assertEqual(len(acts), 2)            # service and DB
            self.assertIn("alt found", mmd)
            self.assertIn("else missing", mmd)
            self.assertEqual(mmd.count("->>+"), mmd.count("-->>-"))

    def test_every_message_has_a_visible_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = generate(SEQ, tmp)
            arrows = [e for e in doc["elements"] if e["id"].startswith("msg-")
                      and e["type"] == "arrow"]
            self.assertEqual(len(arrows), 6)
            for a in arrows:
                self.assertTrue(a["width"] > 0 or len(a["points"]) > 2, a["id"])
                self.assertFalse(a.get("boundElements"), "labels sit above the line")

    def test_bad_fragment_fails(self):
        spec = dict(SEQ, messages=[{"fragment": "maybe", "messages": []}])
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "bad.json")
            write_json(spec, p)
            r = run(p, "-o", os.path.join(tmp, "bad"))
            self.assertEqual(r.returncode, 2)
            self.assertIn("Unknown fragment", r.stderr)


if __name__ == "__main__":
    unittest.main()
