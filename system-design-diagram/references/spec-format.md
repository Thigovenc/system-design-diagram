# Spec JSON do gerador (`scripts/diagram_gen.py`)

Uma spec descreve o diagrama; o gerador cuida de layout, cores, legenda, bindings e validação, e produz `.excalidraw` + `.mmd`.

## Arquitetura (`"type": "architecture"`, default)

```json
{
  "type": "architecture",
  "title": "Container diagram: <Sistema>",
  "subtitle": "C4 nível 2 · escopo: <...> · v1 · <data>",
  "direction": "LR",
  "c4Labels": true,
  "legend": true,
  "boundaries": [
    {"id": "aws", "label": "AWS · us-east-1 · VPC", "type": "Deployment boundary", "color": "#868e96"}
  ],
  "nodes": [
    {"id": "api", "label": "Order API", "kind": "service", "tech": "Java / Spring",
     "desc": "Cria e consulta pedidos", "boundary": "aws", "layer": 2, "row": 0}
  ],
  "edges": [
    {"from": "client", "to": "api", "label": "POST /orders", "protocol": "HTTPS/JSON",
     "style": "sync", "step": 1}
  ]
}
```

### Campos de nó
| Campo | Obrig. | Descrição |
|---|---|---|
| `id` | sim | Único, sem espaços |
| `label` | sim | Nome curto |
| `kind` | não (default `service`) | Ver tabela em `notation.md` §1 |
| `tech` | recomendado | Tecnologia (`PostgreSQL`, `Kafka`, `Go`) |
| `desc` | recomendado | Responsabilidade em ≤ 8 palavras |
| `boundary` | não | id do boundary que o contém |
| `layer` | não | Coluna (0 = esquerda). Se omitido em todos, é calculado pelas setas |
| `row` | não | Linha dentro da coluna (0 = topo). Use para alinhar coisas relacionadas na mesma altura |
| `typeLabel` | não | Sobrescreve o rótulo de tipo (ex.: `"Container"`) |
| `color`, `width`, `height`, `fontSize` | não | Ajustes pontuais (evite: quebram consistência) |

### Campos de aresta
| Campo | Descrição |
|---|---|
| `from`, `to` | ids dos nós (iniciador → dependência) |
| `label` | verbo + objeto |
| `protocol` | `HTTPS/JSON`, `gRPC`, `SQL/TCP`, `AMQP`, `Kafka/Avro`, `WebSocket` |
| `style` | `sync` (default), `async`, `return`, `data` |
| `step` | número do passo no fluxo (opcional) |

### Dicas de layout
- Defina `layer` em todos os nós para controle total (recomendado acima de ~8 nós).
- Coloque nós que se falam muito em `row` iguais para setas retas.
- Coisas da mesma camada empilhadas: mesmo `layer`, `row` 0, 1, 2...
- Externos: última camada.

## Sequência (`"type": "sequence"`)
```json
{
  "type": "sequence",
  "title": "Sequence: <cenário>",
  "subtitle": "<sistema> · <happy path | falha>",
  "autonumber": true,
  "participants": [{"id": "api", "label": "Order API", "kind": "service", "tech": "Java"}],
  "messages": [
    {"from": "client", "to": "api", "label": "POST /orders"},
    {"note": "texto da nota", "over": "api"},
    {"from": "api", "to": "client", "label": "201 Created", "style": "return"}
  ]
}
```
`style` das mensagens: `sync` (default), `async`, `return`. Mensagem com `from == to` vira self-call.

## Comandos
```bash
python3 scripts/diagram_gen.py spec.json -o saida            # .excalidraw + .mmd
python3 scripts/diagram_gen.py spec.json -o saida --only mermaid
python3 scripts/diagram_gen.py --validate saida.excalidraw
```
Exemplos completos: `assets/example-architecture.json`, `assets/example-sequence.json`.
