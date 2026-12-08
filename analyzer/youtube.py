"""Validação de URLs e integração com o executável yt-dlp."""

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from .transcript import parse_vtt


class ExtractionError(Exception):
    """Falha ao extrair metadados ou legendas."""


def _diagnostic(detail: str) -> str:
    if re.search(r"\bpremieres? in\b|\bpremiere will begin\b", detail, re.I):
        return f"Estreia futura no YouTube. {detail}"
    if re.search(r"\b(?:live event|live stream|livestream) (?:will (?:begin|start)|has not started)\b|\bbegins in\b", detail, re.I):
        return f"A transmissão ainda não começou. {detail}"
    if re.search(r"\blive stream recording is not available\b|\blive stream is not available\b", detail, re.I):
        return f"O replay da transmissão está indisponível. {detail}"
    return detail


def canonical_url(value: str) -> str:
    message = "Informe uma URL válida de um vídeo individual do YouTube."
    try:
        url = urlsplit(value.strip())
        port = url.port
    except ValueError as exc:
        raise ValueError(message) from exc
    if (
        url.scheme not in {"http", "https"}
        or url.username is not None
        or port not in {None, {"http": 80, "https": 443}[url.scheme]}
    ):
        raise ValueError(message)

    parts = url.path.split("/")
    video_id = ""
    if url.hostname == "youtu.be" and len(parts) == 2:
        video_id = parts[1]
    elif url.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if url.path == "/watch":
            ids = parse_qs(url.query, keep_blank_values=True).get("v", [])
            if len(ids) == 1:
                video_id = ids[0]
        elif len(parts) == 3 and parts[1] in {"shorts", "live", "embed"}:
            video_id = parts[2]

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError(message)
    return f"https://www.youtube.com/watch?v={video_id}"


def _yt_dlp(url: str, *options: str) -> str:
    command = [
        "yt-dlp", "--ignore-config", "--no-cache-dir", "--no-playlist",
        "--skip-download", "--socket-timeout", "20", "--retries", "0",
        "--extractor-retries", "0", "--extractor-args", "youtube:skip=translated_subs",
        *options, "--", url,
    ]
    try:
        process = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace",
            timeout=90, check=False,
        )
    except FileNotFoundError as exc:
        raise ExtractionError("yt-dlp não encontrado no PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError("Tempo limite excedido na consulta ao YouTube.") from exc
    if process.returncode:
        detail = process.stderr.strip().splitlines()
        raise ExtractionError(_diagnostic(detail[-1]) if detail else "O yt-dlp encerrou com erro.")
    return process.stdout


def _subtitle_inventory(info: dict) -> tuple[list[tuple[str, str]], int]:
    tracks = []
    translated = 0
    for field, source in (("subtitles", "manual"), ("automatic_captions", "automatica")):
        for code, formats in (info.get(field) or {}).items():
            if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*", code):
                continue
            # O yt-dlp escolhe o último formato com a extensão solicitada.
            vtt = next((item for item in reversed(formats) if item.get("ext") == "vtt"), None)
            if vtt is None:
                continue
            params = parse_qs(urlsplit(vtt.get("url") or "").query)
            if "tlang" in params:
                translated += 1
            else:
                tracks.append((code, source))

    def priority(track: tuple[str, str]) -> tuple:
        code, source = track
        language = code.lower()
        return (
            language.split("-")[0] != "pt",
            source != "manual",
            not language.endswith("-orig"),
            language != "pt-br",
            language,
        )

    return sorted(tracks, key=priority), translated


def subtitle_tracks(info: dict) -> list[tuple[str, str]]:
    return _subtitle_inventory(info)[0]


def extract(url: str) -> tuple[dict, dict]:
    expected_id = url.rsplit("=", 1)[-1]
    try:
        info = json.loads(_yt_dlp(url, "--dump-single-json"))
    except json.JSONDecodeError as exc:
        raise ExtractionError("O yt-dlp retornou metadados inválidos.") from exc
    if not isinstance(info, dict) or info.get("id") != expected_id:
        raise ExtractionError("O yt-dlp retornou dados de um vídeo inesperado.")
    if info.get("availability") in {"private", "premium_only", "subscriber_only", "needs_auth"}:
        raise ExtractionError("Vídeo com acesso restrito no YouTube.")
    live_status = info.get("live_status")
    if live_status == "is_upcoming":
        raise ExtractionError("A transmissão ou estreia agendada ainda não começou.")
    if live_status == "post_live":
        raise ExtractionError("A transmissão terminou e o replay ainda está sendo processado.")

    date = info.get("upload_date") or info.get("release_date")
    video = {
        "id": expected_id,
        "url": url,
        "titulo": info.get("title"),
        "canal": info.get("channel") or info.get("uploader"),
        "duracao_segundos": info.get("duration"),
        "data": datetime.strptime(date, "%Y%m%d").date().isoformat() if date else None,
    }

    tracks, translated = _subtitle_inventory(info)
    if tracks:
        with TemporaryDirectory(prefix="radar-legendas-") as directory:
            for code, source in tracks:
                automatic = source == "automatica"
                flag = "--write-auto-subs" if automatic else "--write-subs"
                template = Path(directory) / "legenda.%(ext)s"
                _yt_dlp(
                    url, flag, "--sub-langs", code, "--sub-format", "vtt",
                    "--output", str(template),
                )
                path = template.with_name(f"legenda.{code}.vtt")
                if not path.is_file():
                    raise ExtractionError(f"O yt-dlp anunciou a legenda {code}, mas não a salvou.")
                try:
                    segments = parse_vtt(path.read_text(encoding="utf-8-sig"), rolling=automatic)
                except ValueError as exc:
                    raise ExtractionError(f"Legenda {code} inválida: {exc}") from exc
                path.unlink()
                if segments:
                    return video, {
                        "status": "disponivel", "idioma": code, "origem": source,
                        "tipo": "original", "traducoes_ignoradas": translated,
                        "segmentos": segments, "motivo": None,
                    }

    if live_status == "is_live":
        raise ExtractionError("A transmissão está em andamento e ainda não oferece uma transcrição.")
    reason = ("As faixas WebVTT disponíveis não contêm texto." if tracks
              else "O yt-dlp não encontrou faixas de legenda WebVTT para este vídeo.")
    if translated:
        reason += " As traduções automáticas encontradas foram ignoradas."
    return video, {
        "status": "indisponivel", "idioma": None, "origem": None,
        "tipo": None, "traducoes_ignoradas": translated,
        "segmentos": [], "motivo": reason,
    }
