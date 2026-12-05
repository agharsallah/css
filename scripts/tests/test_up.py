"""Offline tests of `make up` / `make down` / `make open` (scripts/up.py) and the log files of the runner.

    python3 -m unittest discover -s scripts/tests
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import dev  # noqa: E402
import doctor  # noqa: E402
import up  # noqa: E402

PROCS = dev.parse_procfile((ROOT / "Procfile").read_text(encoding="utf-8"))

EXPECTED_PAGES = [
    ("orchestrator API docs", "http://127.0.0.1:8060/docs"),
    ("voicebot app", "http://localhost:5180/"),
    ("trace / audit view", "http://localhost:5180/trace.html"),
    ("devdash", "http://localhost:5190/"),
    ("guardrails-eval dashboard", "http://127.0.0.1:8765/dashboard/"),
    ("sign-language app", "http://localhost:5173/"),
    ("corpus scraping dashboard", "https://corpus.ionloft.com/"),
    ("qdrant dashboard (key filled)", "http://127.0.0.1:8095/dashboard"),
    ("visual playground (charts and slides)", "http://localhost:5185/"),
]


class Quiet(dev.Log):
    def __init__(self) -> None:
        super().__init__(12, color=False)
        self.lines: list[tuple[str, str]] = []
        self.blocks: list[str] = []

    def line(self, proc, text: str) -> None:
        self.lines.append((proc.name if proc else "dev", text))

    def block(self, text: str) -> None:
        self.blocks.append(text)


def fresh_procs() -> list[dev.Proc]:
    return dev.parse_procfile((ROOT / "Procfile").read_text(encoding="utf-8"))


class ServiceListTest(unittest.TestCase):
    def test_devdash_its_frontend_the_sign_frontend_and_guardrails_eval_are_processes(self) -> None:
        by_name = {p.name: p for p in PROCS}
        self.assertEqual(by_name["devdash"].health, "http://127.0.0.1:8070/api/meta")
        self.assertIn("devdash serve", by_name["devdash"].command)
        self.assertEqual(by_name["devdash_web"].health, "http://localhost:5190/")
        self.assertIn("cd devdash/web", by_name["devdash_web"].command)
        self.assertIn("--port 5173 --strictPort", by_name["sign_web"].command)  # its Vite config is not strict
        self.assertIn("--no-browser", by_name["guard_eval"].command)  # up.py opens the browser, once

    def test_select_like_make_dev(self) -> None:
        self.assertEqual([p.name for p in dev.select(PROCS, ["web", "devdash"], [])], ["web", "devdash"])
        self.assertNotIn("speech_in", [p.name for p in dev.select(PROCS, [], ["speech_in"])])
        with self.assertRaises(ValueError):
            dev.select(PROCS, ["nope"], [])

    def test_parse_reads_open_lines_of_the_process_below(self) -> None:
        procs = dev.parse_procfile("#@ health http://x:1/h\n#@ open http://x:1/ the app\n#@ open http://x:1/t t\n"
                                   "a: run a\nb: run b\n")
        self.assertEqual(procs[0].opens, [("http://x:1/", "the app"), ("http://x:1/t", "t")])
        self.assertEqual(procs[1].opens, [])


class OpenTest(unittest.TestCase):
    def test_the_dashboards_in_procfile_order(self) -> None:
        self.assertEqual(up.dashboards(PROCS, only_up=False), EXPECTED_PAGES)

    def test_only_what_answers_is_opened(self) -> None:
        procs = fresh_procs()
        for p in procs:
            p.state = {"web": "ready", "devdash_web": "running", "sign_web": "skipped"}.get(p.name, "exited")
        self.assertEqual([label for label, _ in up.dashboards(procs)],
                         ["voicebot app", "trace / audit view", "devdash"])

    def test_one_open_call_on_macos_one_xdg_open_per_url_on_linux(self) -> None:
        calls: list[list[str]] = []
        urls = ["http://a/", "http://b/"]
        up.open_urls(urls, platform="darwin", run=lambda c, **_: calls.append(c))
        self.assertEqual(calls, [["open", "http://a/", "http://b/"]])
        calls.clear()
        up.open_urls(urls, platform="linux", run=lambda c, **_: calls.append(c))
        self.assertEqual(calls, [["xdg-open", "http://a/"], ["xdg-open", "http://b/"]])
        self.assertEqual(up.open_urls([], platform="darwin", run=lambda c, **_: calls.append(c)), [])

    def test_no_open_prints_the_dashboards_and_opens_nothing(self) -> None:
        procs = fresh_procs()
        for p in procs:
            p.state, p.note = ("ready", "3 s") if p.name in ("web", "orchestrator") else ("skipped", "no key")
        opened: list[list[str]] = []
        log = Quiet()
        pages = up.report(procs, log, log_dir=None, open_browser=False, opener=lambda urls: opened.append(list(urls)))
        self.assertEqual(opened, [])
        self.assertEqual(len(pages), 3)
        self.assertIn("not opened: --no-open", log.blocks[0])
        up.report(procs, log, log_dir=None, open_browser=True, opener=lambda urls: opened.append(list(urls)))
        self.assertEqual(opened, [[url for _, url in pages]])

    def test_the_table_says_why_one_is_skipped(self) -> None:
        procs = [dev.Proc("a", "x", "http://127.0.0.1:1/health", state="ready", note="2 s"),
                 dev.Proc("b", "x", "http://127.0.0.1:2/health", state="skipped", note="no ELEVENLABS_API_KEY"),
                 dev.Proc("c", "x", "http://127.0.0.1:3/health", state="running", note="HTTP 200")]
        table = up.render_table(procs)
        self.assertIn("http://127.0.0.1:1", table)
        self.assertIn("skipped: no ELEVENLABS_API_KEY", table)
        self.assertIn("running already, left alone", table)
        self.assertTrue(table.endswith("2/3 up"))


class DoctorSummaryTest(unittest.TestCase):
    def test_problems_only_and_only_missing_tools_stop(self) -> None:
        rows = [doctor.Row("key LLM_API_KEY", doctor.OK, "set"),
                doctor.Row("key ELEVENLABS_API_KEY", doctor.WARN, "missing", "fill it in"),
                doctor.Row("port 8060 (orchestrator)", doctor.FAIL, "taken", "stop it")]
        lines, fatal = up.doctor_summary(rows)
        self.assertEqual(len(lines), 2)
        self.assertIn("-> fill it in", lines[0])
        self.assertFalse(fatal)
        _, fatal = up.doctor_summary([*rows, doctor.Row("pnpm", doctor.FAIL, "not installed")])
        self.assertTrue(fatal)


def spawn() -> subprocess.Popen[bytes]:
    return subprocess.Popen(["sleep", "30"], start_new_session=True)


class DownTest(unittest.TestCase):
    def test_down_stops_only_the_processes_it_recorded_with_their_start_time(self) -> None:
        ours, other = spawn(), spawn()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                state = Path(tmp)
                wrong = "Thu Jan  1 00:00:00 1970"
                (state / "runner-1.json").write_text(json.dumps({
                    "runner": {"pid": other.pid, "start": wrong},  # a reused pid: never signalled
                    "procs": [
                        {"name": "ours", "pid": ours.pid, "start": dev.process_start(ours.pid)},
                        {"name": "other", "pid": other.pid, "start": wrong},
                        {"name": "gone", "pid": 4_000_000, "start": wrong},
                    ]}))
                said: list[str] = []
                up.down(state, grace_s=2, out=said.append)
                self.assertEqual(ours.wait(5), -15)  # SIGTERM
                self.assertIsNone(other.poll())  # not ours: untouched
                self.assertFalse(list(state.glob("runner-*.json")))
                self.assertIn("stopped ours; not running any more (left alone): other, gone", said[-1])
                self.assertEqual(up.down(state, out=said.append), 0)
                self.assertIn("nothing to stop", said[-1])
        finally:
            for p in (ours, other):
                if p.poll() is None:
                    p.kill()
                    p.wait()

    def test_the_runner_records_what_it_started_and_forgets_it_when_it_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            procs = [dev.Proc("stays", "exec sleep 30")]
            stopping = threading.Event()
            runner = threading.Thread(target=dev.run, args=(procs, Quiet(), stopping), kwargs={"state_dir": state_dir})
            runner.start()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not list(state_dir.glob("runner-*.json")):
                time.sleep(0.05)
            record = json.loads(next(state_dir.glob("runner-*.json")).read_text())
            self.assertEqual(record["runner"]["pid"], os.getpid())
            self.assertEqual([(p["name"], p["pid"]) for p in record["procs"]], [("stays", procs[0].popen.pid)])
            self.assertEqual(record["procs"][0]["start"], dev.process_start(procs[0].popen.pid))
            stopping.set()
            runner.join(15)
            self.assertIsNotNone(procs[0].popen.poll())
            self.assertFalse(list(state_dir.glob("runner-*.json")))


class LogFileTest(unittest.TestCase):
    def test_previous_run_moves_aside_and_a_full_file_rotates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "svc.log").write_text("last run\n")
            f = dev.LogFile(d, "svc", max_bytes=100)
            self.assertEqual((d / "svc.log.1").read_text(), "last run\n")
            self.assertEqual((d / "svc.log").read_text(), "")
            f.write("\x1b[32mINFO\x1b[0m:     ready")
            self.assertEqual((d / "svc.log").read_text(), "INFO:     ready\n")  # colour codes stripped
            for i in range(20):
                f.write(f"line {i:02d} " + "x" * 20)
            f.close()
            self.assertLessEqual((d / "svc.log").stat().st_size, 100)
            self.assertLessEqual((d / "svc.log.1").stat().st_size, 100)
            self.assertIn("line 19", (d / "svc.log").read_text())
            self.assertFalse((d / "svc.log.2").exists())

    def test_events_are_timestamped_lines_with_a_level(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            f = dev.LogFile(Path(tmp), "svc")
            f.event("exited with code 3", "ERROR")
            f.close()
            line = (Path(tmp) / "svc.log").read_text()
            self.assertRegex(line, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2} ERROR \[dev\] exited")

    def test_the_runner_writes_each_process_output_to_its_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp) / "logs"
            procs = [dev.Proc("talker", "echo hello; echo oops >&2; exit 3")]
            code = dev.run(procs, Quiet(), threading.Event(), log_dir=logs)
            self.assertEqual(code, 1)  # every process exited
            text = (logs / "talker.log").read_text()
            self.assertIn("hello\n", text)
            self.assertIn("oops\n", text)  # stderr too
            self.assertIn("INFO [dev] started", text)
            self.assertIn("ERROR [dev] exited with code 3", text)

    def test_a_process_left_alone_gets_no_log_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp)
            proc = dev.Proc("knowledge", "true", "http://127.0.0.1:9/health")
            with mock.patch.object(dev, "probe", return_value=200):
                self.assertFalse(dev.start(proc, Quiet(), logs))
            self.assertFalse((logs / "knowledge.log").exists())
            self.assertEqual(proc.state, "running")


class MainTest(unittest.TestCase):
    def run_main(self, *flags: str) -> tuple[int, list[list[str]], str, Path]:
        tmp = Path(tempfile.mkdtemp())
        procfile = tmp / "Procfile"
        procfile.write_text("#@ open http://127.0.0.1:9/page the page\nshort: exec sleep 1\n")
        opened: list[list[str]] = []
        out = io.StringIO()
        with mock.patch.object(dev, "STATE_DIR", tmp / ".run"), \
                mock.patch.object(dev, "stop_on_signals", return_value=threading.Event()), redirect_stdout(out):
            code = up.main(["--procfile", str(procfile), "--no-doctor", "--log-dir", str(tmp / "logs"), *flags],
                           opener=lambda urls: opened.append(list(urls)))
        return code, opened, out.getvalue(), tmp

    def test_up_prints_the_table_opens_the_pages_and_logs_to_files(self) -> None:
        code, opened, text, tmp = self.run_main()
        self.assertEqual(code, 1)  # its only process exited after 1 s
        self.assertEqual(opened, [["http://127.0.0.1:9/page"]])
        self.assertIn("short", text)
        self.assertIn("1/1 up", text)
        self.assertTrue((tmp / "logs" / "short.log").is_file())
        self.assertFalse(list((tmp / ".run").glob("*.json")))

    def test_no_open(self) -> None:
        code, opened, text, _ = self.run_main("--no-open")
        self.assertEqual(opened, [])
        self.assertIn("http://127.0.0.1:9/page", text)  # still listed


if __name__ == "__main__":
    unittest.main()
