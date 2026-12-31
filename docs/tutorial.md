# Tutorial: from zero to your first diagram

**English** · [Português (BR)](tutorial.pt-BR.md)

This guide shows how to install the skill, draw your first diagram of one of your systems, and keep the diagram up to date over time. It takes about 10 minutes.

## Contents
- [1. Install](#1-install)
- [2. Your first diagram](#2-your-first-diagram)
- [3. What you get](#3-what-you-get)
- [4. Open and edit the files](#4-open-and-edit-the-files)
- [5. Fix and evolve the diagram](#5-fix-and-evolve-the-diagram)
- [6. Requests that work well](#6-requests-that-work-well)
- [7. Tips](#7-tips)
- [8. Common problems](#8-common-problems)

## 1. Install

### In Claude Code (recommended inside a project)
Claude Code reads the repository's files directly, so the skill can build the diagram from your code.

```bash
git clone https://github.com/Thigovenc/system-design-diagram.git
cp -r system-design-diagram/system-design-diagram ~/.claude/skills/     # for every project
# or, for one project only:
cp -r system-design-diagram/system-design-diagram <your-project>/.claude/skills/
```

Start a new Claude Code session after copying it. The skill loads on its own when you ask for a diagram.

### In the Claude app (web or desktop)
Build the package and upload it under *Customize → Skills*:
```bash
cd system-design-diagram
zip -r system-design-diagram.skill system-design-diagram
```
In the app, the skill can't see your repository. Attach the files (for example `docker-compose.yml`), connect GitHub, or describe the system in words.

### Optional extras that improve the result
| What | Why | How |
|---|---|---|
| Python 3.11+ | generate the files | usually already installed |
| PyYAML | import `docker-compose.yml` and Kubernetes manifests | `pip install pyyaml` |
| Node.js + Playwright | the skill renders the diagram to PNG and **looks at the image** before delivering | install Node, then `pip install playwright && python3 -m playwright install chromium` |
| Excalidraw connector | draw straight into Excalidraw, no file | connect it in Claude's settings |
| Figma connector | generate straight into FigJam | connect it in Claude's settings |

Without Node and Playwright the skill still works: it checks the layout with the lint and says it skipped the image review.

## 2. Your first diagram

Open Claude Code at the root of your project and ask:

> Draw the system design of this system.

What happens behind the scenes:
1. **Reading the project.** If there's a `docker-compose.yml`, Kubernetes manifests or `terraform show -json` output, the importer drafts services, databases, queues and connections. Then the skill fills in from the code: URLs in `application.yml` and `.env.example`, HTTP clients, who publishes and who consumes messages.
2. **Picking the diagram.** "System design" becomes a C4 container diagram (level 2). If something essential is missing, it asks one question at most; the rest it assumes and lists as assumptions.
3. **Generating** the `.excalidraw` and `.mmd` files.
4. **Reviewing.** It renders, reads the lint (overlapping boxes, arrows crossing boxes, colliding labels), fixes and regenerates, up to three times.
5. **Delivering**, with a short summary and the list of assumptions.

No project at hand? Describe the system in words:

> Draw the system design: a mobile app calls an API Gateway, which routes to the order service (Java). The service stores orders in Postgres, uses Redis as a cache and publishes an event to Kafka. A Go worker consumes it and charges the customer through Stripe.

## 3. What you get

| File | What for |
|---|---|
| `<name>.excalidraw` | the editable drawing: boxes, arrows with label and protocol, boundaries, title and legend |
| `<name>.mmd` | the same diagram in Mermaid, for a README, PR, ADR, Notion or Confluence |
| `<name>.arch.mmd` | only if you ask for icons: a Mermaid diagram with each technology's icon |

The reply also includes:
- **3 to 5 lines** on what the diagram shows and the main flow;
- **the assumptions**, such as "I assumed the worker writes to the same Postgres". Read them carefully: this is where you correct what the code didn't make clear;
- **the suggested next zoom level**: a sequence diagram of the critical flow, the failure path, deployment or the data model.

## 4. Open and edit the files

**`.excalidraw`**
- In the browser: go to [excalidraw.com](https://excalidraw.com), menu → *Open*, and pick the file.
- In VS Code: install the *Excalidraw* extension and open the file in the editor.
- Move boxes, write notes and change colors freely. The skill keeps your changes when you ask for an update (see section 5).

**`.mmd`**
- On GitHub and GitLab: paste it into a ` ```mermaid ` block in any `.md` and they draw it.
- On [mermaid.live](https://mermaid.live): paste it to view it and export PNG or SVG.

A suggestion: keep both files in the repository, for example in `docs/architecture/`. The diagram then evolves with the code and shows up in PRs.

## 5. Fix and evolve the diagram

**Fix an assumption:** reply in plain language.
> The notification-worker doesn't write to Postgres; it only reads from the queue and calls SendGrid. Fix the diagram.

**Update after changing the system:** point to the existing file.
> I added a fraud-check service that the order service calls before charging. Update `docs/architecture/orders.excalidraw`.

When updating:
- existing boxes **stay where you dragged them**;
- notes, shapes and arrows you drew by hand **are kept**;
- only what's new is added and only what was removed goes away;
- the reply says what was added, removed and kept.

## 6. Requests that work well

| You want | Ask |
|---|---|
| An overview of the system | "Draw the system design of this repository." |
| How a request travels through the system | "Make the sequence diagram of checkout, including what happens when payment times out." |
| What runs in production | "Make the deployment diagram from the Terraform." (run `terraform show -json > tf.json` first) |
| What runs in the cluster | "Draw what's in the Kubernetes manifests in `k8s/`." |
| The system in its world, for business people | "Make the C4 context diagram: who uses the system and which external systems it talks to." |
| The data model | "Make the ER diagram of the order entities." |
| Interview practice | "Help me design a URL shortener as in a system design interview." |
| For slides | "Use the high-contrast theme." |
| With official AWS icons | "Use the AWS icons: I downloaded `aws-architecture-icons.excalidrawlib`." |
| In FigJam | "Generate it in FigJam." (needs the Figma connector) |

Ask in English or Portuguese: the diagram comes out in the language of the request.

## 7. Tips

- **Say who the diagram is for.** "For the product team" leads to a context diagram; "for the platform team" to a deployment one.
- **One diagram, one level.** If the drawing is too crowded, ask to split it: an overall container diagram plus a sequence diagram of the most important flow.
- **Use business names.** "The order service *publishes OrderPlaced*" beats "sends a message". The skill uses the verbs you use.
- **Always review the assumptions.** The code says who talks to whom, but not always *why*.

## 8. Common problems

| Problem | Fix |
|---|---|
| The skill wasn't used | Ask for it by name: "use the system-design-diagram skill". In Claude Code, check that the folder is at `~/.claude/skills/system-design-diagram/` (with `SKILL.md` inside) and start a new session |
| "pip install pyyaml" when importing | Install PyYAML: `pip install pyyaml` |
| `.tf` files aren't read | The importer reads `terraform show -json` output. Run `terraform show -json > tf.json` and point to `tf.json`, or let the skill read the HCL itself |
| "PNG review was skipped" | Node or Playwright is missing (see section 1). The diagram is the same, only without the visual check |
| Icons show as "?" in `.arch.mmd` | GitHub and GitLab don't load icon packs; use the regular `.mmd` there. For your own sites, see "Official icons" in [`formats.md`](../system-design-diagram/references/formats.md) |
| Black icons on Mermaid 13 | Register the pack with `flattenGradients` (same section of `formats.md`) |
| The drawing doesn't look right | Say what bothers you ("the queue ended up far from the worker", "split reads and writes"). The skill adjusts box positions and regenerates |
