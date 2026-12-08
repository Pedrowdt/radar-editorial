# Análise de vídeos do Radar Editorial v0.2.1

## Instalação no Linux

Use Python 3.10 ou superior e uma versão atual do `yt-dlp` disponível no `PATH`. Se já tiver os dois instalados, confira com `python3 --version` e `yt-dlp --version`. Para instalar o `yt-dlp` em um ambiente isolado, execute a partir da raiz do projeto.

```bash
python3 -m venv ~/.venvs/radar-editorial &&
  source ~/.venvs/radar-editorial/bin/activate &&
  python3 -m pip install 'yt-dlp[default]' &&
  yt-dlp --version
```

O YouTube pode exigir um runtime JavaScript compatível para a extração. Consulte os [requisitos do yt-dlp](https://github.com/yt-dlp/yt-dlp#dependencies) para configurar o runtime no seu ambiente. O analisador usa a biblioteca padrão do Python e funciona sem FFmpeg, chaves de API ou serviços pagos.

## Uso

Execute na raiz do projeto. Substitua o link de exemplo pela URL do vídeo.

```bash
python3 -m analyzer 'https://www.youtube.com/watch?v=jNQXAC9IVRw'
```

Inclua `--texto-limpo` para gerar também a transcrição em TXT, com parágrafos e sem os marcadores de tempo. Use `python3 -m analyzer --version` para conferir a versão instalada.

A CLI aceita links de vídeo `watch`, `youtu.be`, Shorts, lives e embeds em domínios reconhecidos. Se o link também indicar uma playlist, será consultado apenas o vídeo. A extração usa acesso anônimo via `yt-dlp` e baixa apenas a faixa de legenda selecionada.

Buscamos primeiro legendas originais em português, com preferência pela faixa manual dentro desse grupo. Se não houver uma faixa original em português com conteúdo, usamos uma disponível em outro idioma, também com preferência por faixas manuais. A CLI identifica traduções sob demanda pelo parâmetro `tlang` da faixa WebVTT, exclui essas faixas da seleção e registra a contagem em `transcricao.traducoes_ignoradas`. O campo `transcricao.tipo` indica uma faixa original, cuja origem pode ser manual ou automática. A limpeza remove marcações WebVTT e repetições de linhas em legendas automáticas contínuas, mantendo o intervalo de cada trecho aproveitado.

Cada execução cria uma pasta própria dentro de `analises-locais/`. Use `--saida /caminho/privado` para escolher outra pasta. As exportações ficam fora da área publicada por padrão. Mantenha os arquivos gerados em local privado e fora de `docs/`.

- `video.radar.md` apresenta os metadados e o prompt em um bloco copiável. O texto vem agrupado em parágrafos e cada parágrafo exibe o intervalo dos segmentos que o compõem. Cole o bloco no ChatGPT para solicitar resumo executivo, tese central, argumentos principais, conceitos teóricos, referências mencionadas, avaliação editorial e mensagem para WhatsApp.
- `video.radar.json` inclui `video`, `transcricao`, `prompt_chatgpt` e `avisos`. O prompt é agrupado e `transcricao.segmentos` conserva cada trecho limpo com os timestamps do WebVTT. A duração está em segundos e os intervalos dos segmentos em milissegundos. Metadados ausentes aparecem como `null`.
- `video.radar.txt` é opcional e só é gerado com `--texto-limpo` quando existe transcrição. Contém apenas o texto agrupado.

Quando o `yt-dlp` não encontra legendas WebVTT elegíveis ou as faixas estão vazias, a CLI informa **Transcrição indisponível** e exporta os metadados com o motivo. Nesse caso, o código de saída é `0` e o prompt no JSON é `null`. Estreias futuras, transmissões agendadas, lives sem transcrição disponível e replays em processamento recebem diagnósticos específicos quando o `yt-dlp` fornece informação suficiente. Esses casos, falhas de rede, restrições de acesso e erros de download resultam em código `1`. Uma URL inválida resulta em código `2`.

A CLI registra um aviso no terminal, no Markdown e no JSON se o último timestamp da legenda ultrapassar a duração do vídeo em mais de 1 segundo ou terminar mais de 5 segundos antes. Os intervalos originais são preservados. Silêncio e créditos podem explicar o término antecipado.

A cobertura depende das legendas que o YouTube disponibiliza e da capacidade do `yt-dlp` de extraí-las. A precisão de legendas automáticas varia. A CLI foi implementada para Linux. O JSON pode ser consumido futuramente por um app Android.

## Testes automatizados

```bash
python3 -m unittest discover -s tests -v
```

Os testes usam legendas sintéticas e simulam o `yt-dlp` para rodar offline.
