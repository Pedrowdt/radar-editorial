"""Limpeza de legendas WebVTT com preservação dos intervalos dos segmentos."""

import html
import re


_TIMESTAMP = r"(?:\d{2,}:)?[0-5]\d:[0-5]\d\.\d{3}"
_TIMING = re.compile(rf"^({_TIMESTAMP})[ \t]+-->[ \t]+({_TIMESTAMP})(?:[ \t].*)?$")


def _milliseconds(value: str) -> int:
    clock, fraction = value.split(".")
    seconds = 0
    for component in clock.split(":"):
        seconds = 60 * seconds + int(component)
    return 1000 * seconds + int(fraction)


def timestamp(milliseconds: int) -> str:
    seconds, fraction = divmod(milliseconds, 1000)
    minutes, second = divmod(seconds, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}:{second:02d}.{fraction:03d}"


def paragraphs(segments: list[dict]) -> list[dict]:
    """Agrupa a apresentação sem alterar os segmentos da transcrição."""
    result = []
    current = []
    words = 0
    for segment in segments:
        count = len(segment["texto"].split())
        pause = current and segment["inicio_ms"] - current[-1]["fim_ms"] > 2000
        sentence_end = current and re.search(r"""[.!?…]["»”')\]]*$""", current[-1]["texto"])
        if current and (pause or words + count > 100 or (words >= 60 and sentence_end)):
            result.append(_paragraph(current))
            current = []
            words = 0
        current.append(segment)
        words += count
    if current:
        result.append(_paragraph(current))
    return result


def _paragraph(parts: list[dict]) -> dict:
    return {
        "inicio_ms": parts[0]["inicio_ms"],
        "fim_ms": max(part["fim_ms"] for part in parts),
        "texto": " ".join(part["texto"] for part in parts),
    }


def duration_notice(duration: float | None, segments: list[dict]) -> dict | None:
    if duration is None or not segments:
        return None
    end = max(segment["fim_ms"] for segment in segments)
    duration_ms = round(duration * 1000)
    difference = end - duration_ms
    if difference > 1000:
        message = f"O último timestamp da legenda ultrapassa a duração do vídeo em {difference / 1000:.3f} s."
    elif difference < -5000:
        message = (f"A legenda termina {-difference / 1000:.3f} s antes do fim do vídeo. "
                   "Pode haver silêncio, créditos ou conteúdo sem legenda.")
    else:
        return None
    return {
        "codigo": "divergencia_duracao", "mensagem": message,
        "duracao_ms": duration_ms, "fim_legenda_ms": end, "diferenca_ms": difference,
    }


def parse_vtt(content: str, *, rolling: bool = False) -> list[dict]:
    normalized = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n(?:[ \t]*\n)+", normalized.strip())
    if not re.fullmatch(r"WEBVTT(?:[ \t].*)?", blocks[0].split("\n", 1)[0]):
        raise ValueError("cabeçalho WebVTT ausente")

    segments = []
    previous_lines: list[str] = []
    previous_end = -1
    for block in blocks[1:]:
        lines = block.splitlines()
        if lines[0].split(maxsplit=1)[0] in {"NOTE", "STYLE", "REGION"}:
            continue
        index = 0 if "-->" in lines[0] else 1
        timing = _TIMING.fullmatch(lines[index]) if index < len(lines) else None
        if timing is None:
            continue
        start, end = map(_milliseconds, timing.groups())
        if end <= start:
            continue
        cleaned = [
            " ".join(html.unescape(re.sub(r"<[^<>]*>", "", line)).split())
            for line in lines[index + 1:]
        ]
        cleaned = [line for line in cleaned if line]
        novel = cleaned
        if rolling and start <= previous_end:
            for size in range(min(len(previous_lines), len(cleaned)), 0, -1):
                if previous_lines[-size:] == cleaned[:size]:
                    novel = cleaned[size:]
                    break
        previous_lines, previous_end = cleaned, end
        if novel:
            segments.append({"inicio_ms": start, "fim_ms": end, "texto": " ".join(novel)})

    return segments
