#!/usr/bin/env python3
"""
grade.py - Deterministic checks on the diagram files an agent produced for one eval.

Usage:
  python3 evals/grade.py --eval container-orders-en --dir path/to/workspace
  python3 evals/grade.py --eval container-orders-en --dir ws --json      # machine-readable

It finds every *.excalidraw and *.mmd under --dir (skipping .claude/ and fixtures/),
runs the checks listed in evals.json for that eval, and prints one line per check.
Exit code: 0 if every check passed, 1 otherwise, 2 on usage errors.

The rubric ("expected_behavior") is not graded here; run_evals.py can hand it to an
LLM judge, or you can review it by hand.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "system-design-diagram", "scripts"))
from diagram_gen import validate  # noqa: E402  (same validator the skill uses)

SKIP_DIRS = {".claude", "fixtures", "node_modules", ".git"}
SHAPES = {"rectangle", "ellipse", "diamond"}
# Type labels each kind may carry, in both supported languages
KIND_LABELS = {
    "database": r"\[(Database|Banco de dados)\b",
    "cache": r"\[Cache\b",
    "queue": r"\[(Queue|Fila)\b",
    "topic": r"\[(Topic|Tópico)\b",
}
LEGEND_WORD = {"en": "Legend", "pt-BR": "Legenda"}
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\U0001F000-\U0001F2FF]")
# A diagram arrow counts as "labeled" when it carries bound text; 90% leaves room for
# an obvious unlabeled connector (e.g. a person → app line) without failing the eval.
LABELED_RATIO = 0.9


def find_outputs(root):
    exc, mmd = [], []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            if f.endswith(".excalidraw"):
                exc.append(p)
            elif f.endswith(".mmd") or f.endswith(".mermaid"):
                mmd.append(p)
    return sorted(exc), sorted(mmd)


def load_scene(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as ex:
        return {"_error": str(ex), "elements": []}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def live(els):
    return [e for e in els if not e.get("isDeleted")]


def bound_text(el, by):
    for b in el.get("boundElements") or []:
        t = by.get(b["id"])
        if b.get("type") == "text" and t and t.get("type") == "text":
            return t.get("text", "")
    return None


def node_shapes(els):
    """Shapes that hold a label: the diagram's nodes (legend swatches have no bound text)."""
    by = {e["id"]: e for e in els}
    return [e for e in els if e["type"] in SHAPES and bound_text(e, by) is not None
            and not str(e["id"]).startswith("legend")]


def boundaries(els):
    """Large dashed rectangles without a bound label: groupings."""
    by = {e["id"]: e for e in els}
    return [e for e in els if e["type"] == "rectangle" and e.get("strokeStyle") == "dashed"
            and bound_text(e, by) is None and e["width"] > 300 and e["height"] > 150]


def contains(a, b, pad=1):
    return (a["x"] - pad <= b["x"] and a["y"] - pad <= b["y"]
            and b["x"] + b["width"] <= a["x"] + a["width"] + pad
            and b["y"] + b["height"] <= a["y"] + a["height"] + pad)


def nests(a, b):
    """a sits inside a clearly bigger b (component in container), not on top of a twin"""
    return contains(b, a) and b["width"] * b["height"] > 1.5 * a["width"] * a["height"]


def overlaps(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])


def mermaid_kind(src):
    lines = [l.strip() for l in src.splitlines()]
    if lines and lines[0] == "---":                      # skip YAML frontmatter
        try:
            lines = lines[lines.index("---", 1) + 1:]
        except ValueError:
            pass
    for l in lines:
        if l and not l.startswith("%%"):
            return l.split()[0]
    return ""


def run_checks(spec, root):
    checks = spec.get("checks", {})
    exc_files, mmd_files = find_outputs(root)
    if checks.get("file"):        # update evals grade the file that was edited in place
        exc_files = [p for p in exc_files if os.path.basename(p) == checks["file"]]
    scenes = [load_scene(p) for p in exc_files]
    els = [e for s in scenes for e in live(s.get("elements", []))]
    by = {e["id"]: e for e in els}
    texts = [e.get("text", "") for e in els if e["type"] == "text"]
    mmd = "\n".join(read(p) for p in mmd_files)
    corpus = "\n".join(texts) + "\n" + mmd
    nodes = node_shapes(els)
    results = []

    def add(name, ok, detail=""):
        results.append({"check": name, "pass": bool(ok), "detail": detail})

    if "max_files" in checks:
        n = len(exc_files) + len(mmd_files)
        add("max_files", n <= checks["max_files"], f"{n} diagram file(s)")
    if checks.get("excalidraw"):
        add("excalidraw", exc_files, f"{len(exc_files)} file(s)")
    if checks.get("mermaid"):
        add("mermaid", mmd_files, f"{len(mmd_files)} file(s)")
    if checks.get("valid"):
        errs = []
        for p, s in zip(exc_files, scenes):
            errs += [f"{os.path.basename(p)}: {e}" for e in
                     ([s["_error"]] if "_error" in s else validate(s))]
        add("valid", exc_files and not errs, "; ".join(errs[:3]) or "no errors")
    if "title_matches" in checks:
        big = [e.get("text", "") for e in els if e["type"] == "text"
               and (e.get("id") == "title" or e.get("fontSize", 0) >= 24)]
        cands = big or texts[:3]
        ok = any(re.search(checks["title_matches"], t) for t in cands)
        add("title_matches", ok, (cands[0][:60] if cands else "no title text"))
    if "legend" in checks:
        word = LEGEND_WORD[checks["legend"]]
        add("legend", any(t.strip() == word for t in texts), f"looked for '{word}'")
    for pat in checks.get("must_mention", []):
        add(f"mentions {pat}", re.search(pat, corpus), "")
    if "min_nodes" in checks:
        add("min_nodes", len(nodes) >= checks["min_nodes"],
            f"{len(nodes)} labeled node(s), need {checks['min_nodes']}")
    if checks.get("arrows_labeled"):
        conn = [e for e in els if e["type"] == "arrow" and e.get("startBinding")
                and e.get("endBinding")]
        lab = [e for e in conn if bound_text(e, by)]
        ratio = len(lab) / len(conn) if conn else 0
        add("arrows_labeled", conn and ratio >= LABELED_RATIO,
            f"{len(lab)}/{len(conn)} connected arrows labeled")
    if checks.get("async_arrow"):
        dashed = any(e["type"] == "arrow" and e.get("strokeStyle") == "dashed"
                     and (e.get("startBinding") or e.get("endBinding")) for e in els)
        add("async_arrow", dashed or "-.->" in mmd or "-)" in mmd,
            "dashed arrow in Excalidraw or async edge in Mermaid")
    if checks.get("external_node"):
        ext = [n for n in nodes if n.get("strokeStyle") == "dashed"
               or re.search(r"(?i)external|externo", bound_text(n, by) or "")]
        add("external_node", ext, f"{len(ext)} external node(s)")
    if checks.get("no_overlap"):
        bad = []
        for i, a in enumerate(nodes):
            for b in nodes[i + 1:]:
                if overlaps(a, b) and not nests(a, b) and not nests(b, a):
                    bad.append(f"{a['id']}×{b['id']}")
        add("no_overlap", not bad, ", ".join(bad[:4]) or "none")
    if checks.get("text_fits"):
        bad = []
        for e in els:
            c = by.get(e.get("containerId"))
            if e["type"] == "text" and c and c["type"] in SHAPES:
                if e["width"] > c["width"] + 2 or e["height"] > c["height"] + 2:
                    bad.append(c["id"])
        add("text_fits", not bad, ", ".join(bad[:4]) or "all text inside its box")
    if "mermaid_kind" in checks:
        kinds = [mermaid_kind(read(p)) for p in mmd_files]
        want = checks["mermaid_kind"]
        add("mermaid_kind", any(k.startswith(want) or (want == "flowchart" and k == "graph")
                                for k in kinds), f"found {kinds or 'no Mermaid'}")
    if "fragment" in checks:
        f = checks["fragment"]
        ok = any(t.startswith(f) for t in texts) or re.search(rf"(?m)^\s*{f}\b", mmd)
        add(f"fragment {f}", ok, "")
    if "min_boundary_depth" in checks:
        bs = boundaries(els)
        depth = {}

        def d(b):
            if b["id"] not in depth:
                parents = [p for p in bs if p is not b and contains(p, b)
                           and (p["width"] * p["height"] > b["width"] * b["height"])]
                depth[b["id"]] = 1 + max([d(p) for p in parents] or [0])
            return depth[b["id"]]
        best = max([d(b) for b in bs] or [0])
        add("min_boundary_depth", best >= checks["min_boundary_depth"],
            f"deepest nesting: {best} boundary level(s), need {checks['min_boundary_depth']}")
    if "keeps_positions_of" in checks:
        ref = load_scene(os.path.join(HERE, checks["keeps_positions_of"]))
        ref_els = live(ref.get("elements", []))
        ref_by = {e["id"]: e for e in ref_els}

        def first_lines(nodes_, lookup):
            out = {}
            for n in nodes_:
                t = bound_text(n, lookup)
                if t:
                    out[t.splitlines()[0].strip()] = n
            return out
        before = first_lines(node_shapes(ref_els), ref_by)
        after = first_lines(nodes, by)
        common = [k for k in before if k in after]
        moved = [k for k in common if abs(before[k]["x"] - after[k]["x"]) > 2
                 or abs(before[k]["y"] - after[k]["y"]) > 2]
        add("keeps_positions", common and not moved,
            f"{len(common) - len(moved)}/{len(common)} existing boxes kept their position"
            + (f"; moved: {', '.join(moved[:4])}" if moved else ""))
    for txt in checks.get("keeps_text", []):
        add(f"keeps '{txt[:30]}'", any(txt in t for t in texts), "")
    for pat in checks.get("absent", []):
        add(f"absent {pat}", not re.search(pat, "\n".join(texts)), "")
    for k in checks.get("forbid_kinds", []):
        add(f"no {k}", not re.search(KIND_LABELS[k], corpus), "")
    if checks.get("no_emoji"):
        add("no_emoji", not EMOJI.search(mmd), "")
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eval", required=True, help="eval id from evals.json")
    ap.add_argument("--dir", required=True, help="workspace the agent wrote into")
    ap.add_argument("--evals-file", default=os.path.join(HERE, "evals.json"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    with open(a.evals_file, encoding="utf-8") as f:
        evals = {e["id"]: e for e in json.load(f)["evals"]}
    if a.eval not in evals:
        print(f"Unknown eval {a.eval!r}. Available: {', '.join(evals)}", file=sys.stderr)
        sys.exit(2)
    if not os.path.isdir(a.dir):
        print(f"Not a directory: {a.dir}", file=sys.stderr)
        sys.exit(2)
    res = run_checks(evals[a.eval], a.dir)
    passed = sum(r["pass"] for r in res)
    if a.json:
        print(json.dumps({"eval": a.eval, "passed": passed, "total": len(res),
                          "results": res}, ensure_ascii=False, indent=2))
    else:
        for r in res:
            print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['check']:<28} {r['detail']}")
        print(f"\n{a.eval}: {passed}/{len(res)} checks passed")
    sys.exit(0 if passed == len(res) else 1)


if __name__ == "__main__":
    main()
