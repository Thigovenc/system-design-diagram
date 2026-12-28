# Interview / design review mode

When the user is preparing for a system design interview, or running a design review, the diagrams follow a script. The common frameworks (Alex Xu's "4 steps", RESHADED, Exponent, Hello Interview) converge on the same flow.

## Standard flow (~45 min) and what to draw at each step

| Step | Time | What to produce |
|---|---|---|
| 1. Requirements | 5–7 min | A note/panel: **functional** requirements (3–5 bullets) and **non-functional** ones (latency, availability, consistency, scale, durability). Explicitly out of scope |
| 2. Estimates | ~5 min | A note with DAU, average/peak RPS, read:write ratio, data size per year, bandwidth. Round numbers; show the math |
| 3. API / interface | ~5 min | A list of endpoints (`POST /orders`, `GET /orders/{id}?cursor=`) or events. Remember pagination and idempotency |
| 4. Data model | ~5 min | A small ERD or entity table + the database choice (and why) |
| 5. High-level design | 10–15 min | A **container diagram** with numbered write and read paths. Cover the whole system before going deep |
| 6. Deep dive | 10–20 min | 2–3 critical points: a **sequence** of the hardest flow (with `alt`/`loop` for failure and retries) + zoomed-in diagrams (sharding, cache, queue) |
| 7. Trade-offs and bottlenecks | ~5 min | Notes on the diagram: SPOFs, hot partitions, eventual consistency, cost; and what would change at 10x scale |

## Single-board interview layout
```
┌──────────────────────────┬─────────────────────────────┐
│ Requirements (F / NF)    │ Estimates                   │
├──────────────────────────┼─────────────────────────────┤
│ API                      │ Data model                  │
├──────────────────────────┴─────────────────────────────┤
│ High-level design (container, numbered flow)           │
├────────────────────────────────────────────────────────┤
│ Deep dives (sequence / zoom)  │ Trade-offs & bottlenecks│
└────────────────────────────────────────────────────────┘
```
In Excalidraw, use frames or dashed rectangles as sections, each with a title.

## Tips every framework shares
- Write the requirements down and come back to them to justify decisions.
- Draw a simple version that works first; then scale it.
- Show arrows for **both reads and writes**.
- Don't go deep into one component before covering the whole system.
- Say trade-offs out loud and write them on the diagram ("Chose Cassandra: high write throughput, key lookups; we lose joins").
- Seniority signals: cursor pagination, idempotency, backpressure, observability, failure modes, cost.

## Questions the skill can ask to complete the drawing (at most one at a time)
- What scale is expected (users / RPS)?
- Do reads or writes dominate?
- Is strong consistency needed anywhere (payments, inventory)?
- Any latency or region requirements?
- Is there already a stack in place (cloud, language, database)?
