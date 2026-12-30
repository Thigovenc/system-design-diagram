# Industry standards for architecture diagrams

A summary of the standards the industry uses. Treat it as the source of truth when deciding *what* to draw and *how* to label it.

## Contents
- [1. C4 model (Simon Brown): the most widely adopted standard for software architecture](#1-c4-model-simon-brown-the-most-widely-adopted-standard-for-software-architecture)
- [2. Azure Well-Architected Framework diagram catalog](#2-azure-well-architected-framework-diagram-catalog)
- [3. arc42: where each diagram goes in the documentation](#3-arc42-where-each-diagram-goes-in-the-documentation)
- [4. Cloud provider icons](#4-cloud-provider-icons)
- [5. Other reference notations](#5-other-reference-notations)

## 1. C4 model (Simon Brown): the most widely adopted standard for software architecture

C4 = Context, Containers, Components, Code. It is **notation-independent**: it doesn't require specific shapes or colors, but it does require everything to be explicit.

### Levels (progressive zoom)
| Level | Diagram | Question it answers | Typical elements | Audience |
|---|---|---|---|---|
| 1 | **System Context** | What is the system, who uses it and what does it talk to? | People, the system (black box), external systems | Everyone, including non-technical people |
| 2 | **Container** | Which apps, services and databases make up the system, and how do they communicate? | Web app, API, worker, database, queue, cache (each with its technology) | Developers, architects, ops |
| 3 | **Component** | How is one container organized inside? | Controllers, services, repositories, adapters | The container's developers |
| 4 | **Code** | Classes / tables | UML class diagrams, ERD | Rarely drawn by hand; generate it from the IDE |

In C4, a "container" is anything that runs or stores data separately (app, service, database, bucket, queue). It is **not** a Docker container.

### Supplementary diagrams
- **System Landscape**: many systems in the company and how they relate (enterprise view).
- **Dynamic**: one specific scenario with numbered steps (similar to a sequence/collaboration diagram).
- **Deployment**: how containers map onto infrastructure (nodes, regions, clusters, AZs).

### C4 notation rules (mandatory in this skill)
- A **title** on every diagram stating **type + scope**. Example: "Container diagram: Order System".
- A **legend/key** on every diagram explaining shapes, colors, borders, line styles and arrowheads, even when it looks obvious.
- **Every element** has a name, an **explicit type** (Person, Software System, Container, Component), a **technology** (for containers and components) and a **short description** of its responsibility.
- **Every line is one-way** and **labeled** with its intent, consistent with its direction. Avoid generic labels like "Uses".
- Relationships between containers (inter-process communication) state the **technology/protocol** (HTTPS/JSON, gRPC, AMQP, SQL/TCP).
- Colors are free, but **consistent** within and across diagrams; think about black-and-white printing and color blindness.
- Acronyms must be understood by the whole audience or explained in the legend.
- Test: does the diagram **stand on its own**, without narration?

### Official C4 review checklist (summarized)
**General**: Is there a title? Can you tell the type and scope? Is there a legend?
**Elements**: Does each one have a name? Is each one's type/level of abstraction clear? Can you tell what each one does? Is the technology clear (where relevant)? Are acronyms, colors, shapes, icons, border styles and sizes explained?
**Relationships**: Does every arrow have a label describing its intent? Does the label match the direction? Is the technology/protocol clear? Are acronyms, colors, arrowheads and line styles explained?

Sources: c4model.com (notation, checklist); InfoQ, "The C4 model for visualising software architecture".

## 2. Azure Well-Architected Framework diagram catalog

Microsoft lists the diagram types an architect uses and who they're for. Use it to pick the right diagram:

| Type | Shows | Audience |
|---|---|---|
| Context | The workload as a black box + personas, external systems, scope boundaries | Stakeholders |
| High-level / container | Main components, relationships, data flow, hosting | Executives, stakeholders |
| Block / functional | Capabilities as technology-agnostic blocks ("order queue") | Early domain modeling |
| Component | Concrete technologies and integration points ("bill of materials") | Developers |
| Deployment | Components mapped onto infrastructure/environments | DevOps |
| Data flow (DFD) | How data enters, is transformed, stored and leaves; batch vs streaming. The STRIDE variant adds trust boundaries | Data, security |
| Sequence | Time-ordered interactions for one use case, sync vs async | API design |
| User flow / journey | A persona's steps across interfaces and services | Product, UX |
| ERD | Entities, attributes, keys, cardinalities | Developers |
| Network | Segmentation, ingress/egress, east-west and north-south traffic | Security, incident response |
| State | States of an entity/workflow and the events that move between them | Developers |
| Flowchart / activity | Decision logic, branches | Runbooks, automation |
| Availability & resilience map | Redundancy, failover, RPO/RTO | DR, SLO reviews |
| Data residency map | Where data lives, replication, retention | Compliance |
| Identity & access flow | Authn/authz, token issuance, trust boundary changes | Security |

### Azure WAF best practices (adopted here)
- Use standard notations and recognized symbols.
- **Every line has an arrowhead.** Two-way communication = two flows, or one arrow annotated with request/response. **Avoid double-headed arrows**: point from the initiator (client) to the dependency (server).
- Label everything: icons, groups and relationships.
- Keep colors, capitalization, icons, sizes, line weights, arrowheads and borders consistent across the whole set.
- **Be accurate**: don't simplify to the point of misleading (e.g. don't draw a PaaS service inside a subnet when it's reached through a private endpoint).
- Metadata: title, description, last-updated date, author, version.
- Use official icons and names; don't recolor or distort logos; don't use a vendor logo for a generic concept.
- A legend explaining border and line semantics (e.g. solid = sync, dashed = async).
- Accessibility: enough contrast, and **never rely on color alone** (pair it with line/border patterns or text).
- **Layer, don't overload**: context → container → component/sequence for critical cases.
- Version the diagram source alongside the code.
- A minimal, purposeful set: don't create every type.

## 3. arc42: where each diagram goes in the documentation

A widely used 12-section template (especially in Europe). Mapping to C4:
| arc42 section | Diagram |
|---|---|
| 3. Context and Scope | System Context (C4 L1): business and technical context |
| 5. Building Block View | Container/Component (C4 L2/L3), hierarchical; "level 1 is your friend" |
| 6. Runtime View | Sequence / Dynamic for important scenarios, critical interfaces, errors |
| 7. Deployment View | Deployment diagram |
| 8. Cross-cutting Concepts | Concept diagrams (auth, logging, multi-tenancy) |
| 9. Architecture Decisions | ADRs (they can reference diagrams) |

## 4. Cloud provider icons

- **AWS**: use the official "AWS Architecture Icons" package (updated periodically). Its building blocks: service icons, resource icons, **groups** (AWS Cloud, Region, VPC, AZ, subnet, Auto Scaling group, each with its own icon, label and color) and arrows. Use an icon only for what it actually represents.
- **Azure**: official SVG icons in the Azure Architecture Center. Put the product name next to the icon; don't crop, rotate or distort it; don't use a Microsoft icon to represent your own product.
- **Google Cloud**: the official library at cloud.google.com/icons and the Architecture Diagramming Tool.

**This skill's rule**: in Excalidraw/Mermaid without an icon library, use **box + service name + technology** (e.g. "Orders DB [Database: Amazon RDS PostgreSQL]"). Icons complement the text; they never replace it. If the user wants official icons, suggest importing the provider's library into Excalidraw (libraries.excalidraw.com) or FigJam.

## 5. Other reference notations
- **UML 2** (sequence, state, activity, class): see `notation.md`.
- **Crow's foot / Information Engineering** for ERDs: see `notation.md`.
- **Enterprise Integration Patterns** (Hohpe & Woolf): the messaging vocabulary (channel, point-to-point, publish-subscribe, dead letter channel, message router, content-based router, splitter, aggregator, competing consumers, idempotent consumer, correlation identifier, request-reply).
- **BPMN** for business processes (only if the audience already knows it).
- **Diagrams as code**: Mermaid, PlantUML (C4-PlantUML), Structurizr DSL, `diagrams` (Python). Mermaid's C4 syntax is compatible with C4-PlantUML.
