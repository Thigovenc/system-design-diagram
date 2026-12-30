# Catalog: which diagram to draw and what goes in it

Choose by the **question** the diagram has to answer. If the user asks several questions, make one diagram per question.

## Contents
- [System Context (C4 L1)](#system-context-c4-l1)
- [Container (C4 L2) / interview high-level design](#container-c4-l2--interview-high-level-design)
- [Component (C4 L3)](#component-c4-l3)
- [Sequence / Dynamic](#sequence--dynamic)
- [Deployment](#deployment)
- [Data flow (DFD) / security](#data-flow-dfd--security)
- [State](#state)
- [ERD](#erd)
- [Flowchart (decision / runbook)](#flowchart-decision--runbook)
- [System design patterns and how to draw them](#system-design-patterns-and-how-to-draw-them)
- [Back-of-the-envelope estimates](#back-of-the-envelope-estimates)


| The user asks… | Diagram | Preferred format |
|---|---|---|
| "What is the system and what does it talk to?" | System Context (C4 L1) | Excalidraw / Mermaid flowchart or C4Context |
| "Which services, databases and queues exist, and how do they connect?" | Container (C4 L2) / high-level design | Excalidraw / Mermaid flowchart |
| "How is this service organized inside?" | Component (C4 L3) | Excalidraw / Mermaid flowchart |
| "What happens when the user does X?" | Sequence or Dynamic | Excalidraw sequence / Mermaid sequenceDiagram |
| "Where does this run?" (regions, AZs, cluster) | Deployment | Excalidraw with nested boundaries |
| "Where does the data go / where is it stored?" | Data flow (DFD) | Excalidraw with `data` arrows and trust boundaries |
| "Which states does an order go through?" | State | Mermaid stateDiagram-v2 |
| "How do the tables relate?" | ERD | Mermaid erDiagram |
| "What's the decision logic / runbook?" | Flowchart | Mermaid flowchart TD |
| "What if the region / the database goes down?" | Resilience map | Excalidraw: replicas, failover (`data` arrows), RPO/RTO in notes |
| "How does login / the token work?" | Identity flow (sequence) | Excalidraw sequence / Mermaid sequenceDiagram |

---

## System Context (C4 L1)
- Center: **the system** as a single box (`kind: system`).
- Around it: people (`person`) and external systems (`external`).
- Arrows: what each one does with the system, in business language ("Places orders", "Sends email notifications").
- No internal technology, no databases.

## Container (C4 L2) / interview high-level design
Expected elements, left to right:
1. Actors and clients (web, mobile, partners).
2. Edge: DNS/CDN, load balancer, API gateway (auth, rate limiting).
3. Services (one per responsibility), workers/consumers.
4. Async: queues/topics.
5. Data: databases (mark primary/replica when relevant), cache, object storage, search.
6. External: payments, email, identity.

Put the system (or VPC) boundary around what you own. Label arrows with verb + protocol; number the main flow.

## Component (C4 L3)
- Boundary = the container being zoomed into.
- Components: controllers/handlers, services/use cases, repositories/gateways, adapters, messaging clients.
- Around it (outside the boundary): the neighboring containers those components talk to.

## Sequence / Dynamic
- Participants in the order they join the flow (left → right).
- Messages carry the operation name and the data that matters (`POST /orders {items}`, `SELECT ... FOR UPDATE`).
- Mark idempotency, transactions and retries with notes.
- Draw the happy path; then, if asked, the error path with `alt` / `opt` / `loop` fragments.

```json
{"fragment": "alt", "label": "payment approved",
 "messages": [{"from": "orders", "to": "gw", "label": "201 Created", "style": "return"}],
 "else": [{"label": "declined",
           "messages": [{"from": "orders", "to": "gw", "label": "402", "style": "return"}]}]}
```

## Deployment
- Nested boundaries: Cloud > Region > VPC > AZ > Subnet (or Cluster > Namespace > Pod), with `"parent"` in the spec.
- Container instances inside the nodes; show replicas (`x3`), autoscaling, and managed services outside the subnet when they're reached through an endpoint.
- Be accurate: don't put a PaaS service inside a subnet it isn't in.
- Full example: `examples/deployment-multi-az.json` in the repository.

## Data flow (DFD) / security
- External sources → processes → stores → sinks.
- Data classification in the labels (PII, PCI).
- Dashed trust boundaries (internet ↔ DMZ ↔ internal network) for STRIDE.
- Mark batch vs streaming.

## State
```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> PAID: PaymentConfirmed
    CREATED --> CANCELLED: PaymentFailed / timeout 15min
    PAID --> SHIPPED: Shipped
    SHIPPED --> DELIVERED: Delivered
    DELIVERED --> [*]
    CANCELLED --> [*]
```

## ERD
```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ ORDER_ITEM : contains
    PRODUCT ||--o{ ORDER_ITEM : "appears in"
    ORDER {
        uuid id PK
        uuid customer_id FK
        string status
        timestamp created_at
    }
```

## Flowchart (decision / runbook)
```mermaid
flowchart TD
    A[Alert: p99 > 500ms] --> B{5xx errors up?}
    B -- Yes --> C[Check recent deploy]
    B -- No --> D{DB CPU > 80%?}
    D -- Yes --> E[Check slow queries / scale replica]
    D -- No --> F[Check external dependency]
```

---

## System design patterns and how to draw them

Use these ready-made "blocks" when building a high-level design. Each one has a canonical way of showing up in the drawing.

| Pattern | How to draw it |
|---|---|
| **Cache-aside** | Service → Cache (`Reads`), Service → DB (`Reads on cache miss`), Service → Cache (`Populates`). A note with TTL/invalidation |
| **Read replicas** | Service → primary DB (`Writes`), Service → replica DB (`Reads`), primary → replica with a `data` arrow (`Async replication`) |
| **Sharding / partitioning** | Router/service → N stacked `DB shard 0..N` boxes; a note with the shard key |
| **CDN + object storage** | Client → CDN (`GET /assets`), CDN → Storage (`Origin fetch on miss`) |
| **Load balancer + autoscaling** | LB → a service box labeled `x N (autoscaling)`, or 2–3 identical boxes in an "Auto Scaling group" boundary |
| **Rate limiting** | On the gateway: description `Rate limit: token bucket`, with a Cache (Redis) connected to the gateway |
| **Queue to decouple / level load** | Service → Queue (`async`), Queue → Worker(s) (`async`, "competing consumers") |
| **Pub/sub / fan-out** | Producer → Topic → several consumers (each with its own label) |
| **Transactional outbox** | Service → DB (`Writes entity + outbox in one transaction`), Relay/CDC → DB (`Reads outbox`), Relay → Topic (`Publishes`) |
| **CQRS** | Write model (service + write DB) → Topic → Projector → Read DB; Query service reads from the Read DB |
| **Saga (orchestrated)** | Orchestrator in the center → steps in each service; compensation arrows as `return`, labeled `Compensates: ...` |
| **DLQ / retry** | Consumer → DLQ (`async`, "After 3 attempts"); a note with exponential backoff. In a sequence: a `loop` fragment |
| **Idempotency** | `Idempotency-Key` label on the incoming arrow; a key table/cache connected to the service |
| **Fan-out on write (feed)** | Post service → Topic → Fan-out worker → per-user timeline cache |
| **Search index** | DB → CDC/Indexer (`data`) → Search (Elasticsearch/OpenSearch); Query service → Search |
| **WebSocket / realtime** | Client ↔ WS gateway as two arrows (`Sends`, `Pushes events`); Pub/Sub between instances |
| **Multi-region active-passive** | Two region boundaries; DNS/Global LB → active region; `data` replication to the passive one; RPO/RTO note |
| **Circuit breaker / bulkhead** | A note on the arrow to the external dependency: `CB: 50% errors in 10s → open` |

## Back-of-the-envelope estimates
Put them in a **note** (`kind: note`) in the top-right corner of the high-level design, or in a separate panel:
`DAU 10M · 100M req/day · ~1.2k RPS avg · ~5k RPS peak · read:write 10:1 · 1 KB/record → ~100 GB/year`.
