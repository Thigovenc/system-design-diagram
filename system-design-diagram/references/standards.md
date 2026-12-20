# Padrões de mercado para diagramas de arquitetura

Resumo dos padrões usados pela indústria. Use como "fonte da verdade" ao decidir *o que* desenhar e *como* rotular.

## 1. C4 model (Simon Brown) — o padrão mais adotado para arquitetura de software

C4 = Context, Containers, Components, Code. É **independente de notação**: não exige formas ou cores específicas, mas exige que tudo seja explícito.

### Níveis (zoom progressivo)
| Nível | Diagrama | Pergunta que responde | Elementos típicos | Público |
|---|---|---|---|---|
| 1 | **System Context** | O que é o sistema, quem usa e com quem ele conversa? | Pessoas, o sistema (caixa preta), sistemas externos | Todos, inclusive não técnicos |
| 2 | **Container** | Quais apps/serviços/bancos compõem o sistema e como se comunicam? | Web app, API, worker, banco, fila, cache (cada um com tecnologia) | Devs, arquitetos, ops |
| 3 | **Component** | Como um container é organizado por dentro? | Controllers, services, repositories, adapters | Devs do container |
| 4 | **Code** | Classes/tabelas | UML de classes, ERD | Raramente desenhado à mão; gere da IDE |

"Container" no C4 = algo que roda/armazena dados separadamente (app, serviço, banco, bucket, fila), **não** container Docker.

### Diagramas suplementares
- **System Landscape**: vários sistemas da empresa e como se relacionam (visão enterprise).
- **Dynamic**: um cenário específico com passos numerados (equivalente a sequência/colaboração).
- **Deployment**: como containers são mapeados em infraestrutura (nós, regiões, clusters, AZs).

### Regras de notação do C4 (obrigatórias nesta skill)
- **Título** em todo diagrama dizendo **tipo + escopo**. Ex.: "Container diagram: Sistema de Pedidos".
- **Legenda/key** em todo diagrama, explicando formas, cores, bordas, estilos de linha e pontas de seta — mesmo que pareça óbvio.
- **Cada elemento** tem: nome, **tipo explícito** (Person, Software System, Container, Component), **tecnologia** (para containers e componentes) e uma **descrição curta** de responsabilidade.
- **Cada linha é unidirecional** e **rotulada** com a intenção, coerente com a direção. Evite rótulos genéricos como "Usa".
- Relações entre containers (comunicação entre processos) devem dizer **tecnologia/protocolo** (HTTPS/JSON, gRPC, AMQP, SQL/TCP).
- Cores são livres, mas **consistentes** dentro e entre diagramas; considere impressão P&B e daltonismo.
- Acrônimos devem ser entendidos por todo o público ou explicados na legenda.
- Teste: o diagrama **se sustenta sozinho**, sem narrativa?

### Checklist oficial de revisão do C4 (resumido)
**Geral**: tem título? dá pra entender o tipo e o escopo? tem legenda?
**Elementos**: todos têm nome? o tipo/nível de abstração de cada um está claro? dá pra entender o que cada um faz? a tecnologia está clara (quando aplicável)? acrônimos, cores, formas, ícones, estilos de borda e tamanhos estão explicados?
**Relações**: toda seta tem rótulo descrevendo a intenção? o rótulo bate com a direção? a tecnologia/protocolo está clara? acrônimos, cores, pontas de seta e estilos de linha estão explicados?

Fontes: c4model.com (notation, checklist), InfoQ "The C4 model for visualising software architecture".

## 2. Catálogo de diagramas do Azure Well-Architected Framework

A Microsoft lista os tipos de diagrama que um arquiteto usa e para quem. Use para escolher o diagrama certo:

| Tipo | Mostra | Público |
|---|---|---|
| Context | Workload como caixa preta + personas, sistemas externos, limites de escopo | Stakeholders |
| High-level / container | Componentes principais, relações, fluxo de dados, hosting | Executivos, stakeholders |
| Block / funcional | Capacidades em blocos agnósticos de tecnologia ("fila de pedidos") | Modelagem de domínio inicial |
| Component | Tecnologias concretas e pontos de integração ("bill of materials") | Devs |
| Deployment | Componentes mapeados em infra/ambientes | DevOps |
| Data-flow (DFD) | Como dados entram, transformam, são armazenados e saem; batch vs streaming. Variante STRIDE adiciona trust boundaries | Dados, segurança |
| Sequence | Ordem temporal de interações de um caso de uso, sync vs async | Design de API |
| User-flow / journey | Passos de uma persona através de interfaces e serviços | Produto, UX |
| ERD | Entidades, atributos, chaves, cardinalidades | Devs |
| Network | Segmentação, ingress/egress, tráfego leste-oeste e norte-sul | Segurança, incidentes |
| State | Estados de uma entidade/workflow e eventos de transição | Devs |
| Flowchart / activity | Lógica de decisão, ramificações | Runbooks, automação |
| Availability & resilience map | Redundância, failover, RPO/RTO | DR, SLO reviews |
| Data residency map | Onde dados ficam, replicação, retenção | Compliance |
| Identity & access flow | Authn/authz, emissão de token, mudanças de trust boundary | Segurança |

### Boas práticas do Azure WAF (adotadas aqui)
- Use notações padrão e símbolos reconhecidos.
- **Toda linha tem seta**. Comunicação bidirecional = dois fluxos ou uma seta com nota de request/response. **Evite setas de duas pontas**: aponte do iniciador (cliente) para a dependência (servidor).
- Rotule tudo: ícones, grupos e relações.
- Consistência de cores, caixa (maiúsc./minúsc.), ícones, tamanhos, espessuras, pontas e bordas em todo o conjunto.
- **Seja preciso**: não simplifique a ponto de enganar (ex.: não desenhe um PaaS dentro de uma subnet se ele é acessado via private endpoint).
- Metadados: título, descrição, data de atualização, autor, versão.
- Use ícones e nomes oficiais; não recolora/deforme logos; não use logo de fornecedor para conceito genérico.
- Legenda explicando semântica de bordas e linhas (ex.: sólido = síncrono, tracejado = assíncrono).
- Acessibilidade: contraste suficiente, **não dependa só de cor** (combine com padrão de linha/borda/texto).
- **Camadas, não sobrecarga**: contexto → container → componente/sequência para casos críticos.
- Versione o fonte do diagrama junto com o código.
- Conjunto mínimo e com propósito: não crie todos os tipos.

## 3. arc42 — onde cada diagrama entra numa documentação

Template de 12 seções amplamente usado (principalmente na Europa). Mapeamento com C4:
| Seção arc42 | Diagrama |
|---|---|
| 3. Context and Scope | System Context (C4 L1) — contexto de negócio e técnico |
| 5. Building Block View | Container/Component (C4 L2/L3), hierárquico; "nível 1 é seu amigo" |
| 6. Runtime View | Sequence / Dynamic para cenários importantes, interfaces críticas, erros |
| 7. Deployment View | Deployment diagram |
| 8. Cross-cutting Concepts | Diagramas de conceito (auth, logging, multi-tenancy) |
| 9. Architecture Decisions | ADRs (podem referenciar diagramas) |

## 4. Ícones dos provedores de nuvem

- **AWS**: use o pacote oficial "AWS Architecture Icons" (atualizado periodicamente). Elementos do sistema: service icons, resource icons, **groups** (AWS Cloud, Region, VPC, AZ, subnet, Auto Scaling group — cada grupo com ícone + label e cor própria) e setas. Use ícones só para o que realmente representam.
- **Azure**: ícones oficiais em SVG no Azure Architecture Center. Coloque o nome do produto perto do ícone; não corte, gire, distorça; não use ícone da Microsoft para representar seu produto.
- **Google Cloud**: biblioteca oficial em cloud.google.com/icons e a ferramenta Architecture Diagramming Tool.

**Regra desta skill**: no Excalidraw/Mermaid sem biblioteca de ícones, use **caixa + nome do serviço + tecnologia** (ex.: "Orders DB [Database: Amazon RDS PostgreSQL]"). Ícones complementam, nunca substituem o texto. Se o usuário quiser ícones oficiais, sugira importar a biblioteca do provedor no Excalidraw (libraries.excalidraw.com) ou no FigJam.

## 5. Outras notações de referência
- **UML 2** (sequência, estados, atividades, classes) — ver `notation.md`.
- **Crow's foot / Information Engineering** para ERD — ver `notation.md`.
- **Enterprise Integration Patterns** (Hohpe & Woolf) — vocabulário de mensageria: channel, point-to-point, publish-subscribe, dead letter channel, message router, content-based router, splitter, aggregator, competing consumers, idempotent consumer, correlation id, request-reply.
- **BPMN** para processos de negócio (use só se o público já conhece).
- **Diagrams as code**: Mermaid, PlantUML (C4-PlantUML), Structurizr DSL, `diagrams` (Python). Mermaid C4 é compatível com a sintaxe C4-PlantUML.
