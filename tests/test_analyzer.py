import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from analyzer.__main__ import main
from analyzer.youtube import canonical_url, subtitle_tracks
from analyzer.transcript import parse_vtt


VIDEO_ID = "AbCdEfGhI_1"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"
VTT = """WEBVTT

NOTE informação ignorada
00:00:00.000 --> 00:00:00.500
Ignorar

cue-1
00:00:01.250 --> 00:00:03.000 align:start
<c>Texto &amp; exemplo</c>

00:00:03.000 --> 00:00:05.000
Texto &amp; exemplo
<00:00:03.250><c>Segunda linha.</c>

00:00:10.000 --> 00:00:11.000
Segunda linha.
"""


class AnalyzerTests(unittest.TestCase):
    def test_normalizes_supported_urls(self):
        for url in (
            URL + "&list=playlist",
            f"https://youtu.be/{VIDEO_ID}?t=12",
            f"https://m.youtube.com/shorts/{VIDEO_ID}",
            f"https://youtube.com/live/{VIDEO_ID}",
            f"https://youtube.com/embed/{VIDEO_ID}",
        ):
            with self.subTest(url=url):
                self.assertEqual(canonical_url(url), URL)

    def test_rejects_invalid_urls(self):
        for url in (
            f"https://www.youtube.com.example/watch?v={VIDEO_ID}",
            f"https://user@youtube.com/watch?v={VIDEO_ID}",
            f"https://youtube.com:444/watch?v={VIDEO_ID}",
            f"{URL}&v={VIDEO_ID}",
            "https://youtube.com/playlist?list=PL123",
            "https://youtu.be/not-an-id",
            "ftp://youtube.com/watch?v=AbCdEfGhI_1",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                canonical_url(url)

    def test_prioritizes_portuguese_and_manual_tracks_within_language_group(self):
        vtt = [{"ext": "vtt"}]
        info = {
            "subtitles": {"en": vtt, "pt-BR": vtt, "live_chat": vtt},
            "automatic_captions": {"pt-orig": vtt, "pt": vtt, "es": vtt},
        }
        self.assertEqual(
            subtitle_tracks(info),
            [("pt-BR", "manual"), ("pt-orig", "automatica"), ("pt", "automatica"),
             ("en", "manual"), ("es", "automatica")],
        )

    def test_cleans_rolling_captions_preserving_cue_timestamps(self):
        result = parse_vtt(VTT, rolling=True)
        self.assertEqual(result, [
            {"inicio_ms": 1250, "fim_ms": 3000, "texto": "Texto & exemplo"},
            {"inicio_ms": 3000, "fim_ms": 5000, "texto": "Segunda linha."},
            {"inicio_ms": 10000, "fim_ms": 11000, "texto": "Segunda linha."},
        ])
        self.assertIn("Texto & exemplo", parse_vtt(VTT)[1]["texto"])


class CliTests(unittest.TestCase):
    def run_cli(self, info, caption=None, error=None, metadata_error=None, options=(),
                manual=False):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "saida"

            def fake_yt_dlp(argv, **kwargs):
                self.assertEqual(argv[0], "yt-dlp")
                self.assertIn("--ignore-config", argv)
                self.assertIn("--skip-download", argv)
                self.assertEqual(argv[-1], URL)
                if "--dump-single-json" in argv:
                    if metadata_error:
                        return subprocess.CompletedProcess(argv, 1, "", metadata_error)
                    return subprocess.CompletedProcess(argv, 0, json.dumps(info), "")
                self.assertIn("--write-subs" if manual else "--write-auto-subs", argv)
                self.assertEqual(argv[argv.index("--sub-langs") + 1], "pt-BR")
                if error:
                    return subprocess.CompletedProcess(argv, 1, "", error)
                if caption is not None:
                    template = Path(argv[argv.index("--output") + 1])
                    template.with_name("legenda.pt-BR.vtt").write_text(caption, encoding="utf-8")
                return subprocess.CompletedProcess(argv, 0, "", "")

            stdout, stderr = StringIO(), StringIO()
            with patch("analyzer.youtube.subprocess.run", side_effect=fake_yt_dlp) as run:
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    status = main([URL, "--saida", str(output), *options])
            return status, stdout.getvalue(), stderr.getvalue(), run.call_count, {
                path.suffix: path.read_text(encoding="utf-8")
                for path in output.glob("*/*")
            }

    def test_exports_metadata_transcript_and_all_prompt_sections(self):
        status, _, stderr, calls, files = self.run_cli({
            "id": VIDEO_ID, "title": "Exemplo", "channel": "Canal",
            "duration": 11, "upload_date": "20260205",
            "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
        }, caption=VTT)
        self.assertEqual((status, stderr, calls), (0, "", 2))
        data = json.loads(files[".json"])
        self.assertEqual(data["video"]["data"], "2026-02-05")
        self.assertEqual(data["video"]["duracao_segundos"], 11)
        self.assertEqual(data["video"]["canal"], "Canal")
        self.assertEqual(data["video"]["titulo"], "Exemplo")
        self.assertEqual(data["transcricao"]["idioma"], "pt-BR")
        self.assertEqual(data["transcricao"]["segmentos"][0]["inicio_ms"], 1250)
        for section in ("Resumo executivo", "Tese central", "Argumentos principais",
                        "Conceitos teóricos", "Referências mencionadas", "Avaliação editorial",
                        "Mensagem para WhatsApp"):
            self.assertIn(section, data["prompt_chatgpt"])
            self.assertIn(section, files[".md"])
        self.assertIn("00:00:01.250", data["prompt_chatgpt"])
        self.assertNotIn(".txt", files)

    def test_manual_caption_is_exported_as_original(self):
        status, _, stderr, calls, files = self.run_cli({
            "id": VIDEO_ID,
            "subtitles": {"pt-BR": [{"ext": "vtt", "url": "https://example.org/vtt"}]},
        }, caption=VTT, manual=True)
        self.assertEqual((status, stderr, calls), (0, "", 2))
        transcript = json.loads(files[".json"])["transcricao"]
        self.assertEqual((transcript["tipo"], transcript["origem"]), ("original", "manual"))
        self.assertEqual(transcript["segmentos"], parse_vtt(VTT))

    def test_exports_explicit_absence_without_prompt(self):
        status, stdout, _, calls, files = self.run_cli({"id": VIDEO_ID}, options=("--texto-limpo",))
        self.assertEqual((status, calls), (0, 1))
        self.assertIn("Transcrição indisponível", stdout)
        data = json.loads(files[".json"])
        self.assertEqual(data["transcricao"]["status"], "indisponivel")
        self.assertIsNone(data["prompt_chatgpt"])
        self.assertIn("Transcrição indisponível", files[".md"])
        self.assertNotIn(".txt", files)

    def test_upcoming_premiere_diagnostic_from_stderr(self):
        status, _, stderr, calls, files = self.run_cli(
            {}, metadata_error="ERROR: [youtube] video: Premieres in 19 days",
        )
        self.assertEqual((status, calls, files), (1, 1, {}))
        self.assertIn("Estreia futura", stderr)

    def test_unavailable_live_diagnostics(self):
        for info, error, expected in (
            ({"id": VIDEO_ID, "live_status": "is_upcoming"}, None, "ainda não começou"),
            ({"id": VIDEO_ID, "live_status": "post_live"}, None, "replay"),
            ({"id": VIDEO_ID, "live_status": "is_live"}, None, "em andamento"),
            ({}, "ERROR: [youtube] video: This live event will begin in 2 hours", "ainda não começou"),
            ({}, "ERROR: [youtube] video: This live stream recording is not available.", "replay"),
        ):
            with self.subTest(info=info, error=error):
                status, _, stderr, calls, files = self.run_cli(info, metadata_error=error)
                self.assertEqual((status, calls, files), (1, 1, {}))
                self.assertIn(expected, stderr)

    def test_ignores_translated_portuguese_and_retains_original_track(self):
        original = {"ext": "vtt", "url": "https://www.youtube.com/api/timedtext?lang=en"}
        translated = {"ext": "vtt", "url": "https://www.youtube.com/api/timedtext?lang=en&tlang=pt"}
        tracks = {"automatic_captions": {"pt": [translated], "en-orig": [original],
                                         "pt-BR": [original, translated]}}
        self.assertEqual(subtitle_tracks(tracks), [("en-orig", "automatica")])
        status, _, _, calls, files = self.run_cli({
            "id": VIDEO_ID, "automatic_captions": {"pt": [translated]},
        })
        self.assertEqual((status, calls), (0, 1))
        transcript = json.loads(files[".json"])["transcricao"]
        self.assertEqual(transcript["traducoes_ignoradas"], 1)
        self.assertIn("traduções automáticas", transcript["motivo"])

    def test_grouped_prompt_keeps_original_segments_and_optional_plain_text(self):
        status, _, stderr, _, files = self.run_cli({
            "id": VIDEO_ID, "duration": 8,
            "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
        }, caption=VTT, options=("--texto-limpo",))
        self.assertEqual(status, 0)
        data = json.loads(files[".json"])
        self.assertEqual(data["transcricao"]["segmentos"], parse_vtt(VTT, rolling=True))
        self.assertEqual(data["transcricao"]["tipo"], "original")
        self.assertIn("[00:00:01.250 → 00:00:05.000] Texto & exemplo Segunda linha.", data["prompt_chatgpt"])
        self.assertIn("Texto & exemplo Segunda linha.\n\nSegunda linha.", files[".txt"])
        self.assertNotIn("00:00", files[".txt"])
        self.assertIn("ultrapassa", stderr)
        self.assertIn("ultrapassa", files[".md"])
        self.assertEqual(data["avisos"][0]["diferenca_ms"], 3000)

    def test_flags_early_caption_end_and_ignores_small_rounding(self):
        for duration, expected in ((40, -29000), (10.5, None), (13, None)):
            with self.subTest(duration=duration):
                status, _, _, _, files = self.run_cli({
                    "id": VIDEO_ID, "duration": duration,
                    "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
                }, caption=VTT)
                self.assertEqual(status, 0)
                notices = json.loads(files[".json"])["avisos"]
                self.assertEqual([n["diferenca_ms"] for n in notices],
                                 [] if expected is None else [expected])

    def test_empty_track_reports_absence(self):
        status, stdout, _, calls, files = self.run_cli({
            "id": VIDEO_ID, "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
        }, caption="WEBVTT\n\n")
        self.assertEqual((status, calls), (0, 2))
        self.assertIn("Transcrição indisponível", stdout)
        self.assertEqual(json.loads(files[".json"])["transcricao"]["segmentos"], [])

    def test_restricted_video_stops_before_fetching_captions(self):
        status, _, stderr, calls, files = self.run_cli({
            "id": VIDEO_ID, "availability": "needs_auth",
            "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
        })
        self.assertEqual((status, calls, files), (1, 1, {}))
        self.assertIn("acesso restrito", stderr)

    def test_download_failure_is_not_reported_as_absence(self):
        status, stdout, stderr, calls, files = self.run_cli({
            "id": VIDEO_ID, "automatic_captions": {"pt-BR": [{"ext": "vtt"}]},
        }, error="HTTP Error 429")
        self.assertEqual((status, calls, files), (1, 2, {}))
        self.assertIn("429", stderr)
        self.assertNotIn("indisponível", stdout)


if __name__ == "__main__":
    unittest.main()
