import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from wsgiref.validate import validator
from wsgiref.util import setup_testing_defaults

from render_poc.health import application
from render_poc.probe import evaluate, load_cases, run_case


class HealthTest(unittest.TestCase):
    def test_health_only(self):
        for method, path, query, expected in (
            ("GET", "/healthz", "", "200"),
            ("HEAD", "/healthz", "", "200"),
            ("POST", "/healthz", "", "405"),
            ("GET", "/healthz", "sintetico", "404"),
            ("GET", "/extract", "", "404"),
        ):
            with self.subTest(method=method, path=path, query=query):
                env = {}
                setup_testing_defaults(env)
                env.update(REQUEST_METHOD=method, PATH_INFO=path, QUERY_STRING=query)
                status = []
                response = validator(application)(env, lambda s, h: status.append(s))
                try:
                    body = b"".join(response)
                finally:
                    response.close()
                self.assertTrue(status[0].startswith(expected))
                self.assertEqual(body, b'{"ok":true}\n' if expected == "200" and method == "GET" else b"")


class ProbeTest(unittest.TestCase):
    def test_manifest_requires_distinct_videos_and_all_categories(self):
        manifest = [
            {"url": "https://youtu.be/AAAAAAAAAAA", "esperada": "manual"},
            {"url": "https://youtu.be/BBBBBBBBBBB", "esperada": "automatica"},
            {"url": "https://youtu.be/CCCCCCCCCCC", "esperada": "indisponivel"},
        ]
        self.assertEqual(len(load_cases(json.dumps(manifest))), 3)
        manifest[-1]["url"] = "https://www.youtube.com/watch?v=AAAAAAAAAAA"
        with self.assertRaises(ValueError):
            load_cases(json.dumps(manifest))

    def test_worker_returns_only_categorized_failure_and_is_killed_on_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "yt-dlp"
            fake.write_text('#!/bin/sh\nprintf "ERROR: %s HTTP Error 429\\n" "$*" >&2\nexit 1\n')
            fake.chmod(0o700)
            with patch.dict(os.environ, PATH=f"{directory}:{os.defpath}"):
                self.assertEqual(run_case("https://youtu.be/AAAAAAAAAAA", 5), "http_429")
                fake.write_text("#!/bin/sh\nsleep 20\n")
                self.assertEqual(run_case("https://youtu.be/AAAAAAAAAAA", 0.5), "timeout")

    def test_summary_contains_only_aggregate_telemetry(self):
        cases = [("manual", "privado-a"), ("automatica", "privado-b"),
                 ("indisponivel", "privado-c"), ("manual", "privado-d")]
        with patch("render_poc.probe.run_case", side_effect=[
            "manual", "automatica", "indisponivel", "http_429"
        ]) as run:
            summary = evaluate(cases)
        self.assertEqual(run.call_count, 4)
        self.assertEqual(summary["legendas_extraidas"], 2)
        self.assertEqual(summary["esperadas_com_legenda"], 3)
        self.assertEqual(summary["expectativas_atendidas"], 3)
        self.assertEqual(summary["falhas"], {"http_429": 1})
        self.assertNotIn("privado-", json.dumps(summary))

    def test_missing_manifest_emits_only_fixed_message(self):
        result = subprocess.run([sys.executable, "-m", "render_poc.probe"],
                                env={**os.environ, "RADAR_POC_CASES": "{privado"},
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout), {"erro": "amostra_invalida"})
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
