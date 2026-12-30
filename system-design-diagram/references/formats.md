# Output formats and tools

Preferred order for each destination:

| Destination | 1st choice | 2nd choice | 3rd choice |
|---|---|---|---|
| **Excalidraw** | Excalidraw connector (`Excalidraw:create_view`), if present in the session | `scripts/diagram_gen.py` → `.excalidraw` | Hand-written JSON following §1 |
| **FigJam** | Figma connector (`Figma:generate_diagram`) with Mermaid | Mermaid pasted into a Mermaid plugin/import in FigJam | Excalidraw → export SVG/PNG → paste into FigJam |
| **README / PR / ADR / Notion / Confluence** | Mermaid in a code block | PlantUML / C4-PlantUML if the repo already uses it | — |
| **Whiteboard / slides** | Excalidraw (exports PNG/SVG) | Rendered Mermaid | — |

Always produce the `.mmd` (Mermaid) too: it's text, versionable, and a fallback for any tool.

## Contents
- [1. Excalidraw](#1-excalidraw)
- [2. FigJam (Figma)](#2-figjam-figma)
- [3. Mermaid](#3-mermaid)
- [4. Other formats (if the user asks)](#4-other-formats-if-the-user-asks)

---

## 1. Excalidraw

### Through the connector (MCP)
If the session has the Excalidraw connector (`Excalidraw:read_me`, `Excalidraw:create_view`, `Excalidraw:export_to_excalidraw`, `Excalidraw:save_checkpoint`, `Excalidraw:read_checkpoint`), **call `Excalidraw:read_me` first**, then create the scene with `Excalidraw:create_view` and export it with `Excalidraw:export_to_excalidraw` when the user wants a link. Apply the same conventions from `notation.md` (colors, arrows, titles, legend).

### Through the generator (no connector)
```bash
python3 scripts/diagram_gen.py spec.json -o name     # writes name.excalidraw + name.mmd
python3 scripts/diagram_gen.py spec.json -o name --lang pt-BR
python3 scripts/diagram_gen.py --validate name.excalidraw
```
The user opens it at **excalidraw.com → menu → Open** (or drags the file onto the canvas), in VS Code with the Excalidraw extension, or in Obsidian (Excalidraw plugin).

### File format (if you need to write or tweak it by hand)
```json
{
  "type": "excalidraw",
  "version": 2,
  "source": "https://excalidraw.com",
  "elements": [ ... ],
  "appState": { "viewBackgroundColor": "#ffffff", "gridSize": 20 },
  "files": {}
}
```
Fields on every element: `id` (unique), `type` (`rectangle`, `ellipse`, `diamond`, `arrow`, `line`, `text`, `frame`), `x`, `y`, `width`, `height`, `angle`, `strokeColor`, `backgroundColor`, `fillStyle`, `strokeWidth`, `strokeStyle` (`solid`/`dashed`/`dotted`), `roughness` (0 = clean, 1 = hand-drawn), `opacity`, `groupIds`, `frameId`, `roundness` (`{"type":3}` for a rounded rectangle, or `null`), `seed`, `version`, `versionNonce`, `isDeleted`, `boundElements` (list or `null`), `updated`, `link`, `locked`.

### Known pitfalls
1. **Text inside a shape takes two elements**: the shape with `boundElements: [{"id": "<textId>", "type": "text"}]` **and** the `text` with `containerId: "<shapeId>"`. A `label` property doesn't work in raw JSON.
2. **Arrows bound to boxes** (they follow when you move the box): the arrow has `startBinding`/`endBinding` `{"elementId", "focus": 0, "gap": 6}` **and** both boxes list the arrow in `boundElements` (`{"id": "<arrowId>", "type": "arrow"}`).
3. Arrow: `x`,`y` = start point; `points` are relative and start at `[0,0]`; `endArrowhead: "arrow"` (or `"triangle"`, `"bar"`, `"dot"`, `null`).
4. Architecture arrow labels are `text` elements with `containerId` = the arrow id (and the arrow lists the text in `boundElements`). Excalidraw centers them on the line, so a label wider than a short arrow hides it. Sequence messages therefore use free text above the line, grouped with the arrow (`groupIds`) so they move together.
5. Text: `text` and `originalText` identical, `fontFamily` 5 (Excalifont, current hand-drawn default), 1 (Virgil, legacy), 2 (Helvetica) or 3 (code), `lineHeight: 1.25`, `textAlign`, `verticalAlign`.
6. Duplicate ids or broken references make elements silently disappear → always run `--validate`.
7. Array order = paint order: boundaries first (outer before inner), then nodes, arrows, legend.
8. There's no cylinder shape: draw a rectangle plus an ellipse lid over its top edge and give both the same `groupIds`. Bind arrows that arrive from above to the lid, not the rectangle, or the arrowhead ends inside the lid.
9. **Elbow arrows** (right-angled, routed by Excalidraw when the user moves boxes): `"elbowed": true`, `"fixedSegments": null`, `"startIsSpecial": null`, `"endIsSpecial": null`, `roundness: null`, orthogonal `points`, and bindings with a `fixedPoint` = where on the box the arrow attaches, as fractions of width and height (`[1, 0.5]` = middle of the right side, `[0.5, 0]` = middle of the top). Start/end points sit `gap` px outside the box.
10. Mark generated elements with `customData` (this skill uses `{"sdd": true}`) so later updates can tell them from hand-made ones; Excalidraw preserves `customData`.
11. ERD-style arrowheads exist: `crowfoot_one`, `crowfoot_many`, `crowfoot_one_or_many`.
12. A label bound to an arrow (`containerId`) is always centered by Excalidraw on the middle of the route: the middle point when the arrow has an odd number of points, else the midpoint of the middle segment. Its stored `x`/`y` are ignored. To move a label off a crossing line, add collinear points so the middle lands where you want it; the drawn line doesn't change.

### Exporting to PNG/SVG
In Excalidraw: menu → Export image (PNG/SVG, optionally embedding the scene in the PNG so it can be reopened later).

---

## 2. FigJam (Figma)

FigJam **has no open file format to import**; don't invent one. Options:

### Through the Figma connector (`Figma:generate_diagram`)
- The tool takes **Mermaid** and creates an editable diagram in FigJam.
- Supported types: `flowchart`, `sequenceDiagram`, `stateDiagram`/`stateDiagram-v2`, `gantt`, `erDiagram`. Others (mindmap, pie, class, C4, journey…) are **not** supported → convert C4 to a `flowchart` with `subgraph`, or explain the limitation.
- **No emojis** in the Mermaid code (the tool rejects them).
- Styling may be stripped during preprocessing; don't rely on `classDef` for meaning. Keep type and technology in the text.
- Each call without a `fileKey` creates a **new file** in the user's drafts; to iterate, reuse the existing file's `fileKey`.
- If the connector ships its own guide/skill for `Figma:generate_diagram`, follow it before calling.

### Without the connector
Deliver the `.mmd` and tell the user to paste it into a Mermaid plugin in FigJam, or to export an SVG from mermaid.live and paste it onto the board.

---

## 3. Mermaid

### Flowchart (architecture / container)
```mermaid
---
title: "Container diagram: Order System"
---
flowchart LR
    user(["<b>Customer</b><br/>[Person]"])
    subgraph sys["Order System"]
        api["<b>Order API</b><br/>[Java / Spring]"]
        db[("<b>Orders DB</b><br/>[PostgreSQL]")]
        q[/"<b>order-events</b><br/>[Kafka]"/]
    end
    pay["<b>Stripe</b><br/>[External]"]
    user -->|"POST /orders [HTTPS]"| api
    api -->|"Stores order [SQL]"| db
    api -.->|"Publishes OrderCreated"| q
    api -->|"Charges [HTTPS]"| pay
```
- `-->` sync, `-.->` async, `==>` data flow.
- Shapes: `[ ]` rectangle, `([ ])` stadium (person), `[( )]` cylinder (database), `[/ /]` parallelogram (queue), `{ }` diamond (decision).
- `subgraph id["Label"] ... end` for boundaries; subgraphs can be nested.
- Quote labels that contain special characters (`/`, `(`, `:`).
- **Quote the frontmatter title** if it contains `:` (`title: "Container diagram: X"`), or the YAML breaks.

### Layout engine (large flowcharts)
Above ~12 boxes the classic Dagre layout tangles edges; ELK keeps them shorter, with fewer crossings. The generator writes it into the frontmatter on its own (`mermaid_layout: "auto"`):
```mermaid
---
title: "Container diagram: E-commerce Platform"
config:
  layout: elk
---
flowchart LR
```
Whether it takes effect depends on the renderer's Mermaid version. It is always safe: a renderer without ELK ignores it and uses its default layout, without errors.

| Mermaid | Default layout | `layout: elk` |
|---|---|---|
| 11.x | dagre | only if the site registers `@mermaid-js/layout-elk` (GitLab, Docusaurus, Backstage and Obsidian plugins do or can) |
| 12.x | elk (bundled) | works everywhere |
| 13.x | layered (`dagre` is an alias of it) | only with `@mermaid-js/layout-elk` 13 registered; otherwise falls back to layered with a warning |

To render it yourself with ELK: `npm i mermaid @mermaid-js/layout-elk`, then `mermaid.registerLayoutLoaders(elkLayouts)` before rendering. In mermaid.live, add the same `config` block.
For FigJam (`Figma:generate_diagram`), generate with `--mermaid-layout none`: FigJam lays the diagram out itself.

### Sequence
```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant A as API
    participant D as DB
    U->>+A: POST /orders
    A->>+D: INSERT order
    D-->>-A: ok
    alt payment declined
        A-->>U: 402
    else approved
        A-->>U: 201 Created
    end
    deactivate A
```
Arrows: `->>` sync, `-->>` return, `-)` async, `-x` failed/lost. `+`/`-` after the arrow open and close an activation; every `+` needs a matching `-` (or `deactivate`), or the render fails.

### Native C4 (experimental in Mermaid; compatible with C4-PlantUML)
```mermaid
C4Container
    title Container diagram: Order System
    Person(customer, "Customer", "Buys online")
    System_Boundary(s, "Order System") {
        Container(api, "Order API", "Java/Spring", "Creates orders")
        ContainerDb(db, "Orders DB", "PostgreSQL", "Orders")
        ContainerQueue(q, "order-events", "Kafka", "Order events")
    }
    System_Ext(psp, "Stripe", "Payments")
    Rel(customer, api, "Places order", "HTTPS/JSON")
    Rel(api, db, "Reads/writes", "SQL")
    Rel(api, q, "Publishes OrderCreated", "Kafka")
    Rel(api, psp, "Charges", "HTTPS")
```
Diagrams: `C4Context`, `C4Container`, `C4Component`, `C4Dynamic`, `C4Deployment`. It's experimental and its layout is limited, so prefer `flowchart` when looks matter; use native C4 when the team already uses C4-PlantUML/Structurizr.

### Architecture (beta)
`architecture-beta` with `group`, `service`, icons (`cloud`, `database`, `disk`, `server`, `internet`) and side-specific links (`api:R --> L:db`). Good for small infrastructure diagrams with icons; still beta.

### Others: `stateDiagram-v2`, `erDiagram`, `flowchart TD`. Examples in `diagram-catalog.md`.

---

## 4. Other formats (if the user asks)
- **PlantUML + C4-PlantUML**: `!include` `C4_Container.puml`; macros `Person`, `System`, `Container`, `ContainerDb`, `ContainerQueue`, `System_Boundary`, `Rel`, `SHOW_LEGEND()`.
- **Structurizr DSL**: one model → many views ("model-first" C4).
- **draw.io / diagrams.net** (`.drawio`): official AWS/Azure/GCP libraries; useful when the company requires official icons.
- **diagrams (Python, mingrammer)**: renders PNGs with cloud icons from code.
