# Prova de conceito do Radar Editorial no Render Free

O serviço testa a extração anônima de legendas pelo analyzer v0.2.1 a partir da instância web do Render. A imagem padrão serve apenas `GET /healthz` e `HEAD /healthz`, com resposta fixa. O Pages, o coletor e suas automações continuam com o fluxo existente.

## Configuração para aprovação

A criação do serviço já dispara o primeiro deploy. Só aplique o Blueprint ou confirme a criação manual depois da aprovação. A branch precisa estar disponível no GitHub. O primeiro deploy deve usar o comando padrão, com a bateria desativada.

| Campo no Render | Valor |
| --- | --- |
| Tipo e plano | Web Service, Free |
| Repositório e branch | Radar Editorial, `feature/analise-videos` |
| Runtime | Docker |
| Root Directory | Em branco, raiz do repositório |
| Dockerfile Path | `./render_poc/Dockerfile` |
| Docker Context | `.` |
| Health Check Path | `/healthz` |
| Auto-Deploy | Off |
| Docker Command | Em branco para usar o comando padrão da imagem |
| Variáveis da prova de conceito no primeiro deploy | Nenhuma |

Use uma conta sem meio de pagamento cadastrado e confirme o plano Free antes de criar o serviço. A imagem instala Python 3.12, Gunicorn 27.0.1, Deno 2.9.8 e yt-dlp 2026.12.06 com as dependências padrão, incluindo EJS. A construção instala dependências. A extração roda na instância web, cujo IP e limites são os que se deseja testar. [Plano gratuito](https://render.com/docs/free) · [Configuração de Blueprints](https://render.com/docs/blueprint-spec)

## Preparar a amostra privada

Use de três a oito vídeos públicos e já publicados, com pelo menos um caso de cada classe e dois vídeos do painel RSS. Inclua legendas manuais, automáticas e um controle sem faixa utilizável. Confirme as expectativas antes de medir, de preferência em uma rede local comum e com a mesma versão de yt-dlp. Compare com o menu de legendas do YouTube se a extração local falhar. Ausência de legendas é diferente de falha de acesso, inclusive para o controle.

Na sessão de preparação foi montado `analises-locais/render-poc-casos.json` a partir de exportações locais anteriores. São cinco vídeos, dois deles do Radar, com uma faixa manual, três automáticas e um controle indisponível. O arquivo tem permissão 0600 e é ignorado pelo Git. Como ele não acompanha o clone, em outra máquina monte a amostra em arquivo privado seguindo este formato, substituindo os exemplos sintéticos pelos links verificados.

```json
[
  {"url": "https://youtu.be/AAAAAAAAAAA", "esperada": "manual"},
  {"url": "https://youtu.be/BBBBBBBBBBB", "esperada": "automatica"},
  {"url": "https://youtu.be/CCCCCCCCCCC", "esperada": "indisponivel"}
]
```

## Executar a bateria no serviço

Render Free não oferece Shell, SSH, pre-deploy command ou execução avulsa gratuita. O comando administrativo é selecionado por quem tem acesso ao painel do Render, no campo **Docker Command**. O processo roda uma bateria na inicialização e depois sobe o servidor de saúde. Enquanto esse comando estiver configurado, um reinício ou despertar pode repetir a bateria. [Acesso Shell e SSH](https://render.com/docs/ssh) · [Comandos de deploy](https://render.com/docs/deploys)

1. No deploy padrão, confirme `200` em `/healthz` e `404` na raiz. Meça o tempo até o primeiro `200` após pelo menos 15 minutos sem tráfego externo. Registre status intermediários e latência de uma chamada seguinte com a instância acordada. Não mantenha pings durante o período de inatividade.
2. Se estiver aprovado o uso de **métricas agregadas nos logs privados do serviço**, configure `RADAR_POC_CASES` na aba Environment com o JSON da amostra, sem ecoar o valor, e configure o Docker Command para `/bin/sh render_poc/start.sh probe`. Inicie o deploy experimental manualmente se a alteração das configurações ainda não tiver iniciado um. Nenhuma chamada HTTP aciona a extração.
3. No painel privado, anote a taxa de extração sobre vídeos esperados com legenda, o total de expectativas atendidas, duração total, mediana, máximo e contagem por categoria. Compare o tempo até a saúde responder com o modo padrão. Com a bateria ativa, o tempo até a saúde inclui a extração. Um timeout do cliente durante a subida não determina o resultado da bateria. Se o serviço ficar sem responder, consulte os eventos de deploy.
4. Repita a mesma amostra em outra janela antes de decidir. Depois, remova a variável, restaure o Docker Command padrão e confirme a saúde. Suspenda o serviço quando terminar a prova de conceito.

A bateria roda um caso por vez, com até 60 s por caso e 300 s para o conjunto. Ao expirar o prazo, encerra o grupo de subprocessos. Cada processo de extração e seus descendentes herdam 45 s de CPU e 8 MiB por arquivo. O teto de RAM é o da instância contratada. Os arquivos de legenda ficam em diretórios temporários por caso, e o analyzer pede apenas metadados e legendas. O teste não usa cookies pessoais, proxies ou configurações locais do yt-dlp.

O comando envia somente métricas operacionais agregadas. URLs, IDs, títulos, texto, prompts, respostas brutas do yt-dlp e resultados por vídeo ficam fora dos logs. A imagem exclui os arquivos locais de análise e os dados do Pages de seu contexto de build. Não use logs públicos, armazenamento público ou artefatos para registrar o experimento. Se métricas agregadas também precisarem ficar fora dos logs privados, a validação remota fica pendente de um canal administrativo alternativo aprovado.

## Interpretar os resultados

Registre a data, região, estado frio ou acordado, versão da imagem, tempos HTTP e resumo agregado em um registro privado. Um HTTP 429, HTTP 403, desafio antibot ou acesso restrito entra em uma categoria fixa, sem copiar a mensagem original. Falha de rede, prazo esgotado e expectativa divergente são contabilizados separadamente. Se casos ficarem fora do orçamento global, a taxa continua usando o total planejado no denominador.

Avance para OAuth e interface móvel se a extração das faixas esperadas se repetir nas duas rodadas e o controle for classificado corretamente. Se houver bloqueios recorrentes em vídeos disponíveis na rede local, encerre a validação no Render e avalie Termux. Divergências de legenda em apenas um vídeo exigem conferir a amostra antes de atribuir a falha ao provedor.

## Validação local

```bash
set -e
sh -n render_poc/start.sh
python3 -m unittest discover -s tests -v
git diff --check
```
