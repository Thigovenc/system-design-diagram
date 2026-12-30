"""Tests for the eval harness: the grader must pass good output and fail bad output,
and run_evals.py must run end to end with any agent command.

Run: python3 -m unittest discover tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALS = os.path.join(ROOT, "evals")
GEN = os.path.join(ROOT, "system-design-diagram", "scripts", "diagram_gen.py")
ASSETS = os.path.join(ROOT, "system-design-diagram", "assets")
sys.path.insert(0, EVALS)
from grade import run_checks  # noqa: E402


def load_evals():
    with open(os.path.join(EVALS, "evals.json"), encoding="utf-8") as f:
        return {e["id"]: e for e in json.load(f)["evals"]}


def gen(spec_path, out_dir, name="diagram"):
    r = subprocess.run([sys.executable, GEN, spec_path, "-o", os.path.join(out_dir, name)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def failed(results):
    return {r["check"] for r in results if not r["pass"]}


class TestEvalFile(unittest.TestCase):
    def test_structure(self):
        evals = load_evals()
        self.assertGreaterEqual(len(evals), 8)
        langs = {e["lang"] for e in evals.values()}
        self.assertEqual(langs, {"en", "pt-BR"})
        for ev in evals.values():
            with self.subTest(ev=ev["id"]):
                self.assertTrue(ev["query"].strip())
                self.assertGreaterEqual(len(ev["expected_behavior"]), 2)
                self.assertTrue(ev["checks"])
                for rel in ev.get("files", []):
                    self.assertTrue(os.path.exists(os.path.join(EVALS, rel)), rel)


class TestGrader(unittest.TestCase):
    def setUp(self):
        self.evals = load_evals()
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_good_output_passes(self):
        gen(os.path.join(ASSETS, "example-architecture.json"), self.tmp)
        res = run_checks(self.evals["container-orders-en"], self.tmp)
        self.assertEqual(failed(res), set())

    def test_wrong_language_fails_legend(self):
        gen(os.path.join(ASSETS, "example-architecture.pt-BR.json"), self.tmp)
        res = run_checks(self.evals["container-orders-en"], self.tmp)
        self.assertIn("legend", failed(res))

    def test_no_files_fails(self):
        res = run_checks(self.evals["container-orders-en"], self.tmp)
        self.assertTrue({"excalidraw", "mermaid", "valid"} <= failed(res))

    def test_broken_scene_fails_validation(self):
        gen(os.path.join(ASSETS, "example-architecture.json"), self.tmp)
        p = os.path.join(self.tmp, "diagram.excalidraw")
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
        for e in doc["elements"]:
            if e["type"] == "text" and e.get("containerId"):
                e["containerId"] = "missing-box"      # dangling reference
                break
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        self.assertIn("valid", failed(run_checks(self.evals["container-orders-en"], self.tmp)))

    def test_unlabeled_arrows_and_overlap_fail(self):
        gen(os.path.join(ASSETS, "example-architecture.json"), self.tmp)
        p = os.path.join(self.tmp, "diagram.excalidraw")
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
        drop = {e["id"] for e in doc["elements"] if e["id"].endswith("-label")}
        doc["elements"] = [e for e in doc["elements"] if e["id"] not in drop]
        for e in doc["elements"]:
            if e.get("boundElements"):
                e["boundElements"] = [b for b in e["boundElements"] if b["id"] not in drop]
        by = {e["id"]: e for e in doc["elements"]}
        by["db"]["x"], by["db"]["y"] = by["redis"]["x"] + 20, by["redis"]["y"] + 20
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        res = failed(run_checks(self.evals["container-orders-en"], self.tmp))
        self.assertIn("arrows_labeled", res)
        self.assertIn("no_overlap", res)

    def test_context_diagram_with_database_fails(self):
        gen(os.path.join(ASSETS, "example-architecture.json"), self.tmp)
        self.assertIn("no database", failed(run_checks(self.evals["context-c4-en"], self.tmp)))

    def test_nesting_depth(self):
        gen(os.path.join(ROOT, "examples", "deployment-multi-az.json"), self.tmp)
        res = run_checks(self.evals["deployment-multi-az-en"], self.tmp)
        self.assertNotIn("min_boundary_depth", failed(res))
        flat = tempfile.mkdtemp()
        try:
            gen(os.path.join(ASSETS, "example-architecture.json"), flat)   # one boundary only
            self.assertIn("min_boundary_depth",
                          failed(run_checks(self.evals["deployment-multi-az-en"], flat)))
        finally:
            shutil.rmtree(flat, ignore_errors=True)

    def test_emoji_and_mermaid_kind(self):
        with open(os.path.join(self.tmp, "d.mmd"), "w", encoding="utf-8") as f:
            f.write("sequenceDiagram\n  A->>B: hi \U0001F680 GraphQL Postgres Mongo\n")
        res = failed(run_checks(self.evals["figjam-mermaid-en"], self.tmp))
        self.assertIn("no_emoji", res)
        self.assertIn("mermaid_kind", res)

    def test_vague_request_expects_no_files(self):
        self.assertEqual(failed(run_checks(self.evals["vague-request-pt"], self.tmp)), set())
        gen(os.path.join(ASSETS, "example-architecture.json"), self.tmp)
        self.assertIn("max_files", failed(run_checks(self.evals["vague-request-pt"], self.tmp)))


class TestRunner(unittest.TestCase):
    def test_dry_run_lists_plan(self):
        r = subprocess.run([sys.executable, os.path.join(EVALS, "run_evals.py"), "--dry-run",
                            "--models", "haiku", "sonnet"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        n = len(load_evals()) * 2 * 2
        self.assertIn(f"{n} run(s)", r.stdout)

    def test_unknown_eval_is_rejected(self):
        r = subprocess.run([sys.executable, os.path.join(EVALS, "run_evals.py"), "--evals", "nope",
                            "--dry-run"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Unknown eval", r.stderr)

    def test_end_to_end_with_fake_agent(self):
        # The "agent" ignores the prompt and runs the generator, like a perfect run would.
        spec = os.path.join(ASSETS, "example-architecture.json")
        agent = f"{sys.executable} {GEN} {spec} -o orders # {{prompt}} {{model}}"
        with tempfile.TemporaryDirectory() as out:
            r = subprocess.run([sys.executable, os.path.join(EVALS, "run_evals.py"),
                                "--evals", "container-orders-en", "--agent-cmd", agent,
                                "--out", out], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(out, "results.json"), encoding="utf-8") as f:
                results = json.load(f)
            self.assertEqual({x["config"] for x in results}, {"with_skill", "without_skill"})
            for x in results:
                self.assertEqual(x["checks"]["passed"], x["checks"]["total"], x["checks"])
            with open(os.path.join(out, "summary.md"), encoding="utf-8") as f:
                self.assertIn("container-orders-en", f.read())


if __name__ == "__main__":
    unittest.main()
