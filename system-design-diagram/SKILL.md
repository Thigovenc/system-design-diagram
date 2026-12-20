---
name: system-design-diagram
description: Turns a system design idea (described in words, code or notes) into clear, market-standard diagrams (C4, sequence, deployment, ERD, state) for Excalidraw, FigJam or Mermaid. Use when asked to draw, sketch or diagram an architecture, flow or system design, including interview prep.
---

# System Design Diagram

Objetivo: pegar a ideia que está na cabeça do usuário ("tenho uma API que recebe pedido, joga numa fila e um worker processa…") e entregar um diagrama que outro engenheiro entende em 10 segundos, seguindo os padrões que o mercado usa (C4 model, UML, crow's foot, Enterprise Integration Patterns, guias de diagramação da AWS, Azure e Google Cloud).

Arquivos desta skill (leia sob demanda, não todos de uma vez):
- `references/standards.md`: C4, catálogo de diagramas do Azure WAF, arc42, ícones de nuvem. Leia quando precisar justificar uma escolha ou o usuário pedir "padrão de mercado".
- `references/notation.md`: **linguagem visual** (formas, cores, setas, boundaries, sequência UML, ERD, EIP). Leia sempre antes de desenhar.
- `references/diagram-catalog.md`: qual diagrama responde qual pergunta + padrões de system design (cache-aside, outbox, CQRS, saga, DLQ...) e como desenhar cada um.
- `references/formats.md`: Excalidraw (conector e JSON), FigJam (conector Figma / Mermaid), Mermaid, PlantUML.
- `references/interview-mode.md`: roteiro para entrevista e design review.
- `references/spec-format.md`: spec JSON do gerador.
- `scripts/diagram_gen.py`: spec JSON → `.excalidraw` + `.mmd`, com layout, legenda, bindings e validação.
- `assets/example-*.json`: specs de exemplo.

## Fluxo de trabalho

### 1. Entender antes de desenhar
Extraia do texto, código ou repo do usuário:
- **Atores/pontos de entrada**: usuários, apps, sistemas parceiros, cron.
- **Containers**: serviços, APIs, workers, gateways, LBs, CDN.
- **Dados**: bancos (qual), cache, storage, search.
- **Assíncrono**: filas, tópicos, streams.
- **Externos**: o que não é do usuário (pagamento, e-mail, IdP).
- **Fluxos**: quem chama quem, sync ou async, protocolo, e o **happy path**.
- **Limites**: sistema, VPC/região, bounded context, time dono.

Se faltar algo essencial, faça **no máximo uma pergunta**. Caso contrário, assuma o mais razoável e **liste as suposições** na entrega.

Se o usuário passar código, descubra os componentes pelo próprio código: `docker-compose.yml`, manifests de K8s, Terraform, `application.yml`/`.env.example` (URLs de banco e broker), clientes HTTP, producers e consumers de mensagens, rotas de controllers.

### 2. Escolher o(s) diagrama(s)
Use a tabela de `references/diagram-catalog.md`. Regra: **um diagrama por pergunta**. Sequência típica de zoom: Context → Container → (Component | Sequence do fluxo crítico | Deployment).

Para entrevista ou design review, siga `references/interview-mode.md`.

### 3. Aplicar a linguagem visual (resumo de `notation.md`)
- **Título com tipo + escopo** e subtítulo com nível/versão/data. Ex.: "Container diagram: Sistema de Pedidos".
- **Legenda** sempre.
- Cada elemento: **nome + [Tipo: Tecnologia] + descrição curta**.
- Cor = papel (pessoa roxo, client azul, borda ciano, serviço verde, dados amarelo, cache laranja, fila vermelho claro, externo cinza tracejado). Nunca só cor: o tipo também vai no texto.
- Setas **unidirecionais**, do iniciador para a dependência, **rotuladas com verbo + objeto [protocolo]**. Sólida = síncrona; **tracejada = assíncrona**; pontilhada = retorno; triângulo = fluxo de dados/replicação.
- Numere os passos quando o diagrama conta um fluxo.
- Fluxo da **esquerda para a direita** (sequência: de cima para baixo). Externos na borda.
- 5–15 elementos. Passou de ~20 → divida.
- Boundaries tracejados para sistema, VPC, região, bounded context, time.

### 4. Gerar no formato certo
Veja `references/formats.md`. Decisão rápida:
1. **Conector Excalidraw disponível** → leia o `read_me` dele e desenhe por lá com as convenções acima.
2. **Conector Figma disponível e o usuário quer FigJam** → gere Mermaid (flowchart / sequenceDiagram / stateDiagram-v2 / erDiagram; **sem emojis**; C4 nativo não é suportado, então use flowchart + subgraph) e chame `generate_diagram`. Para iterar, reutilize o `fileKey`.
3. **Sem conector** → escreva a spec (`references/spec-format.md`) e rode:
   ```bash
   python3 scripts/diagram_gen.py spec.json -o <nome>
   ```
   Isso gera `<nome>.excalidraw` (abrir em excalidraw.com → Open, ou arrastar o arquivo) e `<nome>.mmd` (Mermaid para README/PR/FigJam/mermaid.live). O script valida o arquivo e falha se houver referências quebradas.
4. **Destino é documentação em repo** → Mermaid em bloco de código (ou C4-PlantUML/Structurizr se o repo já usa).

Tipos que o gerador não cobre (ERD, state, flowchart de decisão, C4 nativo): escreva Mermaid direto, usando os exemplos de `diagram-catalog.md` e `formats.md`.

### 5. Revisar antes de entregar (checklist C4 + Azure WAF)
- [ ] Título diz tipo e escopo? Há legenda?
- [ ] Todo elemento tem nome, tipo, tecnologia (quando aplicável) e responsabilidade?
- [ ] Toda seta tem uma direção só, rótulo específico (nada de "usa") e protocolo entre containers?
- [ ] Sync e async visivelmente diferentes, e não só pela cor?
- [ ] Mesmo nível de abstração em todo o diagrama (nada de classe ao lado de sistema)?
- [ ] O fluxo principal dá pra seguir só olhando o desenho?
- [ ] Sem caixas sobrepostas e sem setas atravessando caixas?
- [ ] Cada componente aparece uma vez só?
- [ ] O diagrama está correto e não engana (ex.: PaaS desenhado dentro de subnet sem estar lá)?
- [ ] Acrônimos explicados?
- [ ] Rodou `--validate` (quando gerou `.excalidraw`)?

### 6. Entregar
- Envie os arquivos (`.excalidraw` e `.mmd`) ou o link do conector.
- Escreva **3–5 linhas**: o que o diagrama mostra e o fluxo principal em uma frase.
- Liste as **suposições** ("assumi que o worker escreve no mesmo Postgres") para o usuário corrigir.
- Ofereça **o próximo zoom**: sequence do fluxo crítico, caminho de falha (timeout, retry, DLQ, compensação), deployment ou ERD.

## Princípios
- Diagrama é comunicação, não arte: clareza > estética.
- Precisão > simplificação: não esconda um componente que muda o comportamento (fila, cache, réplica).
- Consistência entre os diagramas do mesmo sistema: mesmo nome, cor e posição relativa para o mesmo elemento.
- Responda no idioma do usuário (rótulos inclusive), mas mantenha nomes técnicos e de produtos como são (Kafka, PostgreSQL, API Gateway).
