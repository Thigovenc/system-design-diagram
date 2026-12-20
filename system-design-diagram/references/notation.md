# Linguagem visual da skill

Fonte única das convenções. O gerador (`scripts/diagram_gen.py`) implementa exatamente isto. Se mudar aqui, mude lá (`KINDS` e `EDGE_STYLES`).

## 1. Elementos (kind → forma, cor, borda)

A cor indica **papel**, nunca é decorativa. Todo elemento também traz o tipo em texto (`[Database: PostgreSQL]`), então o diagrama continua legível em P&B e para daltônicos.

| kind | Forma | Fundo | Borda | Rótulo de tipo | Uso |
|---|---|---|---|---|---|
| `person` | elipse | `#d0bfff` roxo | sólida | Person | Usuário humano, ator, persona |
| `client` | retângulo | `#a5d8ff` azul | sólida | Client | Web app, mobile, SPA, CLI |
| `gateway` / `lb` / `cdn` | retângulo | `#99e9f2` ciano | sólida | Gateway / Load Balancer / CDN | Borda: API gateway, LB, CDN, WAF, ingress |
| `service` / `worker` / `function` | retângulo | `#b2f2bb` verde | sólida | Service / Worker / Function | Lógica: APIs, microsserviços, consumers, lambdas |
| `component` | retângulo | `#d3f9d8` verde claro | sólida | Component | Partes internas de um container (C4 L3) |
| `database` / `storage` / `search` | retângulo | `#ffec99` amarelo | sólida | Database / Object Storage / Search Index | Persistência |
| `cache` | retângulo | `#ffd8a8` laranja | sólida | Cache | Redis, Memcached |
| `queue` / `topic` | retângulo | `#ffc9c9` vermelho claro | sólida | Queue / Topic | SQS, RabbitMQ, Kafka, Pub/Sub |
| `external` | retângulo | `#e9ecef` cinza | **tracejada** | External System | Fora do seu controle (Stripe, Auth0, sistema legado de outro time) |
| `system` | retângulo | `#a5d8ff` azul | sólida | Software System | Caixa preta no C4 L1 |
| `decision` | losango | `#fff3bf` | sólida | Decision | Só em flowcharts |
| `note` | retângulo | `#fff9db` | pontilhada | Note | Anotação, suposição, trade-off |

No Mermaid, persistência vira cilindro `[(...)]`, fila vira paralelogramo `[/.../]` e pessoa vira estádio `([...])`.

### Texto do elemento (padrão C4)
```
<Nome>
[<Tipo>: <Tecnologia>]
<Descrição curta da responsabilidade, ≤ 8 palavras>
```
Ex.: `Order Service` / `[Service: Java / Spring]` / `Cria e consulta pedidos`.

## 2. Relações (setas)

| style | Linha | Ponta | Significado |
|---|---|---|---|
| `sync` | sólida | seta | Chamada síncrona, o chamador espera (HTTP, gRPC, SQL) |
| `async` | **tracejada** | seta | Mensagem/evento sem espera (publish, enqueue, webhook disparado) |
| `return` | pontilhada | seta | Resposta/retorno (use só quando o retorno importa: sequência, payload relevante) |
| `data` | sólida | triângulo | Fluxo de dados em massa: replicação, CDC, ETL, stream para data lake |

Regras:
1. **Uma direção por seta**, do **iniciador para a dependência**. Nada de seta com duas pontas.
2. **Rótulo = verbo + objeto**, e protocolo entre colchetes: `Publica OrderCreated [Kafka/Avro]`, `POST /orders [HTTPS/JSON]`, `Lê saldo [SQL/TCP]`. Nunca só "usa".
3. **Numere** (`1.`, `2.`...) quando o diagrama conta uma história (fluxo de request, dynamic diagram). Não numere relações estruturais.
4. Read path e write path diferentes? Faça dois diagramas ou use números distintos (`W1..Wn`, `R1..Rn`).
5. Evite cruzar setas por cima de caixas; reposicione nós (camadas/rows no spec).

## 3. Agrupamentos (boundaries)

- Retângulo **tracejado** cinza atrás dos elementos, com nome no canto superior esquerdo e tipo entre colchetes: `AWS · us-east-1 · VPC [Deployment boundary]`, `Sistema de Pedidos [Software System]`, `Time Payments [Ownership]`.
- Tipos comuns: software system (C4 L2), bounded context (DDD), cloud account/region/VPC/AZ/subnet (deployment), cluster/namespace (K8s), trust boundary (segurança, DFD/STRIDE), time dono.
- Aninhe no máximo 2–3 níveis (Region > VPC > Subnet). Mais que isso → diagrama de deployment separado.

## 4. Layout

- **Fluxo da esquerda para a direita**: atores → borda (CDN/LB/gateway) → serviços → assíncrono (filas/tópicos) → dados → externos à direita. Diagramas de sequência: tempo de cima para baixo.
- Elementos do mesmo nível de abstração alinhados em colunas; mesma largura/altura (tamanho não deve ter significado, a menos que a legenda diga).
- 5–15 elementos por diagrama. Passou de ~20 → divida por nível de zoom ou por cenário.
- Externos e sistemas de terceiros na borda direita (ou esquerda, se forem chamadores).

## 5. Diagramas de sequência (UML 2)

| Elemento | Notação |
|---|---|
| Participante | Caixa no topo + linha de vida tracejada vertical; ator humano = boneco/elipse |
| Mensagem síncrona | Linha sólida, ponta **cheia** (`->>` no Mermaid) |
| Mensagem assíncrona | Linha sólida, ponta **aberta** (`-)` no Mermaid); nesta skill também usamos tracejado no Excalidraw para reforçar |
| Retorno | Linha tracejada/pontilhada (`-->>`). Opcional quando óbvio |
| Self-call | Seta que sai e volta para a mesma linha de vida |
| Ativação | Barra fina na linha de vida enquanto processa (Mermaid: `activate`/`deactivate` ou `+`/`-`) |
| Fragmentos | `alt` (if/else), `opt` (if), `loop`, `par` (paralelo), `critical`, `break` |
| Nota | `Note over X: texto` |

Use `autonumber`. Um diagrama = um cenário (happy path) e, se preciso, outro para o caminho de falha (timeout, retry, DLQ, compensação).

## 6. ERD — Crow's foot (Information Engineering)

Símbolo mais próximo da entidade = **máximo**; o outro = **mínimo**.
| Símbolo | Significado | Mermaid |
|---|---|---|
| traço + traço (‖) | exatamente um | `||` |
| círculo + traço (o‖) | zero ou um | `|o` / `o|` |
| círculo + pé de galinha | zero ou muitos | `o{` / `}o` |
| traço + pé de galinha | um ou muitos | `|{` / `}|` |

Linha sólida = relação identificadora; tracejada = não identificadora (`..` no Mermaid). Entidades no singular (`ORDER`, `CUSTOMER`). Mostre PK/FK.

## 7. Diagramas de estado

Estados = retângulos arredondados; início `[*]`; fim `[*]`; transição = `evento [guarda] / ação`. Destaque estados terminais e de compensação (ex.: `PAYMENT_FAILED → CANCELLED`).

## 8. Vocabulário de mensageria (Enterprise Integration Patterns)

Use os nomes canônicos nos rótulos, para que o leitor reconheça o padrão:
point-to-point channel (fila), publish-subscribe channel (tópico), **dead letter channel** (DLQ), competing consumers, idempotent consumer, message router / content-based router, splitter, aggregator, request-reply, correlation identifier, guaranteed delivery, channel adapter (CDC), message bus.

Desenho típico: `Producer → [Topic] → Consumer A / Consumer B` com setas `async`; DLQ como `queue` separada ligada ao consumer com rótulo `Falha após N retries`.

## 9. Acessibilidade e legibilidade
- Contraste: texto preto (`#1e1e1e`) sobre fundos pastel.
- Nunca codifique significado só em cor: o tipo vai no texto; sync/async diferem por padrão de linha.
- Fonte ≥ 14 px nos rótulos; títulos 28–32 px.
- Abreviações (PSP, CDC, DLQ) → explique na legenda ou escreva por extenso uma vez.
