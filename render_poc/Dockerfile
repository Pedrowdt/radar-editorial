FROM denoland/deno:bin-2.9.8 AS deno
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=deno /deno /usr/local/bin/deno
COPY render_poc/requirements.txt /app/render_poc/requirements.txt
RUN pip install --no-cache-dir -r render_poc/requirements.txt \
    && deno --version \
    && yt-dlp --version
COPY analyzer/*.py /app/analyzer/
COPY render_poc/health.py render_poc/probe.py render_poc/start.sh /app/render_poc/

USER 65534:65534
EXPOSE 10000
CMD ["/bin/sh", "render_poc/start.sh"]
