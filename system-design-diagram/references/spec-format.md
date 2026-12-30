# Generator JSON spec (`scripts/diagram_gen.py`)

A spec describes the diagram. The generator handles layout, colors, legend, bindings and validation, and writes `.excalidraw` + `.mmd`.

## Contents
- [Architecture (`"type": "architecture"`, the default)](#architecture-type-architecture-the-default)
- [Sequence (`"type": "sequence"`)](#sequence-type-sequence)
- [Palettes](#palettes)
- [Updating](#updating)
- [Importing](#importing)
- [Commands](#commands)

## Architecture (`"type": "architecture"`, the default)

```json
{
  "type": "architecture",
  "lang": "en",
  "title": "Container diagram: <System>",
  "subtitle": "C4 level 2 · scope: <...> · v1 · <date>",
  "direction": "LR",
  "c4Labels": true,
  "legend": true,
  "boundaries": [
    {"id": "region", "label": "AWS Region us-east-1", "type": "Region"},
    {"id": "vpc", "label": "VPC 10.0.0.0/16", "type": "Network", "parent": "region"}
  ],
  "nodes": [
    {"id": "api", "label": "Order API", "kind": "service", "tech": "Java / Spring",
     "desc": "Creates and queries orders", "boundary": "vpc", "layer": 2, "row": 0}
  ],
  "edges": [
    {"from": "client", "to": "api", "label": "POST /orders", "protocol": "HTTPS/JSON",
     "style": "sync", "step": 1}
  ]
}
```

### Top-level fields
| Field | Description |
|---|---|
| `lang` | `"en"` (default) or `"pt-BR"`. Translates the legend and the type labels (`[Database: …]` / `[Banco de dados: …]`). Node and edge labels are yours: write them in the same language. `--lang` on the command line overrides it |
| `title`, `subtitle` | Title with type + scope; subtitle with level, scope, version, date |
| `direction` | Mermaid direction (`LR` default, `TD`) |
| `c4Labels` | `true` (default) shows `[Type: Technology]`; `false` shows only `[Technology]` |
| `legend` | `true` (default) adds a legend with only the kinds and line styles the diagram uses |
| `arrows` | `"elbow"` (default): right-angled Excalidraw elbow arrows, each in its own lane between columns. `"straight"`: diagonal lines |
| `palette` | `"default"`, `"high-contrast"`, or a path (relative to the spec) to a palette JSON. `--palette` overrides it. See "Palettes" below |
| `base` | Path to an existing `.excalidraw` to update (same as `--base`). See "Updating" below |
| `icons` | `"logos"` or `"builtin"`: also write `<name>.arch.mmd`, a Mermaid architecture diagram with an icon per box (same as `--icons`). See "Official icons" in `formats.md` |
| `libraries` | Paths (relative to the spec) to `.excalidrawlib` files; boxes whose `tech` names an item get its icon (same as `--library`) |
| `mermaid_layout` | Layout engine requested in the `.mmd` frontmatter: `"auto"` (default: `elk` from 13 boxes up, nothing below), `"elk"`, `"dagre"`, or `"none"` (no `config` block). `--mermaid-layout` overrides it. See "Layout engine" in `formats.md` |

### Boundary fields
| Field | Description |
|---|---|
| `id`, `label` | Unique id and visible name |
| `type` | Shown in brackets after the label (`Region`, `Network`, `Software System`, `Bounded context`…) |
| `parent` | id of the enclosing boundary, for nesting (Region > VPC > AZ). Max 2–3 levels |
| `color` | Border color (default gray `#868e96`) |

A boundary wraps the nodes that point at it plus its child boundaries. Nodes should point at the **innermost** boundary they live in.

The Excalidraw layout keeps boundaries honest: when an arrow goes from one boundary into a sibling, the sibling starts one column later, so the two rectangles never overlap; a box that doesn't belong to a boundary is moved out of its rectangle (an external API stays outside the cloud region). Arrows that skip columns run through the gaps between rows, or around the diagram when that tangles less.

### Node fields
| Field | Required | Description |
|---|---|---|
| `id` | yes | Unique, no spaces |
| `label` | yes | Short name |
| `kind` | no (default `service`) | See the table in `notation.md` §1 |
| `tech` | recommended | Technology (`PostgreSQL`, `Kafka`, `Go`) |
| `desc` | recommended | Responsibility in ≤ 8 words |
| `boundary` | no | id of the innermost boundary that contains it |
| `layer` | no | Column (0 = left). If omitted on every node, it's computed from the edges (cycles are fine) |
| `row` | no | Row within the column (0 = top). Use it to line related things up at the same height |
| `typeLabel` | no | Overrides the type label (e.g. `"Container"`) |
| `icon` | no | With `--library`: the library item to draw on this box, by name (`"Aurora"`), or `false` for none. By default it comes from `tech` |
| `color`, `width`, `height`, `fontSize` | no | One-off tweaks (avoid them: they break consistency). Boxes already grow to fit their text |

### Edge fields
| Field | Description |
|---|---|
| `from`, `to` | Node ids (initiator → dependency) |
| `label` | Verb + object |
| `protocol` | `HTTPS/JSON`, `gRPC`, `SQL/TCP`, `AMQP`, `Kafka/Avro`, `WebSocket` |
| `style` | `sync` (default), `async`, `return`, `data` |
| `step` | Step number in the flow (optional) |

### Layout tips
- Set `layer` on every node for full control (recommended above ~8 nodes).
- Put nodes that talk a lot in the same `row` for straight arrows.
- Stack things in the same layer: same `layer`, `row` 0, 1, 2…
- External systems: last layer.
- The generator widens a column gap to fit the longest label crossing it, spreads arrows that share a box side, and routes an arrow around boxes when a straight line would cross one.

## Sequence (`"type": "sequence"`)
```json
{
  "type": "sequence",
  "lang": "en",
  "title": "Sequence: <scenario>",
  "subtitle": "<system> · <happy path | failure>",
  "autonumber": true,
  "participants": [{"id": "api", "label": "Order API", "kind": "service", "tech": "Java"}],
  "messages": [
    {"from": "client", "to": "api", "label": "POST /orders"},
    {"note": "note text", "over": "api"},
    {"fragment": "loop", "label": "up to 3 retries", "messages": [
      {"from": "api", "to": "psp", "label": "POST /charges"},
      {"from": "psp", "to": "api", "label": "result", "style": "return"}
    ]},
    {"fragment": "alt", "label": "approved", "messages": [
      {"from": "api", "to": "client", "label": "201 Created", "style": "return"}
    ], "else": [
      {"label": "declined", "messages": [
        {"from": "api", "to": "client", "label": "402", "style": "return"}
      ]}
    ]}
  ]
}
```
- Message `style`: `sync` (default), `async`, `return`. A message with `from == to` is a self-call.
- `fragment`: `alt`, `opt`, `loop`, `par`, `critical`, `break`. `else` holds the extra sections (`else` for `alt`, `and` for `par`). Fragments can be nested.
- Activation bars are automatic: a sync call A→B keeps B active until B's last return to A before A calls B again. In Mermaid this becomes matching `+`/`-`.

## Palettes
A palette file sets the shape, fill and border of every `kind`, the line and head of every edge `style`, and global `style` values (`stroke`, `muted`, `boundary`, `roughness`, `strokeWidth`, `fontFamily`). Shipped: `assets/palette.json` (default) and `assets/palette-high-contrast.json`. A custom palette only needs the keys it changes; the rest come from the default.
```json
{"name": "acme", "style": {"roughness": 0, "fontFamily": 2},
 "kinds": {"service": {"shape": "rectangle", "fill": "#ffd6e7", "border": "solid"}}}
```
`shape`: `rectangle`, `ellipse`, `diamond`, `cylinder`. `border` / `line`: `solid`, `dashed`, `dotted`.

## Updating
`--base old.excalidraw` (or `"base"`) regenerates the diagram on top of an existing file:
- boxes whose **id** is in both keep their position, and their size if the user made it larger;
- new boxes are placed clear of the kept ones;
- elements without the generator's mark (`customData.sdd`) are treated as hand-made and kept, minus references to boxes that no longer exist;
- arrows, boundaries, title and legend are recomputed.

Get the ids to reuse with `--list-nodes old.excalidraw`. Every element the generator writes carries `"customData": {"sdd": true}`; Excalidraw keeps it when the user edits the file.

## Importing
`scripts/import_spec.py` drafts an architecture spec from what a project already declares:

| Input | What becomes a box | Where arrows come from |
|---|---|---|
| `docker-compose.yml` / `compose.yaml` | each service; kind and tech from the image (`postgres:16` → database "PostgreSQL 16") | URLs and host names in `environment` and `command`, then `depends_on`/`links`; a Users node for services that publish ports |
| Kubernetes manifests (file or folder) | Deployments, StatefulSets, DaemonSets, (Cron)Jobs; one gateway per Ingress | env, `envFrom`/`configMapKeyRef` values resolved through Services; Ingress routes; `secretKeyRef` only by variable name (`DATABASE_URL` → the database) |
| `terraform show -json` (state or plan) | AWS resources in depth, common GCP/Azure types; IAM, subnets and other plumbing are left out and reported | listeners/target groups, event source mappings, SNS subscriptions, API Gateway integrations, CloudFront origins, env vars of ECS tasks and Lambdas |

Boundaries: the compose project; cluster > namespace; region > VPC.

```bash
python3 scripts/import_spec.py docker-compose.yml -o spec.json
python3 scripts/import_spec.py k8s/ -o spec.json --lang pt-BR --title "Container diagram: Shop"
terraform show -json > tf.json && python3 scripts/import_spec.py tf.json -o spec.json
```

The output is a **draft**. The importer prints ASSUMPTIONS (also stored in `_assumptions` in the spec, which `diagram_gen.py` ignores): queue direction it guessed, connections inferred from a secret's name, resources it did not draw. Fix those, give the edges business verbs where you know them, then generate.

Credentials never reach the spec: `user:password` in URLs is stripped, secret-looking variables are matched by name only, and e-mail addresses are removed. Raw `.tf` files exit with code 2 and the `terraform show -json` instruction; a missing PyYAML exits 2 with `pip install pyyaml`.

## Commands
```bash
python3 scripts/diagram_gen.py spec.json -o out            # .excalidraw + .mmd
python3 scripts/diagram_gen.py spec.json -o out --only mermaid
python3 scripts/diagram_gen.py spec.json -o out --lang pt-BR --palette high-contrast
python3 scripts/diagram_gen.py spec.json -o out --base out.excalidraw   # update in place
python3 scripts/diagram_gen.py --list-nodes out.excalidraw
python3 scripts/diagram_gen.py --validate out.excalidraw
python3 scripts/render_png.py out.excalidraw               # lint + PNG review
```
Exit codes: `0` ok, `1` validation error, `2` spec error (unknown node, participant, fragment, palette or base file).

Full examples: `assets/example-architecture.json`, `assets/example-sequence.json` and their `*.pt-BR.json` versions.
