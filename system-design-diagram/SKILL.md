---
name: system-design-diagram
description: Turns a system design idea (described in words, code or notes) into clear, market-standard diagrams (C4, sequence, deployment, ERD, state) for Excalidraw, FigJam or Mermaid. Use when asked to draw, sketch or diagram an architecture, flow or system design, including interview prep.
---

# System Design Diagram

Goal: take the idea in the user's head ("I have an API that takes orders, drops them on a queue and a worker processes them…") and deliver a diagram another engineer understands in 10 seconds. Follow the standards the industry uses: C4 model, UML, crow's foot, Enterprise Integration Patterns, and the AWS, Azure and Google Cloud diagramming guides.

Files in this skill (read on demand, not all at once):
- `references/notation.md`: the **visual language** (shapes, colors, arrows, boundaries, UML sequence, ERD, EIP). Read it before every drawing.
- `references/diagram-catalog.md`: which diagram answers which question, plus system design patterns (cache-aside, outbox, CQRS, saga, DLQ…) and how to draw each one.
- `references/formats.md`: Excalidraw (connector and JSON), FigJam (Figma connector / Mermaid), Mermaid, PlantUML.
- `references/spec-format.md`: the generator's JSON spec.
- `references/standards.md`: C4, the Azure WAF diagram catalog, arc42, cloud icons. Read it when you need to justify a choice or the user asks for "industry standard".
- `references/interview-mode.md`: playbook for interviews and design reviews.
- `scripts/diagram_gen.py`: JSON spec → `.excalidraw` + `.mmd`, with layout, legend, bindings and validation. Also updates an existing file (`--base`).
- `scripts/render_png.py`: layout lint + PNG render with the real Excalidraw engine, to review the result before delivering.
- `assets/example-*.json`: example specs, in English and Brazilian Portuguese (`*.pt-BR.json`).
- `assets/palette*.json`: color themes (`default`, `high-contrast`); copy one to make a brand theme.

## Workflow

**New diagram or an existing one?** If the user points at an existing `.excalidraw` (or says "update", "add X to the diagram"), follow **Updating an existing diagram** below instead of drawing from scratch.

### 1. Understand before drawing
Extract from the user's text, code or repo:
- **Actors / entry points**: users, apps, partner systems, cron jobs.
- **Containers**: services, APIs, workers, gateways, load balancers, CDN.
- **Data**: databases (which one), cache, object storage, search.
- **Async**: queues, topics, streams.
- **External systems**: anything the user doesn't own (payments, email, identity provider).
- **Flows**: who calls whom, sync or async, protocol, and the **happy path**.
- **Boundaries**: system, VPC/region/AZ, bounded context, owning team.

If something essential is missing, ask **at most one question**. Otherwise assume the most reasonable option and **list your assumptions** when you deliver.

When the user shares code, find the components in the code itself:
- **Infrastructure files first.** For a `docker-compose.yml`, Kubernetes manifests (file or folder) or `terraform show -json` output, draft the spec with `python3 scripts/import_spec.py <path> -o spec.json [--lang pt-BR]`. Read the ASSUMPTIONS it prints, fix them in the spec (publish vs consume, labels, missing flows), then go on to step 4. For `.tf` sources, ask the user for `terraform show -json` or read the HCL yourself. See "Importing" in `references/spec-format.md`.
- `application.yml` / `.env.example` (database and broker URLs);
- HTTP clients, message producers and consumers, controller routes.

### 2. Pick the diagram(s)
Use the table in `references/diagram-catalog.md`. Rule: **one diagram per question**. Typical zoom path: Context → Container → (Component | Sequence of the critical flow | Deployment).

For interviews or design reviews, follow `references/interview-mode.md`.

### 3. Apply the visual language (summary of `notation.md`)
- **Title with type + scope**, and a subtitle with level, version and date. Example: "Container diagram: Order System".
- **Always a legend.**
- Every element: **name + [Type: Technology] + short description**.
- Color = role: person purple, client blue, edge cyan, service green, data yellow (databases as cylinders), cache orange, queue light red, external gray and dashed. Never color alone: the type is also in the text.
- Arrows go **one way**, from the initiator to the dependency, **labeled verb + object [protocol]**. Solid = sync; **dashed = async**; dotted = return; triangle head = data flow / replication.
- Number the steps when the diagram tells a flow.
- Flow goes **left to right** (sequence diagrams: top to bottom). External systems on the edge.
- 5–15 elements. More than ~20 → split.
- Dashed boundaries for system, VPC, region, AZ, bounded context, team. Nest them with `parent` (Region > VPC > AZ), at most 2–3 levels.

### 4. Produce the right format
See `references/formats.md`. Connector tools are named `Server:tool` below; some clients show them with a prefix instead (e.g. `mcp__excalidraw__create_view`), so match on the tool name. Quick decision:
1. **Excalidraw connector available** → call `Excalidraw:read_me` first, then draw with `Excalidraw:create_view` (and `Excalidraw:export_to_excalidraw` for a shareable link), using the conventions above.
2. **Figma connector available and the user wants FigJam** → write Mermaid and call `Figma:generate_diagram`. Supported: flowchart, sequenceDiagram, stateDiagram-v2, erDiagram. **No emojis**. Native C4 isn't supported, so use flowchart + subgraph. If the Mermaid comes from `diagram_gen.py`, generate it with `--mermaid-layout none` (FigJam lays it out itself). To iterate, reuse the `fileKey`.
3. **No connector** → write the spec (`references/spec-format.md`) and run:
   ```bash
   python3 scripts/diagram_gen.py spec.json -o <name>
   ```
   This writes `<name>.excalidraw` (open at excalidraw.com → Open, or drag the file in) and `<name>.mmd` (Mermaid for README/PR/FigJam/mermaid.live). The script validates the file and fails on broken references.
   - Set `"lang"` in the spec to the user's language: `"en"` (default) or `"pt-BR"`. It translates the legend and type labels; you write the node and arrow labels in that language yourself.
   - Sequence specs support `alt` / `opt` / `loop` / `par` / `critical` / `break` fragments; activation bars are drawn automatically from sync calls and their returns.
   - Arrows are right-angled (Excalidraw elbow arrows) by default; `"arrows": "straight"` for diagonal lines.
   - `"palette": "high-contrast"` for slides/projectors, or a path to a brand palette JSON.
   - Official icons only when the user asks for them: `--library <file>.excalidrawlib` puts the AWS/Azure/GCP icon on each box, and `--icons logos` adds a Mermaid architecture diagram with icons. See "Official icons" in `references/formats.md` for which library to download and where icons render.
4. **Target is documentation in a repo** → Mermaid in a code block (or C4-PlantUML / Structurizr if the repo already uses them).

Types the generator doesn't cover (ERD, state, decision flowcharts, native C4): write Mermaid directly, using the examples in `diagram-catalog.md` and `formats.md`.

### 5. Render and review (loop until clean, at most 3 passes)
For every `.excalidraw` you produced:
```bash
python3 scripts/render_png.py <name>.excalidraw
```
1. Read the **layout lint** it prints (overlapping boxes, text overflow, arrows crossing boxes or running on top of each other, colliding labels). Each line says what to change in the spec.
2. If it rendered `<name>.png`, **open the image and look at it** against the checklist below. The picture catches what the lint can't: a confusing flow, a crowded corner, labels too close to read.
3. Fix the spec (`layer`/`row`, shorter labels, split the diagram), regenerate, and run it again.

If the PNG can't be rendered (no Node/Playwright), the script says what's missing and still prints the lint; rely on the lint and tell the user the PNG review was skipped. The first render installs the renderer into `~/.cache` (~20 s).

### 6. Review checklist (C4 + Azure WAF)
- [ ] Does the title state type and scope? Is there a legend?
- [ ] Does every element have a name, type, technology (when relevant) and responsibility?
- [ ] Does every arrow go one way, with a specific label (never just "uses") and a protocol between containers?
- [ ] Are sync and async visibly different, and not only by color?
- [ ] Is the whole diagram at one level of abstraction (no class next to a system)?
- [ ] Can you follow the main flow just by looking at it?
- [ ] No overlapping boxes, no arrows crossing through boxes?
- [ ] Does each component appear only once?
- [ ] Is it accurate, not misleading (e.g. a PaaS drawn inside a subnet it isn't in)?
- [ ] Are acronyms explained?
- [ ] Did you run `--validate` (when you produced `.excalidraw`)?

### 7. Deliver
- Send the files (`.excalidraw` and `.mmd`) or the connector link.
- Write **3–5 lines**: what the diagram shows and the main flow in one sentence.
- List your **assumptions** ("I assumed the worker writes to the same Postgres") so the user can correct them.
- Offer **the next zoom level**: a sequence of the critical flow, the failure path (timeout, retry, DLQ, compensation), deployment or ERD.

## Updating an existing diagram
1. List what's in the file: `python3 scripts/diagram_gen.py --list-nodes old.excalidraw` (ids, shapes, labels; `generated=no` means hand-made).
2. Write the spec for the **new** state, reusing those **ids** for boxes that stay; new boxes get new ids; drop removed ones.
3. Generate on top of the old file:
   ```bash
   python3 scripts/diagram_gen.py spec.json -o <same-name> --base old.excalidraw
   ```
   Existing boxes keep the position (and any larger size) the user gave them; new boxes are placed clear of them; elements the user added by hand (notes, shapes, arrows) are kept, minus references to removed boxes. Arrows, boundaries, title and legend are recomputed.
4. Render and review (step 5). If the user's layout now collides with new boxes, say so instead of silently moving their boxes.
5. When delivering, say what was added, removed and kept.

Sequence diagrams are always re-laid out from the message order; `--base` doesn't apply to them.

## Principles
- A diagram is communication, not art: clarity over looks.
- Accuracy over simplification: don't hide a component that changes behavior (queue, cache, replica).
- Consistency across diagrams of the same system: same name, color and relative position for the same element.
- Answer in the user's language (labels included), but keep technical and product names as they are (Kafka, PostgreSQL, API Gateway).
