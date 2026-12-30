"""Tests for import_spec.py: docker-compose, Kubernetes and Terraform importers.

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
SCRIPTS = os.path.join(ROOT, "system-design-diagram", "scripts")
IMPORT = os.path.join(SCRIPTS, "import_spec.py")
GEN = os.path.join(SCRIPTS, "diagram_gen.py")
FIX = os.path.join(ROOT, "evals", "fixtures")
COMPOSE = os.path.join(FIX, "docker-compose.yml")
K8S = os.path.join(FIX, "k8s", "shop.yaml")
TF = os.path.join(FIX, "terraform", "show.json")
sys.path.insert(0, SCRIPTS)
from render_png import lint  # noqa: E402

# Values planted in the fixtures that must never reach a spec or a diagram
SECRETS = ["s3cret", "hunter2", "do-not-print", "SG.", "guest:guest"]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


class ImporterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.specs, cls.out = {}, {}
        for name, path in (("compose", COMPOSE), ("k8s", K8S), ("terraform", TF)):
            spec = os.path.join(cls.tmp, name + ".json")
            r = run(IMPORT, path, "-o", spec)
            assert r.returncode == 0, r.stderr
            cls.out[name] = r.stdout + r.stderr
            with open(spec, encoding="utf-8") as f:
                cls.specs[name] = json.load(f)

    def nodes(self, name):
        return {n["id"]: n for n in self.specs[name]["nodes"]}

    def by_label(self, name):
        return {n["label"]: n for n in self.specs[name]["nodes"]}

    def edge(self, name, a, b):
        ids = {n["label"]: n["id"] for n in self.specs[name]["nodes"]}
        a, b = ids.get(a, a), ids.get(b, b)
        for e in self.specs[name]["edges"]:
            if e["from"] == a and e["to"] == b:
                return e
        self.fail(f"{name}: no edge {a} -> {b} in {self.specs[name]['edges']}")

    # --- compose ------------------------------------------------------------
    def test_compose_kinds(self):
        n = self.nodes("compose")
        expect = {"web": "client", "api": "service", "indexer": "worker", "db": "database",
                  "cache": "cache", "broker": "queue", "search": "search", "users": "person"}
        self.assertEqual({k: n[k]["kind"] for k in expect}, expect)

    def test_compose_edges_and_protocols(self):
        self.assertEqual(self.edge("compose", "api", "db")["protocol"], "PostgreSQL")
        self.assertEqual(self.edge("compose", "api", "cache")["protocol"], "Redis")
        e = self.edge("compose", "indexer", "broker")
        self.assertEqual((e["protocol"], e.get("style")), ("AMQP", "async"))
        self.assertEqual(e["label"], "Consumes from")
        self.edge("compose", "users", "web")

    def test_assumptions_listed(self):
        self.assertIn("ASSUMPTIONS", self.out["compose"])
        self.assertTrue(self.specs["compose"].get("_assumptions"))

    # --- kubernetes ---------------------------------------------------------
    def test_k8s_nodes_and_namespaces(self):
        n = self.by_label("k8s")
        for nid in ("frontend", "api", "order-worker", "postgres", "rabbitmq", "redis"):
            self.assertIn(nid, n)
        self.assertEqual(n["postgres"]["kind"], "database")
        self.assertEqual(n["rabbitmq"]["kind"], "queue")
        b = {x["id"]: x for x in self.specs["k8s"]["boundaries"]}
        self.assertEqual(len(b), 3)                       # cluster + 2 namespaces
        self.assertTrue(any(x.get("parent") for x in b.values()))
        self.assertEqual(sum(1 for x in n.values() if x["kind"] == "gateway"), 1)

    def test_k8s_secret_refs_inferred_by_name(self):
        e = self.edge("k8s", "order-worker", "rabbitmq")
        self.assertEqual(e.get("style"), "async")
        self.edge("k8s", "order-worker", "postgres")

    # --- terraform ----------------------------------------------------------
    def test_terraform_resources(self):
        n = self.nodes("terraform")
        kinds = sorted(x["kind"] for x in n.values())
        for k in ("database", "cache", "queue", "storage"):
            self.assertIn(k, kinds)
        techs = " ".join(x.get("tech", "") for x in n.values())
        for t in ("CloudFront", "Aurora", "ElastiCache", "SQS", "Lambda"):
            self.assertIn(t, techs)
        self.assertNotIn("IAM", techs)
        self.assertIn("aws_iam_role", self.out["terraform"])   # reported as not drawn

    def test_terraform_lambda_consumes_queue(self):
        n = self.nodes("terraform")
        fn = next(k for k, v in n.items() if "Lambda" in v.get("tech", ""))
        q = next(k for k, v in n.items() if v["kind"] == "queue")
        e = self.edge("terraform", fn, q)
        self.assertEqual((e["label"], e.get("style")), ("Consumes from", "async"))

    def test_terraform_region_and_vpc(self):
        b = self.specs["terraform"]["boundaries"]
        self.assertEqual(len(b), 2)
        self.assertTrue(any(x.get("parent") for x in b))

    # --- all importers ------------------------------------------------------
    def test_no_secrets_or_emails(self):
        for name, spec in self.specs.items():
            text = json.dumps(spec)
            for s in SECRETS:
                self.assertNotIn(s, text, f"{name} leaked {s!r}")
                self.assertNotIn(s, self.out[name], f"{name} printed {s!r}")
            self.assertIsNone(EMAIL.search(text), f"{name} leaked an e-mail")

    def test_generated_diagrams_are_valid_and_lint_clean(self):
        for name in self.specs:
            base = os.path.join(self.tmp, name + "-diagram")
            r = run(GEN, os.path.join(self.tmp, name + ".json"), "-o", base)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stdout}{r.stderr}")
            r = run(GEN, "--validate", base + ".excalidraw")
            self.assertEqual(r.returncode, 0, f"{name}: {r.stdout}{r.stderr}")
            with open(base + ".excalidraw", encoding="utf-8") as f:
                problems = lint(json.load(f))
            self.assertEqual(problems, [], f"{name}: {problems}")

    def test_pt_br_labels(self):
        spec = os.path.join(self.tmp, "compose-pt.json")
        self.assertEqual(run(IMPORT, COMPOSE, "-o", spec, "--lang", "pt-BR").returncode, 0)
        with open(spec, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["lang"], "pt-BR")
        labels = {e["label"] for e in d["edges"]}
        self.assertIn("Lê/grava", labels)

    def test_hcl_gives_instructions(self):
        tf = os.path.join(self.tmp, "main.tf")
        with open(tf, "w") as f:
            f.write('resource "aws_s3_bucket" "b" {}\n')
        r = run(IMPORT, tf)
        self.assertEqual(r.returncode, 2)
        self.assertIn("terraform show -json", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
