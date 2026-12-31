# system-design-diagram

[![CI](https://github.com/Thigovenc/system-design-diagram/actions/workflows/ci.yml/badge.svg)](https://github.com/Thigovenc/system-design-diagram/actions/workflows/ci.yml)

**English** · [Português (BR)](README.pt-BR.md)

> **New here?** Follow the [tutorial](docs/tutorial.md): install, draw your first diagram from your own repository, open it, fix it and keep it up to date.

An Agent Skill (`SKILL.md` format) that turns an architecture idea, described in plain text, code or notes, into **clear, market-standard system design diagrams**, ready for **Excalidraw**, **FigJam** or **Mermaid**.

![Demo: a prompt describing the architecture becomes a container diagram in Excalidraw](docs/demo.gif)

Built for people who have the solution in their head but don't want to spend time pushing boxes around: back-end developers, architects, and anyone preparing for a system design interview.

> The skill answers in the user's language. Diagrams come out in English or Brazilian Portuguese, legend included (`"lang": "en" | "pt-BR"`).

## What it does

- Reads the description and extracts actors, services, databases, queues, external systems and flows.
- Picks the right diagram for each question: Context, Container, Component (C4), Sequence, Deployment, Data-flow, ERD, State or Flowchart.
- Always applies the same visual language:
  - a title stating the diagram type and scope
  - a legend
  - color by role
  - arrows labeled with the protocol
  - sync and async calls drawn differently
- Produces the output in the right format:
  - **Excalidraw**: through the Excalidraw connector when available, or as a `.excalidraw` file built by the bundled generator.
  - **FigJam**: through the Figma connector (`generate_diagram`) using Mermaid.
  - **Mermaid**: for READMEs, PRs, ADRs, Notion or Confluence. Large flowcharts (13+ boxes) ask for the ELK layout, which renderers without it ignore safely.
- Starts from your infrastructure when you have it: `docker-compose.yml`, Kubernetes manifests or `terraform show -json` become a draft diagram, with the guesses listed for you to check.
- Reviews the result against the C4 checklist and lists the assumptions it made.

## Standards it follows

| Standard | How the skill uses it |
|---|---|
| [C4 model](https://c4model.com) | Zoom levels, notation (title, legend, type and technology on every element, labeled arrows) and review checklist |
| [Azure Well-Architected: architecture design diagrams](https://learn.microsoft.com/azure/well-architected/architect-role/design-diagrams) | Catalog of diagram types and best practices (one-way arrows, accessibility, layering) |
| [arc42](https://arc42.org) | Where each diagram fits in architecture documentation |
| UML 2 | Sequence and state diagrams |
| Crow's foot | ERDs |
| Enterprise Integration Patterns | Messaging vocabulary (DLQ, pub/sub, competing consumers…) |
| AWS, Azure and Google Cloud | Rules for using official icons |

Details live in [`system-design-diagram/references/`](system-design-diagram/references).

## Repository layout

```
system-design-diagram/        ← the skill (copy this folder)
├── SKILL.md                  ← workflow
├── references/
│   ├── standards.md          ← C4, Azure WAF, arc42, cloud icons
│   ├── notation.md           ← visual language (shapes, colors, arrows)
│   ├── diagram-catalog.md    ← which diagram answers which question + system design patterns
│   ├── formats.md            ← Excalidraw, FigJam, Mermaid, PlantUML
│   ├── interview-mode.md     ← interview and design review playbook
│   └── spec-format.md        ← generator JSON spec
├── scripts/diagram_gen.py    ← JSON spec → .excalidraw + .mmd (new or updated)
├── scripts/render_png.py     ← layout lint + PNG render for review
├── scripts/import_spec.py    ← compose / Kubernetes / Terraform → draft spec
└── assets/                   ← example specs and outputs, color palettes, icon mapping
examples/                     ← more specs (URL shortener, multi-AZ deployment)
docs/                         ← demo GIF and the script that builds it
evals/                        ← evaluation scenarios, grader and runner
tests/                        ← generator and eval-harness tests
```

## Installation

**Claude (web/desktop app):** build the package and upload it under *Customize → Skills*:
```bash
zip -r system-design-diagram.skill system-design-diagram
```

**Claude Code:** copy the folder into your skills directory:
```bash
cp -r system-design-diagram ~/.claude/skills/            # personal
cp -r system-design-diagram .claude/skills/              # this project only
```

Step by step, with optional extras and common problems: [tutorial](docs/tutorial.md#1-install).

Optional connectors that improve the result: **Excalidraw** (draws straight into Excalidraw) and **Figma** (generates straight into FigJam).

## Using the generator on its own

Python 3.11+ (CI tests 3.11 and 3.13). The generator has no dependencies; the importer needs PyYAML (`pip install pyyaml`) for compose and Kubernetes files.

```bash
python3 system-design-diagram/scripts/diagram_gen.py examples/url-shortener.json -o url-shortener
# → url-shortener.excalidraw  (excalidraw.com → menu → Open)
# → url-shortener.mmd         (Mermaid)

python3 system-design-diagram/scripts/diagram_gen.py --validate url-shortener.excalidraw
```

Minimal spec:
```json
{
  "title": "Container diagram: Order System",
  "nodes": [
    {"id": "app", "label": "App", "kind": "client"},
    {"id": "api", "label": "Order API", "kind": "service", "tech": "Go"},
    {"id": "db",  "label": "Orders DB", "kind": "database", "tech": "PostgreSQL"},
    {"id": "q",   "label": "order-events", "kind": "topic", "tech": "Kafka"}
  ],
  "edges": [
    {"from": "app", "to": "api", "label": "POST /orders", "protocol": "HTTPS"},
    {"from": "api", "to": "db",  "label": "Stores order", "protocol": "SQL"},
    {"from": "api", "to": "q",   "label": "Publishes OrderCreated", "style": "async"}
  ]
}
```
Full reference: [`spec-format.md`](system-design-diagram/references/spec-format.md).

What the generator handles for you:
- lays out layers from left to right, including when the flow has cycles;
- orders nodes to reduce arrow crossings and widens gaps to fit long labels;
- grows boxes to fit their text, and draws databases and object storage as cylinders;
- draws right-angled Excalidraw elbow arrows that re-route themselves when you move boxes, gives each one its own lane between columns, spreads arrows that share a side of a box, and routes around boxes instead of through them (`"arrows": "straight"` for diagonal lines);
- nests boundaries (Region > VPC > AZ) with `"parent"`;
- binds arrows and labels to their boxes, so they follow when you move things in Excalidraw;
- builds a legend with only the shapes and line styles the diagram actually uses, in English or Portuguese;
- takes its colors from a theme file: `default`, `high-contrast` for slides, or your own brand palette (`--palette`);
- **updates an existing diagram** (`--base old.excalidraw`): boxes stay where you dragged them, your hand-made notes and shapes are kept, and only what changed is added or removed;
- adds **official cloud icons** when you ask for them: `--library aws-architecture-icons.excalidrawlib` puts the AWS/Azure/GCP icon from an Excalidraw library you download on each box, matched by its technology, and `--icons logos` also writes a Mermaid `architecture-beta` diagram with an icon per box (Iconify `logos` pack; `assets/flatten-icon-gradients.mjs` keeps them in color on Mermaid 13). No vendor artwork is bundled; see "Official icons" in [`formats.md`](system-design-diagram/references/formats.md) for which library to get and where icons render.

### From your infrastructure

```bash
python3 system-design-diagram/scripts/import_spec.py docker-compose.yml -o spec.json
python3 system-design-diagram/scripts/import_spec.py k8s/ -o spec.json
terraform show -json > tf.json && python3 system-design-diagram/scripts/import_spec.py tf.json -o spec.json
```

Image names, env URLs, Services, Ingresses, event source mappings and the like become boxes, boundaries (cluster > namespace, region > VPC) and labeled arrows. Whatever the files don't say, such as whether a service publishes to or consumes from a queue, is printed as an assumption to check. Passwords, secret values and e-mail addresses are never copied into the spec.

Before delivering, the skill reviews its own output with `scripts/render_png.py`. A layout lint catches overlapping boxes, overflowing text, arrows crossing boxes or running on top of each other, a request and its response crossing, and labels that collide or sit on another arrow's line. The generator itself slides each label along its arrow to a clear spot and widens the gaps crowded with bends. When Node and Playwright are available, it also renders a PNG with the real Excalidraw engine so the agent can look at the result and fix it.

Sequence diagrams get UML fragments (`alt`, `opt`, `loop`, `par`, `critical`, `break`) and activation bars, which are worked out from each sync call and its return. The same spec also produces Mermaid, with matching `+`/`-` activations.

## Examples

| Spec | What it shows |
|---|---|
| [`assets/example-architecture.json`](system-design-diagram/assets/example-architecture.json) | Container diagram (C4 L2) of an order system |
| [`assets/example-sequence.json`](system-design-diagram/assets/example-sequence.json) | Order creation with a retry `loop` and an approved/declined `alt` |
| [`examples/deployment-multi-az.json`](examples/deployment-multi-az.json) | Deployment across two AZs inside a VPC inside a region |
| [`examples/url-shortener.json`](examples/url-shortener.json) | Classic interview design: read/write split, cache, click analytics |
| [`examples/ecommerce-platform.json`](examples/ecommerce-platform.json) | Large diagram: 18 containers, sibling boundaries, external systems kept outside the region, Mermaid with ELK |

Each `assets` spec also has a Brazilian Portuguese version (`*.pt-BR.json`).

## Demo

The GIF above comes from the generator's own output, rendered with the Excalidraw engine. There's a Portuguese version too ([`docs/demo.pt-BR.gif`](docs/demo.pt-BR.gif)). To rebuild both after changing the skill (requires Node, Python with Playwright, Google Chrome and ffmpeg):

```bash
docs/demo/build.sh
```

## Evaluations

`evals/` measures whether the skill actually helps, following the [Agent Skills best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices): real prompts, a baseline without the skill, and the same tasks on every model you plan to use.

- [`evals/evals.json`](evals/evals.json): 13 scenarios in English and Portuguese: container, context, sequence with failure paths, multi-AZ deployment, updating a hand-edited diagram, from a `docker-compose.yml`, Kubernetes manifests or Terraform JSON, FigJam/Mermaid, ERD, interview mode, and a vague request that should get a question instead of a made-up diagram. Each one has a rubric (`expected_behavior`) and objective `checks`.
- [`evals/grade.py`](evals/grade.py) checks the files an agent wrote:
  - the `.excalidraw` file is valid;
  - the title states the diagram type;
  - the legend is in the right language;
  - arrows are labeled and async arrows are dashed;
  - boxes don't overlap and text fits inside them;
  - boundaries are nested when required;
  - the right Mermaid type is used, with no emojis.
- [`evals/run_evals.py`](evals/run_evals.py) runs every scenario with and without the skill, on one or more models, and writes `results.json` plus a comparison table.

```bash
python3 evals/run_evals.py --dry-run                              # see the plan
python3 evals/run_evals.py --models haiku sonnet opus             # Claude Code (claude -p)
python3 evals/run_evals.py --models sonnet --runs 3 --judge       # + LLM judge for the rubric
python3 evals/run_evals.py --agent-cmd 'codex exec {prompt}'      # any other agent
python3 evals/grade.py --eval from-compose-en --dir path/to/output  # grade one folder by hand
```

The "with skill" run installs the skill into the workspace's `.claude/skills/`. Uninstall it from `~/.claude/skills/` first, or the baseline will load it too.

## Tests

```bash
python3 -m unittest discover tests                              # about 20 s
RANDOM_SEEDS=300 python3 -m unittest tests.test_random_layouts  # more random layouts
```

Besides fixed examples, `tests/test_random_layouts.py` generates random architectures (nested boundaries, queues with workers, callbacks, external systems, labels of any length) and requires every one to produce a valid file and at least 85% to come out with no layout problems (about 92% today). `python3 tests/random_specs.py 300` lists what the lint still finds, grouped by kind.

[CI](.github/workflows/ci.yml) runs on every push:
- the tests on Python 3.11 and 3.13, with 300 random layouts;
- every Mermaid output parsed with Mermaid 11 and 13;
- the Agent Skills spec check;
- the examples rendered to PNG in Chromium;
- the `.skill` package build.

To publish a release with the packaged skill attached, push a tag:

```bash
git tag v1.0.0 && git push origin v1.0.0     # builds dist/system-design-diagram.skill and publishes it
```

## Example prompt

> Draw the system design: a mobile app calls an API Gateway, which routes to the order service (Java). The service stores orders in Postgres, uses Redis as a cache and publishes an event to Kafka. A Go worker consumes it and charges the customer through Stripe.

The answer includes:
- a container diagram (`.excalidraw` + Mermaid);
- the assumptions the skill made;
- a suggested next zoom level, such as a sequence diagram of the payment flow.

## License

[MIT](LICENSE)
