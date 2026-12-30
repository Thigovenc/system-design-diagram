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
- [4. Official icons (optional, only when asked)](#4-official-icons-optional-only-when-asked)
- [5. Other formats (if the user asks)](#5-other-formats-if-the-user-asks)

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

## 4. Official icons (optional, only when asked)
Plain shapes with `[Type: Technology]` stay the default: they read in any tool, print in black and white and don't depend on a vendor's artwork. Add icons when the user asks for them (slides, a cloud review, "with the AWS icons").

### Mermaid architecture diagram with icons (`--icons`)
```bash
python3 scripts/diagram_gen.py spec.json -o <name> --icons logos     # also writes <name>.arch.mmd
python3 scripts/diagram_gen.py spec.json -o <name> --icons builtin   # Mermaid's own 5 icons only
```
`<name>.arch.mmd` is an `architecture-beta` diagram. Each box gets the icon its `tech` names: `assets/icons.json` maps about 100 technologies to the Iconify **logos** pack (CC0), for example `Aurora` → `logos:aws-aurora`, `Kafka` → `logos:kafka-icon` and `Next.js` → `logos:nextjs-icon`. When nothing matches, a box gets Mermaid's built-in icon for its kind (`database`, `disk`, `internet`, `server`, `cloud`). Boundaries become groups, with `logos:aws`, `logos:google-cloud`, `logos:microsoft-azure` or `logos:kubernetes` when their name says so. Add rules to `icons.json` for your own stack.

The file only **names** the icons; the page that renders it loads them. It is an extra, never a replacement for the flowchart `.mmd`:

| Where | What you get |
|---|---|
| GitHub, GitLab, other static Markdown | No icon packs (placeholders), so use the flowchart `.mmd` there |
| A page with Mermaid 11 | `mermaid.registerIconPacks([{ name: 'logos', loader: () => import('@iconify-json/logos').then(m => m.icons) }])`. Its force layout is fine up to ~10 boxes and tangles above that |
| A page with Mermaid 13 | The same call plus `await mermaid.registerPlugins([icons])` from `@mermaid-js/plugin-icons`. Boxes go on a grid from the arrow sides, so large diagrams come out clean. **Wrap the pack with `flattenGradients`** (below), or icons painted with gradients come out black |

The Mermaid 13 plugin drops gradients for safety (every `url(#…)` paint becomes `currentColor`). That hits most AWS icons in `logos`, plus Kotlin, Next.js and about 400 others. `assets/flatten-icon-gradients.mjs` swaps each gradient for the average color of its stops before the pack reaches Mermaid, so Lambda stays orange and S3 green. It bundles no icons; it only rewrites the pack you load:
```js
import mermaid from 'mermaid';
import { icons } from '@mermaid-js/plugin-icons';
import { flattenGradients } from './flatten-icon-gradients.mjs';

await mermaid.registerPlugins([icons]);
mermaid.registerIconPacks([{
  name: 'logos',
  loader: () => import('@iconify-json/logos').then((m) => flattenGradients(m.icons)),
}]);
```

The format has limits, so the exporter keeps to the topology:
- There is one connection point per side, and arrows sharing a side meet at one spot. Response arrows (`"style": "return"`) are left out, two arrows between the same boxes become one, and labels keep the verb without the protocol.
- There are no dashed lines, so async doesn't show.
- Arrow sides follow the Excalidraw layout. `R--L` means "same row" to Mermaid, so a box above or below gets a 90° pair (`R--T`) instead.

### Excalidraw: official icon libraries (`--library`)
The libraries at libraries.excalidraw.com are drawings people contributed. The catalog is MIT-licensed, but the artwork is the cloud vendors' trademarks. Their terms allow it in architecture diagrams; check them before redistributing. So the skill bundles none of them. The user downloads one and passes it in:

| Cloud | Library (author, last update) | File in excalidraw/excalidraw-libraries |
|---|---|---|
| AWS | AWS Architecture Icons (Anna Pastushko, 2024, 249 icons) | `libraries/childishgirl/aws-architecture-icons.excalidrawlib` |
| AWS serverless | AWS Serverless Icons v2 (Slobodan Stojanović, 2023) | `libraries/stojanovic/aws-serverless-icons-v2.excalidrawlib` |
| Azure | Azure Compute / Network / Storage / Containers / General (Gordon Howes, 2022) | `libraries/7demonsrising/azure-*.excalidrawlib` |
| Azure | Azure cloud services icons (Youri Tjang, 2022) | `libraries/youritjang/azure-cloud-services.excalidrawlib` |
| Google Cloud | Original Google Architecture Icons (Marcus Guidoti, 2022) | `libraries/mguidoti/original-google-architecture-icons.excalidrawlib` |
| Kubernetes | Kubernetes Icons Set (Lowess, 2022) | `libraries/lowess/kubernetes-icons-set.excalidrawlib` |

To get one: open https://libraries.excalidraw.com, find it and press **Download** (or take the file from github.com/excalidraw/excalidraw-libraries). Then:
```bash
python3 scripts/diagram_gen.py spec.json -o <name> --library aws-architecture-icons.excalidrawlib
```
- **Matching.** A box gets the item whose name appears in its `tech` ("ECS Fargate" → ECS, "Lambda nodejs20.x" → Lambda), preferring the first and then the longest match. Generic item names (Service, Task, Model, Instance…) never match. `"icon": "<item name>"` on a node forces one, and `"icon": false` turns it off. The generator prints which boxes got none.
- **Drawing.** The icon is drawn at the top of the box, 48 px, without the library's caption, and grouped with the box. The box grows to make room and the text moves to the bottom.
- **Spec field.** `"libraries": ["aws-architecture-icons.excalidrawlib"]`, with paths relative to the spec, does the same as the flag.

To place icons by hand instead, open the library in Excalidraw (Library panel → Browse libraries, or drag the `.excalidrawlib` file in) and drag the icons onto the boxes. Nothing else changes in the diagram.

## 5. Other formats (if the user asks)
- **PlantUML + C4-PlantUML**: `!include` `C4_Container.puml`; macros `Person`, `System`, `Container`, `ContainerDb`, `ContainerQueue`, `System_Boundary`, `Rel`, `SHOW_LEGEND()`.
- **Structurizr DSL**: one model → many views ("model-first" C4).
- **draw.io / diagrams.net** (`.drawio`): official AWS/Azure/GCP libraries; useful when the company requires official icons.
- **diagrams (Python, mingrammer)**: renders PNGs with cloud icons from code.
