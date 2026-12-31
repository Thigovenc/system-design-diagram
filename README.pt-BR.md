# system-design-diagram

[![CI](https://github.com/Thigovenc/system-design-diagram/actions/workflows/ci.yml/badge.svg)](https://github.com/Thigovenc/system-design-diagram/actions/workflows/ci.yml)

[English](README.md) · **Português (BR)**

> **Primeira vez?** Siga o [tutorial](docs/tutorial.pt-BR.md): instalar, gerar o primeiro diagrama a partir do seu repositório, abrir, corrigir e manter atualizado.

Agent Skill (formato `SKILL.md`) que transforma uma ideia de arquitetura, descrita em texto, código ou notas, em **diagramas de system design legíveis e no padrão de mercado**, prontos para **Excalidraw**, **FigJam** ou **Mermaid**.

![Demo: um prompt descrevendo a arquitetura vira um container diagram no Excalidraw](docs/demo.pt-BR.gif)

Feita para quem tem a solução na cabeça e não quer perder tempo alinhando caixinha: devs back-end, arquitetos e quem está estudando para entrevista de system design.

## O que ela faz

- Entende a descrição e extrai atores, serviços, bancos, filas, sistemas externos e fluxos.
- Escolhe o diagrama certo para cada pergunta: Context, Container, Component (C4), Sequence, Deployment, Data-flow, ERD, State ou Flowchart.
- Aplica sempre a mesma linguagem visual: título com tipo e escopo, legenda, cor por papel, setas rotuladas com protocolo, síncrono e assíncrono visualmente diferentes.
- Gera a saída no formato certo:
  - **Excalidraw**: pelo conector, se houver, ou como arquivo `.excalidraw` gerado pelo script.
  - **FigJam**: pelo conector do Figma (`generate_diagram`) usando Mermaid.
  - **Mermaid**: para README, PR, ADR, Notion ou Confluence. Fluxogramas grandes (13+ caixas) pedem o layout ELK, que renderizadores sem ele ignoram sem erro.
- Parte da sua infraestrutura quando ela existe: `docker-compose.yml`, manifests do Kubernetes ou `terraform show -json` viram um rascunho de diagrama, com os palpites listados para você conferir.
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

Os detalhes estão em [`system-design-diagram/references/`](system-design-diagram/references). Os arquivos da skill estão em inglês; ela responde no idioma de quem pede.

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
├── scripts/diagram_gen.py    ← spec JSON → .excalidraw + .mmd (novo ou atualizado)
├── scripts/render_png.py     ← lint de layout + PNG para revisão
├── scripts/import_spec.py    ← compose / Kubernetes / Terraform → rascunho de spec
└── assets/                   ← specs e saídas de exemplo, paletas de cores, mapa de ícones
examples/                     ← mais specs (URL shortener, deployment multi-AZ)
docs/                         ← GIF de demonstração e script que o gera
evals/                        ← cenários de avaliação, avaliador e executor
tests/                        ← testes do gerador e das avaliações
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

Passo a passo, com os extras opcionais e os problemas comuns: [tutorial](docs/tutorial.pt-BR.md#1-instalar).

Conectores opcionais que melhoram o resultado: **Excalidraw** (desenha direto no Excalidraw) e **Figma** (gera direto no FigJam).

## Usando o gerador sozinho

Requer Python 3.11+ (o CI testa 3.11 e 3.13). O gerador não tem dependências; o importador precisa do PyYAML (`pip install pyyaml`) para arquivos compose e Kubernetes.

```bash
python3 system-design-diagram/scripts/diagram_gen.py examples/url-shortener.json -o url-shortener
# → url-shortener.excalidraw  (excalidraw.com → menu → Open)
# → url-shortener.mmd         (Mermaid)

python3 system-design-diagram/scripts/diagram_gen.py --validate url-shortener.excalidraw
```

Spec mínima:
```json
{
  "lang": "pt-BR",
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

O que o gerador faz por você:
- calcula as camadas da esquerda para a direita, inclusive quando o fluxo tem ciclos;
- ordena os nós para reduzir cruzamentos e alarga os espaços para caber rótulos longos;
- aumenta as caixas para caber o texto, e desenha bancos e object storage como cilindros;
- desenha setas elbow (em ângulo reto) do Excalidraw, que se reorganizam quando você move as caixas; cada seta ganha sua própria faixa entre colunas, as que saem do mesmo lado de uma caixa são distribuídas, e nenhuma passa por cima de caixas (`"arrows": "straight"` para linhas diagonais);
- aninha boundaries (Region > VPC > AZ) com `"parent"`;
- prende setas e rótulos às caixas, para eles acompanharem quando você move as coisas no Excalidraw;
- gera a legenda só com as formas e estilos de linha usados, em inglês ou português (`"lang": "pt-BR"`);
- usa as cores de um arquivo de tema: `default`, `high-contrast` para apresentações, ou a paleta da sua empresa (`--palette`);
- **atualiza um diagrama existente** (`--base antigo.excalidraw`): as caixas ficam onde você as arrastou, suas notas e formas feitas à mão são mantidas, e só o que mudou entra ou sai;
- coloca **ícones oficiais de nuvem** quando você pede: `--library aws-architecture-icons.excalidrawlib` põe em cada caixa o ícone AWS/Azure/GCP de uma biblioteca do Excalidraw que você baixa, escolhido pela tecnologia, e `--icons logos` também gera um diagrama Mermaid `architecture-beta` com um ícone por caixa (pacote Iconify `logos`; `assets/flatten-icon-gradients.mjs` mantém as cores no Mermaid 13). Nenhuma arte de fornecedor vem no repositório; veja "Official icons" em [`formats.md`](system-design-diagram/references/formats.md) para saber qual biblioteca baixar e onde os ícones aparecem.

### A partir da sua infraestrutura

```bash
python3 system-design-diagram/scripts/import_spec.py docker-compose.yml -o spec.json --lang pt-BR
python3 system-design-diagram/scripts/import_spec.py k8s/ -o spec.json --lang pt-BR
terraform show -json > tf.json && python3 system-design-diagram/scripts/import_spec.py tf.json -o spec.json --lang pt-BR
```

Nomes de imagem, URLs no env, Services, Ingresses, event source mappings e afins viram caixas, fronteiras (cluster > namespace, região > VPC) e setas com rótulo. O que os arquivos não dizem, como se um serviço publica ou consome de uma fila, aparece como suposição para conferir. Senhas, valores de segredos e e-mails nunca são copiados para a spec.

Antes de entregar, a skill revisa o próprio resultado com `scripts/render_png.py`. Um lint de layout pega caixas sobrepostas, texto estourando, setas atravessando caixas ou correndo uma em cima da outra, ida e volta entre as mesmas caixas se cruzando, e rótulos que colidem ou ficam em cima da linha de outra seta. O próprio gerador desliza cada rótulo ao longo da seta até um lugar livre e alarga os vãos com muitas curvas. Quando há Node e Playwright, ele também renderiza um PNG com o motor real do Excalidraw, para o agente olhar o resultado e corrigir.

Os diagramas de sequência têm fragmentos UML (`alt`, `opt`, `loop`, `par`, `critical`, `break`) e barras de ativação, calculadas a partir de cada chamada síncrona e do seu retorno. A mesma spec também gera o Mermaid, com as ativações `+`/`-` pareadas.

## Exemplos

| Spec | O que mostra |
|---|---|
| [`assets/example-architecture.pt-BR.json`](system-design-diagram/assets/example-architecture.pt-BR.json) | Container diagram (C4 L2) de um sistema de pedidos |
| [`assets/example-sequence.pt-BR.json`](system-design-diagram/assets/example-sequence.pt-BR.json) | Criação de pedido com `loop` de retentativas e `alt` aprovado/recusado |
| [`examples/deployment-multi-az.json`](examples/deployment-multi-az.json) | Deployment em duas AZs dentro de uma VPC dentro de uma região (em inglês) |
| [`examples/url-shortener.json`](examples/url-shortener.json) | Clássico de entrevista: leitura/escrita separadas, cache, analytics de cliques (em inglês) |
| [`examples/ecommerce-platform.json`](examples/ecommerce-platform.json) | Diagrama grande: 18 containers, fronteiras irmãs, sistemas externos fora da região, Mermaid com ELK (em inglês) |

## Demo

O GIF acima é gerado pelo próprio gerador e renderizado com o motor do Excalidraw. Também existe a versão em inglês ([`docs/demo.gif`](docs/demo.gif)). Para refazer os dois depois de mudar a skill (requer Node, Python com Playwright, Google Chrome e ffmpeg):

```bash
docs/demo/build.sh
```

## Avaliações

A pasta `evals/` mede se a skill realmente ajuda, seguindo as [boas práticas de Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices): prompts reais, uma linha de base sem a skill e as mesmas tarefas em cada modelo que você pretende usar.

- [`evals/evals.json`](evals/evals.json): 13 cenários em inglês e português: container, contexto, sequência com caminhos de falha, deployment multi-AZ, atualização de um diagrama editado à mão, a partir de um `docker-compose.yml`, de manifests do Kubernetes ou de JSON do Terraform, FigJam/Mermaid, ERD, modo entrevista e um pedido vago que deve receber uma pergunta em vez de um diagrama inventado. Cada um tem uma rubrica (`expected_behavior`) e verificações objetivas (`checks`).
- [`evals/grade.py`](evals/grade.py) confere os arquivos que o agente gerou:
  - o `.excalidraw` é válido;
  - o título diz o tipo de diagrama;
  - a legenda está no idioma certo;
  - as setas têm rótulo e as assíncronas são tracejadas;
  - as caixas não se sobrepõem e o texto cabe dentro delas;
  - os boundaries estão aninhados quando o cenário exige;
  - o tipo de Mermaid é o certo, sem emojis.
- [`evals/run_evals.py`](evals/run_evals.py) roda cada cenário com e sem a skill, em um ou mais modelos, e gera um `results.json` e uma tabela comparativa.

```bash
python3 evals/run_evals.py --dry-run                              # mostra o plano
python3 evals/run_evals.py --models haiku sonnet opus             # Claude Code (claude -p)
python3 evals/run_evals.py --models sonnet --runs 3 --judge       # + juiz LLM para a rubrica
python3 evals/run_evals.py --agent-cmd 'codex exec {prompt}'      # qualquer outro agente
python3 evals/grade.py --eval from-compose-en --dir pasta/da/saida  # avalia uma pasta à mão
```

A rodada "com skill" instala a skill no `.claude/skills/` do workspace. Desinstale antes a cópia de `~/.claude/skills/`, senão a linha de base também vai carregá-la.

## Testes

```bash
python3 -m unittest discover tests                              # uns 20 s
RANDOM_SEEDS=300 python3 -m unittest tests.test_random_layouts  # mais layouts aleatórios
```

Além dos exemplos fixos, `tests/test_random_layouts.py` gera arquiteturas aleatórias (fronteiras aninhadas, filas com workers, callbacks, sistemas externos, rótulos de qualquer tamanho). Ele exige que todas gerem um arquivo válido e que pelo menos 85% saiam sem nenhum problema de layout (hoje são uns 92%). `python3 tests/random_specs.py 300` lista o que o lint ainda encontra, agrupado por tipo.

O [CI](.github/workflows/ci.yml) roda a cada push:
- os testes em Python 3.11 e 3.13, com 300 layouts aleatórios;
- todas as saídas Mermaid validadas no Mermaid 11 e no 13;
- a checagem da especificação Agent Skills;
- os exemplos renderizados em PNG no Chromium;
- o build do pacote `.skill`.

Para publicar uma versão com a skill empacotada, envie uma tag:

```bash
git tag v1.0.0 && git push origin v1.0.0     # gera dist/system-design-diagram.skill e publica
```

## Exemplo de prompt

> Desenha o system design: app mobile chama um API Gateway, que manda pro serviço de pedidos (Java). O serviço grava no Postgres, usa Redis de cache e publica um evento no Kafka. Um worker em Go consome e cobra no Stripe.

A resposta traz um container diagram (`.excalidraw` + Mermaid), as suposições feitas e a sugestão do próximo zoom, por exemplo o diagrama de sequência do fluxo de pagamento.

## Licença

[MIT](LICENSE)
