# system-design-diagram

[English](README.md) · **Português (BR)**

Agent Skill (formato `SKILL.md`) que transforma uma ideia de arquitetura, descrita em texto, código ou notas, em **diagramas de system design legíveis e no padrão de mercado**, prontos para **Excalidraw**, **FigJam** ou **Mermaid**.

![Demo: um prompt descrevendo a arquitetura vira um container diagram no Excalidraw](docs/demo.gif)

Feita para quem tem a solução na cabeça e não quer perder tempo alinhando caixinha: devs back-end, arquitetos e quem está estudando para entrevista de system design.

## O que ela faz

- Entende a descrição e extrai atores, serviços, bancos, filas, sistemas externos e fluxos.
- Escolhe o diagrama certo para cada pergunta: Context, Container, Component (C4), Sequence, Deployment, Data-flow, ERD, State ou Flowchart.
- Aplica sempre a mesma linguagem visual: título com tipo e escopo, legenda, cor por papel, setas rotuladas com protocolo, síncrono e assíncrono visualmente diferentes.
- Gera a saída no formato certo:
  - **Excalidraw**: pelo conector, se houver, ou como arquivo `.excalidraw` gerado pelo script.
  - **FigJam**: pelo conector do Figma (`generate_diagram`) usando Mermaid.
  - **Mermaid**: para README, PR, ADR, Notion ou Confluence.
- Revisa o resultado com o checklist do C4 e lista as suposições que fez.

## Padrões em que se baseia

| Padrão | Uso na skill |
|---|---|
| [C4 model](https://c4model.com) | Níveis de zoom, notação (título, legenda, tipo e tecnologia em cada elemento, setas rotuladas) e checklist de revisão |
| [Azure Well-Architected: architecture design diagrams](https://learn.microsoft.com/azure/well-architected/architect-role/design-diagrams) | Catálogo de tipos de diagrama e boas práticas (setas unidirecionais, acessibilidade, camadas) |
| [arc42](https://arc42.org) | Onde cada diagrama entra na documentação |
| UML 2 | Diagramas de sequência e de estado |
| Crow's foot | ERD |
| Enterprise Integration Patterns | Vocabulário de mensageria (DLQ, pub/sub, competing consumers…) |
| AWS, Azure e Google Cloud | Regras de uso de ícones oficiais |

Os detalhes estão em [`system-design-diagram/references/`](system-design-diagram/references).

## Estrutura

```
system-design-diagram/        ← a skill (copie esta pasta)
├── SKILL.md                  ← fluxo de trabalho
├── references/
│   ├── standards.md          ← C4, Azure WAF, arc42, ícones de nuvem
│   ├── notation.md           ← linguagem visual (formas, cores, setas)
│   ├── diagram-catalog.md    ← qual diagrama para cada pergunta + padrões de system design
│   ├── formats.md            ← Excalidraw, FigJam, Mermaid, PlantUML
│   ├── interview-mode.md     ← roteiro de entrevista e design review
│   └── spec-format.md        ← spec JSON do gerador
├── scripts/diagram_gen.py    ← spec JSON → .excalidraw + .mmd
└── assets/                   ← specs e saídas de exemplo
examples/                     ← mais specs
docs/                         ← GIF de demonstração e script que o gera
tests/                        ← testes do gerador
```

## Instalação

**Claude (app web/desktop):** gere o pacote e envie em *Customize → Skills*:
```bash
zip -r system-design-diagram.skill system-design-diagram
```

**Claude Code:** copie a pasta para o diretório de skills:
```bash
cp -r system-design-diagram ~/.claude/skills/            # pessoal
cp -r system-design-diagram .claude/skills/              # só neste projeto
```

Conectores opcionais que melhoram o resultado: **Excalidraw** (desenha direto no Excalidraw) e **Figma** (gera direto no FigJam).

## Usando o gerador sozinho

Requer apenas Python 3.9+, sem dependências.

```bash
python3 system-design-diagram/scripts/diagram_gen.py examples/url-shortener.json -o url-shortener
# → url-shortener.excalidraw  (excalidraw.com → menu → Open)
# → url-shortener.mmd         (Mermaid)

python3 system-design-diagram/scripts/diagram_gen.py --validate url-shortener.excalidraw
```

Spec mínima:
```json
{
  "title": "Container diagram: Sistema de Pedidos",
  "nodes": [
    {"id": "app", "label": "App", "kind": "client"},
    {"id": "api", "label": "Order API", "kind": "service", "tech": "Go"},
    {"id": "db",  "label": "Orders DB", "kind": "database", "tech": "PostgreSQL"},
    {"id": "q",   "label": "order-events", "kind": "topic", "tech": "Kafka"}
  ],
  "edges": [
    {"from": "app", "to": "api", "label": "POST /orders", "protocol": "HTTPS"},
    {"from": "api", "to": "db",  "label": "Grava pedido", "protocol": "SQL"},
    {"from": "api", "to": "q",   "label": "Publica OrderCreated", "style": "async"}
  ]
}
```
Referência completa: [`spec-format.md`](system-design-diagram/references/spec-format.md).

O gerador calcula as camadas da esquerda para a direita (inclusive com ciclos), ordena os nós para reduzir cruzamentos, desvia setas que passariam por cima de caixas, prende setas e rótulos às caixas e gera a legenda só com o que foi usado.

## Demo

O GIF acima é gerado pelo próprio gerador e renderizado com o motor do Excalidraw. Para refazer depois de mudar a skill (requer Node, Python com Playwright, Google Chrome e ffmpeg):

```bash
docs/demo/build.sh
```

## Testes

```bash
python3 -m unittest discover tests
```

## Exemplo de prompt

> Desenha o system design: app mobile chama um API Gateway, que manda pro serviço de pedidos (Java). O serviço grava no Postgres, usa Redis de cache e publica um evento no Kafka. Um worker em Go consome e cobra no Stripe.

A resposta traz um container diagram (`.excalidraw` + Mermaid), as suposições feitas e a sugestão do próximo zoom, por exemplo o diagrama de sequência do fluxo de pagamento.

## Licença

[MIT](LICENSE)
