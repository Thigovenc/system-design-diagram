# Catálogo: qual diagrama desenhar e o que colocar nele

Escolha pela **pergunta** que o diagrama precisa responder. Se o usuário fizer várias perguntas, gere um diagrama por pergunta.

| Pergunta do usuário | Diagrama | Formato preferido |
|---|---|---|
| "O que é o sistema e com quem ele fala?" | System Context (C4 L1) | Excalidraw / Mermaid flowchart ou C4Context |
| "Quais serviços, bancos e filas existem e como se conectam?" | Container (C4 L2) / high-level design | Excalidraw / Mermaid flowchart |
| "Como esse serviço é organizado por dentro?" | Component (C4 L3) | Excalidraw / Mermaid flowchart |
| "O que acontece quando o usuário faz X?" | Sequence ou Dynamic | Mermaid sequenceDiagram / Excalidraw sequence |
| "Onde isso roda?" (regiões, AZs, cluster) | Deployment | Excalidraw com boundaries aninhados |
| "Por onde os dados passam / onde ficam?" | Data-flow (DFD) | Excalidraw com setas `data` e trust boundaries |
| "Quais estados um pedido passa?" | State | Mermaid stateDiagram-v2 |
| "Como as tabelas se relacionam?" | ERD | Mermaid erDiagram |
| "Qual a lógica de decisão / runbook?" | Flowchart | Mermaid flowchart TD |
| "E se cair a região/o banco?" | Resilience map | Excalidraw: réplicas, failover (setas `data`), RPO/RTO em notas |
| "Como é o login/token?" | Identity flow (sequence) | Mermaid sequenceDiagram |

---

## System Context (C4 L1)
- Centro: **o sistema** como uma única caixa (`kind: system`).
- Em volta: pessoas (`person`) e sistemas externos (`external`).
- Setas: o que cada um faz com o sistema, em linguagem de negócio ("Faz pedidos", "Envia notificação por e-mail").
- Sem tecnologia interna, sem bancos.

## Container (C4 L2) / High-level design de entrevista
Elementos esperados, da esquerda para a direita:
1. Atores e clientes (web, mobile, parceiros).
2. Borda: DNS/CDN, load balancer, API gateway (auth, rate limit).
3. Serviços (um por responsabilidade), workers/consumers.
4. Assíncrono: filas/tópicos.
5. Dados: bancos (indique primário/réplica se relevante), cache, object storage, search.
6. Externos: pagamento, e-mail, identidade.
Boundary do sistema (ou da VPC) ao redor do que é seu.
Setas com verbo + protocolo; numere o fluxo principal.

## Component (C4 L3)
- Boundary = o container sendo detalhado.
- Componentes: controllers/handlers, services/use cases, repositories/gateways, adapters, clientes de mensageria.
- Ao redor (fora do boundary): os containers vizinhos com que esses componentes falam.

## Sequence / Dynamic
- Participantes na ordem em que entram no fluxo (esquerda → direita).
- Mensagens com nome da operação e dados relevantes (`POST /orders {items}`, `SELECT ... FOR UPDATE`).
- Marque idempotência, transações e retries com notas.
- Faça o happy path; depois, se pedido, o fluxo de erro com `alt`/`opt`/`loop`.

## Deployment
- Boundaries aninhados: Cloud > Region > VPC > AZ > Subnet (ou Cluster > Namespace > Pod).
- Instâncias de containers dentro dos nós; indique réplicas (`x3`), autoscaling, managed services fora da subnet quando acessados por endpoint.
- Seja preciso: não coloque PaaS dentro de subnet se não estiver lá.

## Data-flow (DFD) / segurança
- Fontes externas → processos → armazenamentos → sinks.
- Classificação dos dados nos rótulos (PII, PCI).
- Trust boundaries tracejados (internet ↔ DMZ ↔ rede interna) para STRIDE.
- Indique batch vs streaming.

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

## Flowchart (decisão / runbook)
```mermaid
flowchart TD
    A[Alerta: p99 > 500ms] --> B{Erro 5xx subiu?}
    B -- Sim --> C[Checar deploy recente]
    B -- Não --> D{CPU do DB > 80%?}
    D -- Sim --> E[Ver slow queries / escalar réplica]
    D -- Não --> F[Checar dependência externa]
```

---

## Padrões de system design e como desenhá-los

Use estes "blocos" prontos ao montar um high-level design. Cada um tem um jeito canônico de aparecer no desenho.

| Padrão | Como desenhar |
|---|---|
| **Cache-aside** | Service → Cache (`Lê`), Service → DB (`Lê em cache miss`), Service → Cache (`Popula`). Nota com TTL/invalidação |
| **Read replicas** | Service → DB primário (`Escreve`), Service → DB réplica (`Lê`), primário → réplica com seta `data` (`Replicação assíncrona`) |
| **Sharding / particionamento** | Router/service → N caixas `DB shard 0..N` empilhadas; nota com a shard key |
| **CDN + object storage** | Client → CDN (`GET /assets`), CDN → Storage (`Origin fetch em miss`) |
| **Load balancer + autoscaling** | LB → caixa de service com rótulo `x N (autoscaling)` ou 2–3 caixas iguais num boundary "Auto Scaling group" |
| **Rate limiting** | No gateway: descrição `Rate limit: token bucket`, com Cache (Redis) ligado ao gateway |
| **Fila para desacoplar / nivelar carga** | Service → Queue (`async`), Queue → Worker(s) (`async`, "competing consumers") |
| **Pub/sub / fan-out** | Producer → Topic → vários consumers (cada um com seu próprio rótulo) |
| **Transactional outbox** | Service → DB (`Grava entidade + outbox na mesma transação`), Relay/CDC → DB (`Lê outbox`), Relay → Topic (`Publica`) |
| **CQRS** | Write model (service + DB de escrita) → Topic → Projector → Read DB; Query service lê do Read DB |
| **Saga (orquestrada)** | Orchestrator no centro → passos em cada serviço; setas de compensação em `return` com rótulo `Compensa: ...` |
| **DLQ / retry** | Consumer → DLQ (`async`, "Após 3 tentativas"); nota com backoff exponencial |
| **Idempotência** | Rótulo `Idempotency-Key` na seta de entrada; tabela/cache de chaves ligada ao service |
| **Fan-out on write (feed)** | Post service → Topic → Fanout worker → Cache de timelines por usuário |
| **Search index** | DB → CDC/Indexer (`data`) → Search (Elasticsearch/OpenSearch); Query service → Search |
| **Websocket / realtime** | Client ↔ Gateway WS como duas setas (`Envia`, `Push de eventos`); Pub/Sub entre instâncias |
| **Multi-região active-passive** | Dois boundaries de região; DNS/Global LB → região ativa; replicação `data` para passiva; nota RPO/RTO |
| **Circuit breaker / bulkhead** | Nota sobre a seta para a dependência externa: `CB: 50% erro em 10s → open` |

## Estimativas (back-of-the-envelope)
Coloque em uma **nota** (`kind: note`) no canto superior direito do high-level design, ou em um quadro separado:
`DAU 10M · 100M req/dia · ~1.2k RPS média · ~5k RPS pico · read:write 10:1 · 1 KB/registro → ~100 GB/ano`.
