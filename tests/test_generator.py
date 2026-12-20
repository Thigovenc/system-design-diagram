"""Testes do gerador: roda em todas as specs de exemplo e valida a saída.

Uso: python3 -m unittest discover tests
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "system-design-diagram", "scripts", "diagram_gen.py")
SPECS = sorted(glob.glob(os.path.join(ROOT, "system-design-diagram", "assets", "example-*.json"))
               + glob.glob(os.path.join(ROOT, "examples", "*.json")))


class TestGenerator(unittest.TestCase):
    def test_specs_generate_valid_files(self):
        self.assertTrue(SPECS, "nenhuma spec encontrada")
        with tempfile.TemporaryDirectory() as tmp:
            for spec in SPECS:
                with self.subTest(spec=os.path.basename(spec)):
                    out = os.path.join(tmp, os.path.basename(spec)[:-5])
                    r = subprocess.run([sys.executable, GEN, spec, "-o", out],
                                       capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    doc = json.load(open(out + ".excalidraw", encoding="utf-8"))
                    self.assertEqual(doc["type"], "excalidraw")
                    self.assertTrue(doc["elements"])
                    r = subprocess.run([sys.executable, GEN, "--validate", out + ".excalidraw"],
                                       capture_output=True, text=True)
                    self.assertEqual(r.stdout.strip(), "OK", r.stdout)
                    mmd = open(out + ".mmd", encoding="utf-8").read()
                    self.assertTrue(mmd.startswith("---\ntitle: \""), "título do Mermaid precisa estar entre aspas")

    def test_unknown_node_in_edge_fails(self):
        spec = {"title": "x", "nodes": [{"id": "a", "label": "A"}],
                "edges": [{"from": "a", "to": "b"}]}
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "bad.json")
            json.dump(spec, open(p, "w"))
            r = subprocess.run([sys.executable, GEN, p, "-o", os.path.join(tmp, "bad")],
                               capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
