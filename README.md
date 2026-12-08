# Radar Editorial
Coletor RSS experimental, sem dependências externas. Execute `python3 coletor.py` na raiz. O relatório informa falhas por canal e preserva registros anteriores. A resolução automática dos IDs pode falhar se o YouTube bloquear a coleta. O RSS não fornece duração ou transcrição. Não há controle de publicação nem curadoria automática nesta versão.

GitHub Actions executa a cada seis horas e manualmente. Consulte docs/relatorio.md no repositório. Para GitHub Pages, use a pasta /docs da branch principal, se disponível. O deploy de Pages pode exigir configuração adicional, pois commits feitos com GITHUB_TOKEN não disparam necessariamente builds de Pages.

## Análise de vídeos v0.2.1

A CLI em `analyzer/` recebe um link do YouTube, recupera os metadados e as legendas disponíveis e prepara um prompt para copiar no ChatGPT. Consulte o [guia de instalação e uso](analyzer/README.md).
