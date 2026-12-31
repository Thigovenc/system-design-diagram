# Tutorial: do zero ao primeiro diagrama

[English](tutorial.md) · **Português (BR)**

Este guia mostra como instalar a skill, gerar o primeiro diagrama de um sistema seu e evoluir o desenho com o tempo. Leva uns 10 minutos.

## Sumário
- [1. Instalar](#1-instalar)
- [2. O primeiro diagrama](#2-o-primeiro-diagrama)
- [3. O que você recebe](#3-o-que-você-recebe)
- [4. Abrir e editar os arquivos](#4-abrir-e-editar-os-arquivos)
- [5. Corrigir e evoluir o diagrama](#5-corrigir-e-evoluir-o-diagrama)
- [6. Pedidos que funcionam bem](#6-pedidos-que-funcionam-bem)
- [7. Dicas](#7-dicas)
- [8. Problemas comuns](#8-problemas-comuns)

## 1. Instalar

### No Claude Code (recomendado para usar dentro de um projeto)
O Claude Code lê os arquivos do repositório direto, então a skill consegue montar o diagrama a partir do seu código.

```bash
git clone https://github.com/Thigovenc/system-design-diagram.git
cp -r system-design-diagram/system-design-diagram ~/.claude/skills/     # vale para todos os projetos
# ou, só para um projeto:
cp -r system-design-diagram/system-design-diagram <seu-projeto>/.claude/skills/
```

Abra uma sessão nova do Claude Code depois de copiar. A skill é carregada sozinha quando você pede um diagrama.

### No app do Claude (web ou desktop)
Gere o pacote e envie em *Customize → Skills*:
```bash
cd system-design-diagram
zip -r system-design-diagram.skill system-design-diagram
```
No app, a skill não enxerga seu repositório: anexe os arquivos (por exemplo o `docker-compose.yml`), conecte o GitHub ou descreva o sistema em palavras.

### Opcionais, que deixam o resultado melhor
| O quê | Para quê | Como |
|---|---|---|
| Python 3.11+ | gerar os arquivos | normalmente já instalado |
| PyYAML | importar `docker-compose.yml` e manifests do Kubernetes | `pip install pyyaml` |
| Node.js + Playwright | a skill renderiza o diagrama em PNG e **olha a imagem** antes de entregar | instale o Node e rode `pip install playwright && python3 -m playwright install chromium` |
| Conector Excalidraw | desenhar direto no Excalidraw, sem arquivo | conecte nas configurações do Claude |
| Conector Figma | gerar direto no FigJam | conecte nas configurações do Claude |

Sem Node e Playwright, a skill funciona do mesmo jeito: ela confere o layout pelo lint e avisa que pulou a revisão da imagem.

## 2. O primeiro diagrama

Abra o Claude Code na raiz do seu projeto e peça:

> Desenha o system design desse sistema.

O que acontece por trás:
1. **Leitura do projeto.** Se houver `docker-compose.yml`, manifests do Kubernetes ou saída do `terraform show -json`, o importador monta um rascunho com serviços, bancos, filas e conexões. Depois a skill complementa com o código: URLs em `application.yml` e `.env.example`, clientes HTTP, quem publica e quem consome mensagens.
2. **Escolha do diagrama.** "System design" vira o diagrama de containers do C4 (nível 2). Se faltar algo essencial, ela faz no máximo uma pergunta; o resto ela assume e lista como suposição.
3. **Geração** dos arquivos `.excalidraw` e `.mmd`.
4. **Revisão.** Ela renderiza, lê o lint (caixas sobrepostas, setas cruzando caixas, rótulos colidindo), corrige e gera de novo, até três vezes.
5. **Entrega**, com um resumo curto e a lista de suposições.

Não tem projeto à mão? Descreva o sistema em palavras:

> Desenha o system design: app mobile chama um API Gateway, que manda pro serviço de pedidos (Java). O serviço grava no Postgres, usa Redis de cache e publica um evento no Kafka. Um worker em Go consome e cobra no Stripe.

## 3. O que você recebe

| Arquivo | Para quê |
|---|---|
| `<nome>.excalidraw` | o desenho editável, com caixas, setas com rótulo e protocolo, fronteiras, título e legenda |
| `<nome>.mmd` | o mesmo diagrama em Mermaid, para README, PR, ADR, Notion ou Confluence |
| `<nome>.arch.mmd` | só se você pedir ícones: diagrama Mermaid com o ícone de cada tecnologia |

Junto vem, na resposta:
- **3 a 5 linhas** sobre o que o diagrama mostra e qual é o fluxo principal;
- **as suposições**, como "assumi que o worker grava no mesmo Postgres". Leia com atenção: é aqui que você corrige o que o código não deixava claro;
- **a sugestão do próximo zoom**: o diagrama de sequência do fluxo crítico, o caminho de falha, o deployment ou o modelo de dados.

## 4. Abrir e editar os arquivos

**`.excalidraw`**
- No navegador: entre em [excalidraw.com](https://excalidraw.com), menu → *Open*, e escolha o arquivo.
- No VS Code: instale a extensão *Excalidraw* e abra o arquivo direto no editor.
- Mova caixas, escreva notas e mude cores à vontade. A skill respeita isso quando você pede uma atualização (veja a seção 5).

**`.mmd`**
- No GitHub e no GitLab: cole dentro de um bloco ` ```mermaid ` num `.md` que eles desenham.
- Em [mermaid.live](https://mermaid.live): cole para ver e exportar em PNG ou SVG.

Uma sugestão: guarde os dois arquivos no repositório, por exemplo em `docs/architecture/`. Assim o diagrama evolui junto com o código e aparece nos PRs.

## 5. Corrigir e evoluir o diagrama

**Corrigir uma suposição:** responda em linguagem natural.
> O notification-worker não grava no Postgres, ele só lê da fila e chama o SendGrid. Corrige o diagrama.

**Atualizar depois de mudar o sistema:** aponte o arquivo existente.
> Adicionei um serviço de antifraude que o serviço de pedidos chama antes de cobrar. Atualiza o `docs/architecture/orders.excalidraw`.

Na atualização:
- as caixas que já existiam **ficam onde você as arrastou**;
- notas, formas e setas que você fez à mão **são mantidas**;
- só entra o que é novo e só sai o que foi removido;
- a resposta diz o que foi adicionado, removido e mantido.

## 6. Pedidos que funcionam bem

| Você quer | Peça assim |
|---|---|
| Visão geral do sistema | "Desenha o system design desse repositório." |
| Como uma requisição percorre o sistema | "Faz o diagrama de sequência do checkout, incluindo o que acontece quando o pagamento dá timeout." |
| Como está em produção | "Faz o diagrama de deployment a partir do Terraform." (rode antes `terraform show -json > tf.json`) |
| O que roda no cluster | "Desenha o que tem nos manifests do Kubernetes da pasta `k8s/`." |
| O sistema no mundo, para gente de negócio | "Faz o diagrama de contexto C4: quem usa o sistema e com quais sistemas externos ele conversa." |
| O modelo de dados | "Faz o diagrama ER das entidades de pedido." |
| Treinar para entrevista | "Me ajuda a desenhar um encurtador de URL como numa entrevista de system design." |
| Para slides | "Faz com o tema de alto contraste." |
| Com ícones oficiais da AWS | "Usa os ícones da AWS: baixei o `aws-architecture-icons.excalidrawlib`." |
| No FigJam | "Gera no FigJam." (precisa do conector Figma) |

Peça em português ou em inglês: o diagrama sai no idioma do pedido.

## 7. Dicas

- **Diga para quem é o diagrama.** "Para o time de produto" leva a um diagrama de contexto; "para o time de plataforma" leva a um de deployment.
- **Um diagrama, um nível.** Se o desenho ficou cheio demais, peça para dividir: um container diagram geral e um de sequência para o fluxo mais importante.
- **Use os nomes do negócio.** "O serviço de pedidos *publica OrderPlaced*" é melhor do que "envia mensagem". A skill usa os verbos que você usar.
- **Revise as suposições sempre.** O código diz quem fala com quem, mas nem sempre diz *por quê*.

## 8. Problemas comuns

| Problema | Solução |
|---|---|
| A skill não foi usada | Peça pelo nome: "usa a skill system-design-diagram". No Claude Code, confira se a pasta está em `~/.claude/skills/system-design-diagram/` (com o `SKILL.md` dentro) e abra uma sessão nova |
| "pip install pyyaml" ao importar | Instale o PyYAML: `pip install pyyaml` |
| Arquivos `.tf` não são lidos | O importador lê a saída do `terraform show -json`. Rode `terraform show -json > tf.json` e aponte o `tf.json`, ou deixe a skill ler o HCL sozinha |
| "PNG review was skipped" | Faltam Node ou Playwright (veja a seção 1). O diagrama sai igual, só sem a conferência visual |
| Ícones viram "?" no `.arch.mmd` | GitHub e GitLab não carregam pacotes de ícones; use o `.mmd` normal lá. Em sites próprios, veja "Official icons" em [`formats.md`](../system-design-diagram/references/formats.md) |
| Ícones pretos no Mermaid 13 | Registre o pacote com `flattenGradients` (veja o mesmo trecho do `formats.md`) |
| O desenho não ficou bom | Diga o que incomoda ("a fila ficou longe do worker", "separa leitura e escrita"). A skill ajusta a posição das caixas e gera de novo |
