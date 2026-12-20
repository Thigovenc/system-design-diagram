# Formatos de saída e ferramentas

Ordem de preferência para cada destino:

| Destino | 1ª opção | 2ª opção | 3ª opção |
|---|---|---|---|
| **Excalidraw** | Conector Excalidraw (MCP) se disponível na sessão | `scripts/diagram_gen.py` → `.excalidraw` | JSON escrito à mão seguindo §1 |
| **FigJam** | Conector Figma (`generate_diagram`) com Mermaid | Mermaid colado num plugin/import de Mermaid no FigJam | Excalidraw → exportar SVG/PNG → colar no FigJam |
| **README / PR / ADR / Notion / Confluence** | Mermaid em bloco de código | PlantUML / C4-PlantUML se o repo já usa | — |
| **Whiteboard/apresentação** | Excalidraw (exporta PNG/SVG) | Mermaid renderizado | — |

Sempre gere também o `.mmd` (Mermaid): é texto, versionável e serve de fallback em qualquer ferramenta.

---

## 1. Excalidraw

### Via conector (MCP)
Se houver ferramentas do conector Excalidraw na sessão (nomes como `read_me`, `create_view`, `export_to_excalidraw`, checkpoints), **leia primeiro o `read_me` do conector** e use-o para criar/exportar a cena. Aplique as mesmas convenções de `notation.md` (cores, setas, títulos, legenda).

### Via gerador (sem conector)
```bash
python3 scripts/diagram_gen.py spec.json -o nome     # gera nome.excalidraw + nome.mmd
python3 scripts/diagram_gen.py --validate nome.excalidraw
```
O usuário abre em **excalidraw.com → menu → Open** (ou arrasta o arquivo para a tela), ou no VS Code com a extensão Excalidraw, ou no Obsidian (plugin Excalidraw).

### Formato do arquivo (se precisar escrever/ajustar à mão)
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
Campos de todo elemento: `id` (único), `type` (`rectangle`, `ellipse`, `diamond`, `arrow`, `line`, `text`, `frame`), `x`, `y`, `width`, `height`, `angle`, `strokeColor`, `backgroundColor`, `fillStyle`, `strokeWidth`, `strokeStyle` (`solid`/`dashed`/`dotted`), `roughness` (0 = limpo, 1 = mão-livre), `opacity`, `groupIds`, `frameId`, `roundness` (`{"type":3}` para retângulo arredondado ou `null`), `seed`, `version`, `versionNonce`, `isDeleted`, `boundElements` (lista ou `null`), `updated`, `link`, `locked`.

### Armadilhas conhecidas
1. **Texto dentro de forma exige dois elementos**: a forma com `boundElements: [{"id": "<textId>", "type": "text"}]` **e** o `text` com `containerId: "<shapeId>"`. Uma propriedade `label` não funciona no JSON bruto.
2. **Setas presas às caixas** (seguem quando você move a caixa): a seta tem `startBinding`/`endBinding` `{"elementId", "focus": 0, "gap": 6}` **e** as duas caixas listam a seta em `boundElements` (`{"id": "<arrowId>", "type": "arrow"}`).
3. Seta: `x`,`y` = ponto inicial; `points` relativos começando em `[0,0]`; `endArrowhead: "arrow"` (ou `"triangle"`, `"bar"`, `"dot"`, `null`).
4. Rótulo de seta = `text` com `containerId` = id da seta (e a seta lista o texto em `boundElements`).
5. Texto: `text` e `originalText` iguais, `fontFamily` 5 (Excalifont, mão-livre padrão atual), 1 (Virgil, legado), 2 (Helvetica) ou 3 (código), `lineHeight: 1.25`, `textAlign`, `verticalAlign`.
6. IDs duplicados ou referências quebradas fazem elementos sumirem silenciosamente → sempre rode `--validate`.
7. Ordem do array = ordem de pintura: boundaries primeiro, depois nós, depois setas, legenda.

### Exportar para PNG/SVG
No Excalidraw: menu → Export image (PNG/SVG, com opção de embutir a cena no PNG para reabrir depois).

---

## 2. FigJam (Figma)

FigJam **não tem formato de arquivo aberto para importar**; não invente um. Caminhos:

### Via conector Figma (`generate_diagram`)
- A ferramenta recebe **Mermaid** e cria um diagrama editável no FigJam.
- Tipos suportados: `flowchart`, `sequenceDiagram`, `stateDiagram`/`stateDiagram-v2`, `gantt`, `erDiagram`. Outros (mindmap, pie, class, C4, journey...) **não** são suportados → converta C4 para `flowchart` com `subgraph` ou explique a limitação.
- **Sem emojis** no código Mermaid (a ferramenta rejeita).
- Estilização pode ser removida no pré-processamento; não dependa de `classDef` para significado — mantenha tipo/tecnologia no texto.
- Cada chamada sem `fileKey` cria um **novo arquivo** nos drafts do usuário; para iterar, reutilize o `fileKey` do arquivo existente.
- Se o conector tiver um guia/skill próprio de `generate_diagram`, siga-o antes de chamar.

### Sem conector
Entregue o `.mmd` e diga ao usuário para colar num plugin de Mermaid no FigJam, ou exportar SVG de mermaid.live e colar no board.

---

## 3. Mermaid

### Flowchart (architecture / container)
```mermaid
---
title: "Container diagram: Sistema de Pedidos"
---
flowchart LR
    user(["<b>Cliente</b><br/>[Person]"])
    subgraph sys["Sistema de Pedidos"]
        api["<b>Order API</b><br/>[Java / Spring]"]
        db[("<b>Orders DB</b><br/>[PostgreSQL]")]
        q[/"<b>order-events</b><br/>[Kafka]"/]
    end
    pay["<b>Stripe</b><br/>[External]"]
    user -->|"POST /orders [HTTPS]"| api
    api -->|"Grava [SQL]"| db
    api -.->|"Publica OrderCreated"| q
    api -->|"Cobra [HTTPS]"| pay
```
- `-->` síncrono, `-.->` assíncrono, `==>` fluxo de dados.
- Formas: `[ ]` retângulo, `([ ])` estádio (pessoa), `[( )]` cilindro (banco), `[/ /]` paralelogramo (fila), `{ }` losango (decisão).
- `subgraph id["Label"] ... end` para boundaries.
- Use aspas no label se houver caracteres especiais (`/`, `(`, `:`).
- **Título no frontmatter entre aspas** se tiver `:` (`title: "Container diagram: X"`), senão o YAML quebra.

### Sequence
```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant A as API
    participant D as DB
    U->>A: POST /orders
    activate A
    A->>D: INSERT order
    D-->>A: ok
    alt pagamento recusado
        A-->>U: 402
    else aprovado
        A-->>U: 201 Created
    end
    deactivate A
```
Setas: `->>` sync, `-->>` retorno, `-)` async, `-x` falha/perdida.

### C4 nativo (experimental no Mermaid; compatível com C4-PlantUML)
```mermaid
C4Container
    title Container diagram: Sistema de Pedidos
    Person(customer, "Cliente", "Compra online")
    System_Boundary(s, "Sistema de Pedidos") {
        Container(api, "Order API", "Java/Spring", "Cria pedidos")
        ContainerDb(db, "Orders DB", "PostgreSQL", "Pedidos")
        ContainerQueue(q, "order-events", "Kafka", "Eventos de pedido")
    }
    System_Ext(psp, "Stripe", "Pagamentos")
    Rel(customer, api, "Faz pedido", "HTTPS/JSON")
    Rel(api, db, "Lê/escreve", "SQL")
    Rel(api, q, "Publica OrderCreated", "Kafka")
    Rel(api, psp, "Cobra", "HTTPS")
```
Diagramas: `C4Context`, `C4Container`, `C4Component`, `C4Dynamic`, `C4Deployment`. Como é experimental e o layout é limitado, prefira `flowchart` quando a aparência importar; use C4 nativo quando o time já usa C4-PlantUML/Structurizr.

### Architecture (beta)
`architecture-beta` com `group`, `service`, ícones (`cloud`, `database`, `disk`, `server`, `internet`) e ligações por lado (`api:R --> L:db`). Bom para diagramas pequenos de infraestrutura com ícones; ainda é beta.

### Outros: `stateDiagram-v2`, `erDiagram`, `flowchart TD` — exemplos em `diagram-catalog.md`.

---

## 4. Outros formatos (se o usuário pedir)
- **PlantUML + C4-PlantUML**: `!include` de `C4_Container.puml`; macros `Person`, `System`, `Container`, `ContainerDb`, `ContainerQueue`, `System_Boundary`, `Rel`, `SHOW_LEGEND()`.
- **Structurizr DSL**: modelo único → várias views (C4 "model-first").
- **draw.io / diagrams.net** (`.drawio`): tem bibliotecas oficiais AWS/Azure/GCP; útil quando a empresa exige ícones oficiais.
- **diagrams (Python, mingrammer)**: gera PNG com ícones de nuvem a partir de código.
