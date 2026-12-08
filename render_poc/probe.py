"""Executa uma bateria privada e emite somente métricas agregadas."""

import json
import os
import re
import resource
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from statistics import median

from analyzer.youtube import ExtractionError, canonical_url, extract

EXPECTED = {"manual", "automatica", "indisponivel"}
BATCH_SECONDS = 300
CASE_SECONDS = 60
MAX_CASES = 8
FILE_BYTES = 8 * 1024 * 1024
DIAGNOSTICS = {
    "http_429": r"\b429\b|too many requests",
    "http_403": r"\b403\b|forbidden",
    "desafio_antibot": r"not a bot|captcha|proof of origin|po token",
    "acesso_restrito": r"sign in|acesso restrito|age.restricted|members.only",
    "timeout": r"tempo limite|timed out",
    "rede": r"temporary failure in name resolution|name or service not known|"
    r"failed to resolve|network is unreachable|connection refused|operation not permitted",
}


def load_cases(raw):
    if len(raw) > 8192:
        raise ValueError
    manifest = json.loads(raw)
    if not isinstance(manifest, list) or not 3 <= len(manifest) <= MAX_CASES:
        raise ValueError
    cases = []
    for case in manifest:
        if not isinstance(case, dict) or set(case) != {"url", "esperada"}:
            raise ValueError
        url, expected = case["url"], case["esperada"]
        if not isinstance(url, str) or not isinstance(expected, str) or expected not in EXPECTED:
            raise ValueError
        cases.append((expected, canonical_url(url)))
    if {expected for expected, _ in cases} != EXPECTED or len({url for _, url in cases}) != len(cases):
        raise ValueError
    return cases


def extract_status(url):
    resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_BYTES, FILE_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        _, transcript = extract(canonical_url(url))
    except ExtractionError as exc:
        for status, pattern in DIAGNOSTICS.items():
            if re.search(pattern, str(exc), re.IGNORECASE):
                return status
        return "falha_extracao"
    if transcript["status"] == "disponivel" and transcript["segmentos"]:
        return transcript["origem"]
    return "indisponivel"


def run_case(url, timeout):
    with tempfile.TemporaryDirectory(prefix="radar-poc-") as directory:
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "TMPDIR": directory,
            "HOME": directory,
            "XDG_CACHE_HOME": directory,
        }
        with subprocess.Popen(
            [sys.executable, "-m", "render_poc.probe", "--worker"],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, start_new_session=True,
        ) as process:
            try:
                output, _ = process.communicate(url, timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                return "timeout"
        status = output.strip()
        if process.returncode == 0 and status in EXPECTED | DIAGNOSTICS.keys() | {"falha_extracao"}:
            return status
        return "falha_worker"


def evaluate(cases):
    started = time.monotonic()
    timings = []
    failures = Counter()
    expected_available = sum(expected != "indisponivel" for expected, _ in cases)
    matched = extracted = 0
    for expected, url in cases:
        case_started = time.monotonic()
        remaining = BATCH_SECONDS - (case_started - started)
        if remaining <= 0:
            failures["orcamento_esgotado"] += 1
            continue
        actual = run_case(url, min(CASE_SECONDS, remaining))
        timings.append(time.monotonic() - case_started)
        matched += actual == expected
        extracted += expected != "indisponivel" and actual in {"manual", "automatica"}
        if actual != expected:
            failures[actual if actual not in EXPECTED else "expectativa_divergente"] += 1
    return {
        "casos": len(cases),
        "executados": len(timings),
        "esperadas_com_legenda": expected_available,
        "legendas_extraidas": extracted,
        "taxa_extracao": round(extracted / expected_available, 4),
        "expectativas_atendidas": matched,
        "falhas": dict(failures),
        "segundos_bateria": round(time.monotonic() - started, 2),
        "mediana_segundos": round(median(timings), 2) if timings else None,
        "maximo_segundos": round(max(timings), 2) if timings else None,
    }


def main():
    if sys.argv[1:] == ["--worker"]:
        print(extract_status(sys.stdin.read(512)), flush=True)
        return 0
    try:
        cases = load_cases(os.environ.get("RADAR_POC_CASES", ""))
    except ValueError:
        print('{"erro":"amostra_invalida"}', flush=True)
        return 2
    try:
        summary = evaluate(cases)
    except Exception:
        print('{"erro":"falha_administrativa"}', flush=True)
        return 1
    print(json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
