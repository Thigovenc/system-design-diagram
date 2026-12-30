# The skill's visual language

The single source of these conventions. Colors, shapes and line styles live in `assets/palette.json` (a test keeps this table and that file in sync); type labels and legend text live in `I18N` in `scripts/diagram_gen.py`. For slides or low-vision readers use `assets/palette-high-contrast.json`.

## Contents
- [1. Elements (kind → shape, color, border)](#1-elements-kind--shape-color-border)
- [2. Relationships (arrows)](#2-relationships-arrows)
- [3. Groupings (boundaries)](#3-groupings-boundaries)
- [4. Layout](#4-layout)
- [5. Sequence diagrams (UML 2)](#5-sequence-diagrams-uml-2)
- [6. ERD: crow's foot (Information Engineering)](#6-erd-crows-foot-information-engineering)
- [7. State diagrams](#7-state-diagrams)
- [8. Messaging vocabulary (Enterprise Integration Patterns)](#8-messaging-vocabulary-enterprise-integration-patterns)
- [9. Accessibility and readability](#9-accessibility-and-readability)

## 1. Elements (kind → shape, color, border)

Color signals **role**; it is never decoration. Every element also carries its type as text (`[Database: PostgreSQL]`), so the diagram stays readable in black and white and for color-blind readers.

| kind | Shape | Fill | Border | Type label (en / pt-BR) | Use for |
|---|---|---|---|---|---|
| `person` | ellipse | `#d0bfff` purple | solid | Person / Pessoa | Human user, actor, persona |
| `client` | rectangle | `#a5d8ff` blue | solid | Client / Cliente | Web app, mobile app, SPA, CLI |
| `gateway` / `lb` / `cdn` | rectangle | `#99e9f2` cyan | solid | Gateway / Load Balancer / CDN | Edge: API gateway, LB, CDN, WAF, ingress |
| `service` / `worker` / `function` | rectangle | `#b2f2bb` green | solid | Service / Worker / Function | Logic: APIs, microservices, consumers, lambdas |
| `component` | rectangle | `#d3f9d8` light green | solid | Component | Parts inside a container (C4 L3) |
| `database` / `storage` | **cylinder** | `#ffec99` yellow | solid | Database / Object Storage | Persistence |
| `search` | rectangle | `#ffec99` yellow | solid | Search Index | Elasticsearch, OpenSearch |
| `cache` | rectangle | `#ffd8a8` orange | solid | Cache | Redis, Memcached |
| `queue` / `topic` | rectangle | `#ffc9c9` light red | solid | Queue / Topic / Stream | SQS, RabbitMQ, Kafka, Pub/Sub |
| `external` | rectangle | `#e9ecef` gray | **dashed** | External System | Outside your control (Stripe, Auth0, another team's legacy system) |
| `system` | rectangle | `#a5d8ff` blue | solid | Software System | Black box in C4 L1 |
| `decision` | diamond | `#fff3bf` | solid | Decision | Flowcharts only |
| `note` | rectangle | `#fff9db` | dotted | Note | Annotation, assumption, trade-off |

In Excalidraw the cylinder is a rectangle plus an ellipse "lid", grouped so they move together. In Mermaid, persistence becomes a cylinder `[(...)]`, queues a parallelogram `[/.../]` and people a stadium `([...])`.

Boxes grow to fit their text, so long names and descriptions never overflow.

### Element text (C4 style)
```
<Name>
[<Type>: <Technology>]
<Short responsibility, ≤ 8 words>
```
Example: `Order Service` / `[Service: Java / Spring]` / `Creates and queries orders`.

## 2. Relationships (arrows)

| style | Line | Head | Meaning |
|---|---|---|---|
| `sync` | solid | arrow | Synchronous call; the caller waits (HTTP, gRPC, SQL) |
| `async` | **dashed** | arrow | Message/event with no waiting (publish, enqueue, fired webhook) |
| `return` | dotted | arrow | Response/return (use only when the return matters: sequences, meaningful payloads) |
| `data` | solid | triangle | Bulk data flow: replication, CDC, ETL, stream into a data lake |

Rules:
1. **One direction per arrow**, from the **initiator to the dependency**. No double-headed arrows.
2. **Label = verb + object**, protocol in brackets: `Publishes OrderCreated [Kafka/Avro]`, `POST /orders [HTTPS/JSON]`, `Reads balance [SQL/TCP]`. Never just "uses".
3. **Number** the steps (`1.`, `2.`…) when the diagram tells a story (request flow, dynamic diagram). Don't number structural relationships.
4. Different read and write paths? Make two diagrams or use separate numbering (`W1..Wn`, `R1..Rn`).
5. Don't route arrows across boxes; reposition nodes (`layer`/`row` in the spec). The generator draws right-angled elbow arrows, gives each one its own vertical lane between columns, spreads arrows that share a side of a box, and routes around boxes when a direct path would cross one. Arrows arriving at a cylinder from above attach to its lid.

## 3. Groupings (boundaries)

- A **dashed** gray rectangle behind the elements, with the name in the top-left corner and the type in brackets: `AWS · us-east-1 · VPC [Deployment boundary]`, `Order System [Software System]`, `Payments team [Ownership]`.
- Common types: software system (C4 L2), bounded context (DDD), cloud account/region/VPC/AZ/subnet (deployment), cluster/namespace (Kubernetes), trust boundary (security, DFD/STRIDE), owning team.
- Nest at most 2–3 levels (Region > VPC > AZ/Subnet) with `"parent"` in the spec. Deeper than that → a separate deployment diagram.

## 4. Layout

- **Left-to-right flow**: actors → edge (CDN/LB/gateway) → services → async (queues/topics) → data → external systems on the right. Sequence diagrams: time goes top to bottom.
- Elements at the same level of abstraction aligned in columns; size carries no meaning unless the legend says so.
- 5–15 elements per diagram. More than ~20 → split by zoom level or by scenario.
- External and third-party systems on the right edge (or the left, if they are callers).

## 5. Sequence diagrams (UML 2)

| Element | Notation |
|---|---|
| Participant | Box at the top + dashed vertical lifeline; a human actor is an ellipse |
| Synchronous message | Solid line, **filled** head (`->>` in Mermaid) |
| Asynchronous message | Open head (`-)` in Mermaid); this skill also dashes the line in Excalidraw to make it obvious |
| Return | Dotted line (`-->>`). Optional when obvious |
| Self-call | An arrow that leaves and comes back to the same lifeline |
| Activation | Thin bar on the lifeline while it processes. The generator draws it from a sync call to the callee's last return to the caller (Mermaid `+`/`-`) |
| Fragments | `alt` (if/else), `opt` (if), `loop`, `par` (parallel), `critical`, `break`. A frame with a tag in the top-left corner; `else`/`and` sections split by a dashed line |
| Note | `Note over X: text` |

Message labels sit **above** the line, UML style. Use `autonumber`. One diagram = one scenario (happy path), and if needed another one for the failure path (timeout, retry, DLQ, compensation), or both in one diagram with `alt`.

## 6. ERD: crow's foot (Information Engineering)

The symbol closest to the entity = **maximum**; the other one = **minimum**.
| Symbol | Meaning | Mermaid |
|---|---|---|
| bar + bar (‖) | exactly one | `||` |
| circle + bar (o‖) | zero or one | `|o` / `o|` |
| circle + crow's foot | zero or many | `o{` / `}o` |
| bar + crow's foot | one or many | `|{` / `}|` |

Solid line = identifying relationship; dashed = non-identifying (`..` in Mermaid). Entities in the singular (`ORDER`, `CUSTOMER`). Show PKs and FKs.

## 7. State diagrams

States = rounded rectangles; start `[*]`; end `[*]`; transition = `event [guard] / action`. Highlight terminal and compensation states (e.g. `PAYMENT_FAILED → CANCELLED`).

## 8. Messaging vocabulary (Enterprise Integration Patterns)

Use the canonical names in labels so readers recognize the pattern:
point-to-point channel (queue), publish-subscribe channel (topic), **dead letter channel** (DLQ), competing consumers, idempotent consumer, message router / content-based router, splitter, aggregator, request-reply, correlation identifier, guaranteed delivery, channel adapter (CDC), message bus.

Typical drawing: `Producer → [Topic] → Consumer A / Consumer B` with `async` arrows; the DLQ as a separate `queue` connected to the consumer, labeled `Fails after N retries`.

## 9. Accessibility and readability
- Contrast: black text (`#1e1e1e`) on pastel fills.
- Never encode meaning in color alone: the type is in the text; sync and async differ by line pattern.
- Labels ≥ 14 px; titles 28–32 px.
- Abbreviations (PSP, CDC, DLQ) → explain them in the legend or spell them out once.
