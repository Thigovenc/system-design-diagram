"""Layout on specs nobody hand-tuned: random architectures from tests/random_specs.py.

Every seed must generate a valid file without crashing, and most must come out with no
layout problems at all. The bar is a share, not every seed: dense random wiring has cases
the layout can't untangle, and those show up as lint warnings, which is the lint's job.
Raise RANDOM_SEEDS to check more, e.g. RANDOM_SEEDS=300 python3 -m unittest tests.test_random_layouts

Run: python3 -m unittest discover tests
"""
import contextlib
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "system-design-diagram", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import random_specs  # noqa: E402

SEEDS = int(os.environ.get("RANDOM_SEEDS", "60"))
MIN_CLEAN = 0.85          # measured: about 92% on seeds 0-99 and 1000-1099


class RandomLayoutsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for seed in range(SEEDS):
            with contextlib.redirect_stderr(io.StringIO()):
                cls.results[seed] = random_specs.check(seed)

    def test_never_crashes_or_writes_an_invalid_file(self):
        broken = {s: p for s, p in self.results.items()
                  if any(x.startswith(("crash:", "invalid:")) for x in p)}
        self.assertEqual(broken, {})

    def test_most_diagrams_have_no_layout_problems(self):
        clean = sum(1 for p in self.results.values() if not p)
        detail = "\n".join(f"seed {s}: {p[0][:120]}" for s, p in self.results.items() if p)
        self.assertGreaterEqual(clean / SEEDS, MIN_CLEAN,
                                f"{clean}/{SEEDS} clean. Problems:\n{detail}")

    def test_arrows_never_run_on_top_of_each_other(self):
        stacked = {s: [x for x in p if "run on top of each other" in x]
                   for s, p in self.results.items()}
        self.assertEqual({s: p for s, p in stacked.items() if p}, {})


if __name__ == "__main__":
    unittest.main()
