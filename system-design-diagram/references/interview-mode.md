# Modo entrevista / design review

Quando o usuário estiver se preparando para entrevista de system design, ou conduzindo um design review, o diagrama acompanha um roteiro. Os frameworks de mercado (Alex Xu "4 steps", RESHADED, Exponent, Hello Interview) convergem no mesmo fluxo.

## Fluxo padrão (~45 min) e o que desenhar em cada passo

| Passo | Tempo | O que produzir |
|---|---|---|
| 1. Requisitos | 5–7 min | Nota/quadro: requisitos **funcionais** (3–5 bullets) e **não funcionais** (latência, disponibilidade, consistência, escala, durabilidade). Fora de escopo explícito |
| 2. Estimativa | ~5 min | Nota com DAU, RPS médio/pico, razão leitura:escrita, tamanho de dados/ano, banda. Números redondos, mostre a conta |
| 3. API / interface | ~5 min | Lista de endpoints (`POST /orders`, `GET /orders/{id}?cursor=`) ou eventos. Lembre de paginação e idempotência |
| 4. Modelo de dados | ~5 min | ERD pequeno ou tabela de entidades + escolha de banco (e por quê) |
| 5. High-level design | 10–15 min | **Container diagram** com o caminho de escrita e de leitura numerados. Cubra o sistema inteiro antes de aprofundar |
| 6. Deep dive | 10–20 min | 2–3 pontos críticos: um **sequence** do fluxo mais difícil + diagramas de zoom (sharding, cache, fila) |
| 7. Trade-offs e gargalos | ~5 min | Notas sobre o diagrama: SPOFs, hot partitions, consistência eventual, custos; e o que mudaria com 10x de escala |

## Layout de quadro para entrevista (um board só)
```
┌──────────────────────────┬─────────────────────────────┐
│ Requisitos (F / NF)      │ Estimativas                 │
├──────────────────────────┼─────────────────────────────┤
│ API                      │ Modelo de dados             │
├──────────────────────────┴─────────────────────────────┤
│ High-level design (container, fluxo numerado)          │
├────────────────────────────────────────────────────────┤
│ Deep dives (sequence / zoom)  │ Trade-offs & gargalos  │
└────────────────────────────────────────────────────────┘
```
No Excalidraw, use frames ou retângulos tracejados como seções; cada seção com título.

## Dicas que aparecem em todos os frameworks
- Escreva os requisitos e volte a eles para justificar decisões.
- Desenhe primeiro uma versão simples que funcione; depois escale.
- Mostre setas para **leitura e escrita**.
- Não vá fundo em um componente antes de cobrir o sistema todo.
- Diga trade-offs em voz alta e anote no diagrama ("Escolhi Cassandra: escrita alta, consulta por chave; perdemos joins").
- Sinais de senioridade: paginação por cursor, idempotência, backpressure, observabilidade, modos de falha, custo.

## Perguntas que a skill pode fazer para completar o desenho (no máximo uma por vez)
- Qual a escala esperada (usuários/RPS)?
- Leitura ou escrita domina?
- Consistência forte é necessária em algum ponto (pagamento, estoque)?
- Algum requisito de latência ou região?
- Já existe stack definida (cloud, linguagem, banco)?
