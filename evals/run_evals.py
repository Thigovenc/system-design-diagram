#!/usr/bin/env python3
"""
run_evals.py - Run the skill's evals with and without the skill, on one or more models.

For every (eval, config, model, run) it:
  1. creates a fresh workspace and copies the eval's fixture files into it;
  2. for the "with_skill" config, installs the skill at <workspace>/.claude/skills/;
  3. runs the agent command in that workspace and saves its reply;
  4. grades the files the agent wrote (grade.py) and, with --judge, asks a model to
     grade the rubric ("expected_behavior") from the reply and the files.

Results go to <out>/results.json and a comparison table to <out>/summary.md.

Examples:
  python3 evals/run_evals.py                                  # every eval, both configs
  python3 evals/run_evals.py --evals container-orders-en sequence-login-en
  python3 evals/run_evals.py --models haiku sonnet opus --runs 3 --judge
  python3 evals/run_evals.py --dry-run                        # print what would run

The default agent is Claude Code in headless mode (`claude -p`). Any other agent works
with --agent-cmd, a template with {prompt} and {model} placeholders, run inside the
workspace (e.g. --agent-cmd 'codex exec {prompt}').
"""
import argparse
import datetime
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL_DIR = os.path.join(ROOT, "system-design-diagram")
sys.path.insert(0, HERE)
from grade import run_checks, find_outputs  # noqa: E402

# Claude Code headless: print mode, JSON envelope, only the tools a diagram task needs.
DEFAULT_AGENT = ("claude -p {prompt} --model {model} --output-format json "
                 "--allowedTools Bash,Read,Write,Edit,Glob,Grep")
# Ten minutes covers a multi-step diagram task (write spec, run generator, render, fix);
# a run that takes longer is stuck, so it's recorded as a failure instead of hanging CI.
DEFAULT_TIMEOUT = 600
CONFIGS = ("with_skill", "without_skill")

JUDGE_PROMPT = """You are grading an AI assistant's answer against a rubric.
Task the user gave:
<task>{query}</task>

Assistant's final reply:
<reply>{reply}</reply>

Diagram files it wrote (truncated):
<files>{files}</files>

For each rubric item, decide whether it is satisfied. Answer with JSON only:
{{"items": [{{"item": "<rubric text>", "pass": true|false, "why": "<one short sentence>"}}]}}

Rubric:
{rubric}
"""


def load_evals(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["evals"]


def agent_reply(stdout):
    """Claude Code's --output-format json wraps the reply in {"result": ...}."""
    try:
        data = json.loads(stdout)
        if isinstance(data, dict) and "result" in data:
            return str(data["result"])
    except ValueError:
        pass
    return stdout


def run_agent(cmd_tmpl, prompt, model, cwd, timeout):
    cmd = cmd_tmpl.format(prompt=shlex.quote(prompt), model=shlex.quote(model))
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout)
        return p.returncode, agent_reply(p.stdout), p.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"timed out after {timeout}s"
    except OSError as ex:
        return -1, "", f"could not start the agent: {ex}"


def files_digest(ws, limit=6000):
    exc, mmd = find_outputs(ws)
    out = []
    for p in mmd + exc:
        with open(p, encoding="utf-8", errors="replace") as f:
            body = f.read()
        if p.endswith(".excalidraw"):           # texts are what a judge needs to read
            try:
                body = "\n".join(e.get("text", "") for e in json.loads(body)["elements"]
                                 if e.get("type") == "text")
            except (ValueError, KeyError):
                pass
        out.append(f"--- {os.path.relpath(p, ws)}\n{body}")
    return "\n".join(out)[:limit] or "(no diagram files)"


def judge(cmd_tmpl, model, ev, reply, ws, timeout):
    rubric = "\n".join(f"- {r}" for r in ev["expected_behavior"])
    prompt = JUDGE_PROMPT.format(query=ev["query"], reply=reply[:8000],
                                 files=files_digest(ws), rubric=rubric)
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = run_agent(cmd_tmpl, prompt, model, tmp, timeout)
    try:
        start, end = out.index("{"), out.rindex("}") + 1
        items = json.loads(out[start:end])["items"]
        return [{"item": i.get("item", ""), "pass": bool(i.get("pass")),
                 "why": i.get("why", "")} for i in items]
    except (ValueError, KeyError, TypeError):
        return [{"item": "judge", "pass": False, "why": f"unparseable judge output: {err or out[:200]}"}]


def prepare_workspace(ev, config, base):
    ws = tempfile.mkdtemp(prefix=f"{ev['id']}-{config}-", dir=base)
    for rel in ev.get("files", []):
        src = os.path.join(HERE, rel)
        shutil.copy(src, os.path.join(ws, os.path.basename(rel)))
    if config == "with_skill":
        shutil.copytree(SKILL_DIR, os.path.join(ws, ".claude", "skills", "system-design-diagram"))
    return ws


def summarize(results):
    rows = {}
    for r in results:
        key = (r["eval"], r["model"])
        cell = rows.setdefault(key, {c: [] for c in CONFIGS})
        cell[r["config"]].append(r)

    def pct(rs, field):
        tot = sum(x[field]["total"] for x in rs)
        ok = sum(x[field]["passed"] for x in rs)
        return f"{ok}/{tot} ({100 * ok // tot}%)" if tot else "–"

    lines = ["| Eval | Model | Checks with skill | Checks without | Rubric with skill | Rubric without |",
             "|---|---|---|---|---|---|"]
    for (ev, model), cell in sorted(rows.items()):
        lines.append(f"| {ev} | {model} | {pct(cell['with_skill'], 'checks')} | "
                     f"{pct(cell['without_skill'], 'checks')} | "
                     f"{pct(cell['with_skill'], 'rubric')} | {pct(cell['without_skill'], 'rubric')} |")
    for model in sorted({r["model"] for r in results}):
        tot = {c: [r for r in results if r["model"] == model and r["config"] == c] for c in CONFIGS}
        lines.append(f"| **all** | {model} | {pct(tot['with_skill'], 'checks')} | "
                     f"{pct(tot['without_skill'], 'checks')} | {pct(tot['with_skill'], 'rubric')} | "
                     f"{pct(tot['without_skill'], 'rubric')} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--evals", nargs="*", help="eval ids (default: all)")
    ap.add_argument("--configs", nargs="*", default=list(CONFIGS), choices=CONFIGS)
    ap.add_argument("--models", nargs="*", default=["sonnet"])
    ap.add_argument("--runs", type=int, default=1, help="repetitions per combination")
    ap.add_argument("--agent-cmd", default=DEFAULT_AGENT)
    ap.add_argument("--judge", action="store_true", help="grade the rubric with an LLM judge")
    ap.add_argument("--judge-model", default="sonnet")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--out", default=None, help="results folder (default: evals/results/<timestamp>)")
    ap.add_argument("--keep", action="store_true", help="keep workspaces for inspection")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    evals = load_evals(os.path.join(HERE, "evals.json"))
    if a.evals:
        known = {e["id"] for e in evals}
        unknown = [e for e in a.evals if e not in known]
        if unknown:
            print(f"Unknown eval(s): {', '.join(unknown)}. Available: {', '.join(sorted(known))}",
                  file=sys.stderr)
            sys.exit(2)
        evals = [e for e in evals if e["id"] in a.evals]
    plan = [(ev, c, m, r) for ev in evals for c in a.configs for m in a.models
            for r in range(a.runs)]
    if a.dry_run:
        for ev, c, m, r in plan:
            print(f"{ev['id']:<28} {c:<14} {m:<8} run {r + 1}")
        print(f"\n{len(plan)} run(s). Agent: {a.agent_cmd}")
        return
    agent_bin = shlex.split(a.agent_cmd)[0]
    if not shutil.which(agent_bin):
        print(f"Agent command '{agent_bin}' not found on PATH. Install it or pass --agent-cmd.",
              file=sys.stderr)
        sys.exit(2)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = a.out or os.path.join(HERE, "results", stamp)
    os.makedirs(out, exist_ok=True)
    base = tempfile.mkdtemp(prefix="sdd-evals-")
    results = []
    for i, (ev, config, model, run) in enumerate(plan, 1):
        print(f"[{i}/{len(plan)}] {ev['id']} · {config} · {model} · run {run + 1}", flush=True)
        ws = prepare_workspace(ev, config, base)
        code, reply, err = run_agent(a.agent_cmd, ev["query"], model, ws, a.timeout)
        checks = run_checks(ev, ws)
        rubric = judge(a.agent_cmd, a.judge_model, ev, reply, ws, a.timeout) if a.judge else []
        res = {"eval": ev["id"], "config": config, "model": model, "run": run + 1,
               "exit_code": code, "stderr": err[-2000:], "reply": reply,
               "checks": {"passed": sum(c["pass"] for c in checks), "total": len(checks),
                          "results": checks},
               "rubric": {"passed": sum(x["pass"] for x in rubric), "total": len(rubric),
                          "results": rubric},
               "workspace": ws if a.keep else None}
        results.append(res)
        print(f"    checks {res['checks']['passed']}/{res['checks']['total']}"
              + (f" · rubric {res['rubric']['passed']}/{res['rubric']['total']}" if a.judge else ""))
        with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(f"# Eval results · {stamp}\n\n{summarize(results)}")
    if not a.keep:
        shutil.rmtree(base, ignore_errors=True)
    print(f"\nWrote {out}/results.json and {out}/summary.md")


if __name__ == "__main__":
    main()
