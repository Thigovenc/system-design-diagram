"""Random architecture specs for layout tests (tests/test_random_layouts.py).

`random_spec(seed)` builds a spec the way real ones look: a chain of callers, services
that fan out to stores and queues, workers consuming queues, external systems at the edge,
optional nested boundaries, a few back edges (responses, callbacks) and labels of every
length. The same seed always gives the same spec.

Run this file to check many seeds and print the problems the lint finds:
    python3 tests/random_specs.py 300
"""
import os
import random
import sys

KINDS_INNER = ["service", "service", "service", "worker", "function", "gateway"]
STORES = ["database", "database", "cache", "storage", "search", "queue", "topic"]
TECH = ["Java / Spring", "Go", "Node.js", "Python / FastAPI", "Kotlin", "Rust", "PostgreSQL",
        "Redis", "Kafka", "RabbitMQ", "S3", "OpenSearch", "gRPC gateway", "Lambda nodejs20.x",
        "ECS Fargate · orders-api:7.1 ×3 tasks", "Aurora PostgreSQL 15 (Multi-AZ)", ""]
WORDS = ["Order", "Payment", "Catalog", "Inventory", "Shipping", "Notification", "Search",
         "Billing", "Identity", "Pricing", "Recommendation", "Analytics", "Audit", "Media"]
VERBS = ["Calls", "Reads/writes", "Publishes OrderPlaced", "Consumes", "Caches in",
         "Stores invoices in", "Queries", "Sends webhook", "Routes /api/v2/orders/{id}",
         "Indexes into", "Charges", "Uploads to", "Reads on miss"]
PROTO = ["HTTPS", "gRPC", "SQL", "AMQP", "HTTPS/JSON", "RESP", "", ""]


def random_spec(seed):
    r = random.Random(seed)
    n_inner = r.randint(2, 11)
    nodes, edges = [], []

    def add(kind, label=None, tech=None, boundary=None):
        nid = f"n{len(nodes)}"
        nodes.append({"id": nid, "label": label or f"{r.choice(WORDS)} {kind.title()}",
                      "kind": kind, "tech": r.choice(TECH) if tech is None else tech})
        if boundary:
            nodes[-1]["boundary"] = boundary
        return nid

    # boundaries: none, one, siblings, or nested 2-3 levels
    shape = r.choice(["none", "one", "siblings", "nested", "nested"])
    bounds = []
    if shape == "one":
        bounds = [{"id": "sys", "label": "System", "type": "Software System"}]
    elif shape == "siblings":
        bounds = [{"id": "a", "label": "Core", "type": "Software System"},
                  {"id": "b", "label": "Data platform", "type": "Software System"}]
        if r.random() < 0.5:
            bounds.insert(0, {"id": "cloud", "label": "AWS us-east-1", "type": "Region"})
            for b in bounds[1:]:
                b["parent"] = "cloud"
    elif shape == "nested":
        bounds = [{"id": "region", "label": "AWS us-east-1", "type": "Region"},
                  {"id": "vpc", "label": "VPC 10.0.0.0/16", "type": "Network", "parent": "region"}]
        if r.random() < 0.5:
            bounds.append({"id": "az", "label": "AZ us-east-1a", "type": "Availability Zone",
                           "parent": "vpc"})
    leaf = [b["id"] for b in bounds if not any(c.get("parent") == b["id"] for c in bounds)]

    def where():
        if not bounds or r.random() < 0.1:
            return None
        return r.choice(leaf + [b["id"] for b in bounds])

    people = [add("person", "User", "") for _ in range(r.choice([1, 1, 2]))]
    entry = add(r.choice(["client", "gateway"]), boundary=where())
    for p in people:
        edges.append({"from": p, "to": entry})
    inner = [entry]
    for _ in range(n_inner):
        nid = add(r.choice(KINDS_INNER), boundary=where())
        edges.append({"from": r.choice(inner), "to": nid})
        inner.append(nid)
    for _ in range(r.randint(1, max(1, n_inner // 2 + 1))):          # stores and queues
        kind = r.choice(STORES)
        sid = add(kind, boundary=where())
        users = r.sample(inner, k=min(len(inner), r.choice([1, 1, 2, 3])))
        for u in users:
            edges.append({"from": u, "to": sid,
                          "style": "async" if kind in ("queue", "topic") else "sync"})
        if kind in ("queue", "topic"):
            w = add("worker", boundary=where())
            edges.append({"from": sid, "to": w, "style": "async"})
            inner.append(w)
    for _ in range(r.choice([0, 1, 1, 2])):                           # external systems
        x = add("external", f"{r.choice(['Stripe', 'SendGrid', 'Twilio', 'Partner API'])}", "")
        edges.append({"from": r.choice(inner), "to": x})
    for _ in range(r.choice([0, 0, 1, 2])):                           # back edges
        a, b = r.sample(inner, 2)
        edges.append({"from": a, "to": b, "style": r.choice(["return", "sync"])})
    seen, uniq = set(), []
    for e in edges:
        if e["from"] == e["to"] or (e["from"], e["to"]) in seen:
            continue
        seen.add((e["from"], e["to"]))
        e["label"] = r.choice(VERBS)
        proto = r.choice(PROTO)
        if proto:
            e["protocol"] = proto
        uniq.append(e)
    used = {n.get("boundary") for n in nodes}
    keep = set()
    for b in bounds:                       # keep boundaries with members (or children that have)
        x = b["id"]
        if x in used:
            while x:
                keep.add(x)
                x = next((c.get("parent") for c in bounds if c["id"] == x), None)
    spec = {"title": f"Random #{seed}", "nodes": nodes, "edges": uniq,
            "boundaries": [b for b in bounds if b["id"] in keep]}
    return spec


def check(seed):
    """Problems for one seed: [] when the diagram is valid and lint-clean."""
    import diagram_gen as g
    from render_png import lint
    g.apply_palette(g.load_palette(None))
    spec = random_spec(seed)
    try:
        doc = g.wrap_doc(g.build_architecture(spec, g.tr("en")))
    except Exception as ex:                 # noqa: BLE001 - report any crash as a problem
        return [f"crash: {type(ex).__name__}: {ex}"]
    return [f"invalid: {e}" for e in g.validate(doc)] + lint(doc)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(root, "system-design-diagram", "scripts"))
    import contextlib
    import io
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad, kinds = 0, {}
    for s in range(start, start + n):
        with contextlib.redirect_stderr(io.StringIO()):
            probs = check(s)
        if probs:
            bad += 1
            for p in probs:
                import re as _re
                k = _re.sub(r"'[^']*'|\b(edge|n)-?\d+\b|\d+px|\d+", "#", p.split(". ")[0])[:90]
                kinds.setdefault(k, []).append(s)
    print(f"{n - bad}/{n} clean")
    for k, seeds in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
        print(f"{len(seeds):4d}  {k:90s}  e.g. {sorted(set(seeds))[:6]}")
