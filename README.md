# system-design-diagram

**English** · [Português (BR)](README.pt-BR.md)

An Agent Skill (`SKILL.md` format) that turns an architecture idea, described in plain text, code or notes, into **clear, market-standard system design diagrams**, ready for **Excalidraw**, **FigJam** or **Mermaid**.

![Demo: a prompt describing the architecture becomes a container diagram in Excalidraw](docs/demo.gif)

Built for people who have the solution in their head but don't want to spend time pushing boxes around: back-end developers, architects, and anyone preparing for a system design interview.

> The skill answers in the user's language. The demo above is in Portuguese, and English prompts produce English diagrams.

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
  - **Mermaid**: for READMEs, PRs, ADRs, Notion or Confluence.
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

Details live in [`system-design-diagram/references/`](system-design-diagram/references). The reference files are written in Portuguese.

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
├── scripts/diagram_gen.py    ← JSON spec → .excalidraw + .mmd
└── assets/                   ← example specs and outputs
examples/                     ← more specs
docs/                         ← demo GIF and the script that builds it
tests/                        ← generator tests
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

Optional connectors that improve the result: **Excalidraw** (draws straight into Excalidraw) and **Figma** (generates straight into FigJam).

## Using the generator on its own

Python 3.9+ only, no dependencies.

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
- orders nodes to reduce arrow crossings;
- routes arrows around boxes instead of through them;
- binds arrows and labels to their boxes, so they follow when you move things in Excalidraw;
- builds a legend with only the shapes and line styles the diagram actually uses.

The legend text is currently in Portuguese.

## Demo

The GIF above comes from the generator's own output, rendered with the Excalidraw engine. To rebuild it after changing the skill (requires Node, Python with Playwright, Google Chrome and ffmpeg):

```bash
docs/demo/build.sh
```

## Tests

```bash
python3 -m unittest discover tests
```

## Example prompt

> Draw the system design: a mobile app calls an API Gateway, which routes to the order service (Java). The service stores orders in Postgres, uses Redis as a cache and publishes an event to Kafka. A Go worker consumes it and charges the customer through Stripe.

The answer includes:
- a container diagram (`.excalidraw` + Mermaid);
- the assumptions the skill made;
- a suggested next zoom level, such as a sequence diagram of the payment flow.

## License

[MIT](LICENSE)
