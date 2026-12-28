import json, os
LANG = os.environ.get("DEMO_LANG", "en")
SUFFIX = "" if LANG == "en" else f".{LANG}"
doc = json.load(open(f"arch{SUFFIX}.excalidraw")); els = doc["elements"]
ids = [e["id"] for e in els]; by = {e["id"]: e for e in els}
spec = json.load(open(f"../../system-design-diagram/assets/example-architecture{SUFFIX}.json"))
steps = [["title","subtitle"]]
steps.append([i for i in ids if i.startswith("boundary-")])
order = sorted(spec["nodes"], key=lambda n:(n.get("layer",0), n.get("row",0)))
edges = spec["edges"]
done=set()
for n in order:
    steps.append([i for i in (n["id"], n["id"]+"-text", n["id"]+"-lid") if i in by]); done.add(n["id"])
    for i,e in enumerate(edges):
        if e["from"] in done and e["to"] in done and f"edge-{i}" not in sum(steps,[]):
            steps[-1] += [f"edge-{i}"] + ([f"edge-{i}-label"] if f"edge-{i}-label" in by else [])
steps.append([i for i in ids if i.startswith("legend")])
flat = sum(steps,[]); missing=[i for i in ids if i not in flat]
assert not missing, missing
def bbox(i):
    e=by[i]
    if e["type"] in("arrow","line"):
        xs=[e["x"]+p[0] for p in e["points"]]; ys=[e["y"]+p[1] for p in e["points"]]
        return min(xs),min(ys),max(xs),max(ys)
    return e["x"],e["y"],e["x"]+e["width"],e["y"]+e["height"]
allb=[bbox(i) for i in ids]; minx=min(b[0] for b in allb); miny=min(b[1] for b in allb)
foc=[]
for s in steps:
    bs=[bbox(i) for i in s]
    foc.append([min(b[0] for b in bs)-minx+10, min(b[1] for b in bs)-miny+10, max(b[2] for b in bs)-minx+10, max(b[3] for b in bs)-miny+10])
json.dump({"steps":steps,"focus":foc}, open(f"steps{SUFFIX}.json","w"))
print(len(steps), [len(s) for s in steps])
