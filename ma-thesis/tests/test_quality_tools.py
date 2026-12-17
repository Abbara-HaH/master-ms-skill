import datetime
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import audit_numbers
import chain_check
import format_check
import instrument_check
import page_map
import passport
import style_lint
import user_edits_diff
import validate_agents
import workflow_router


class QualityToolsTests(unittest.TestCase):
    def run_passport(self, directory, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "passport.py"), "--dir", str(directory), *args],
            cwd=cwd, capture_output=True, text=True, check=False,
        )

    def run_review(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "review_run.py"), *args],
            capture_output=True, text=True, check=False,
        )

    def init_passport(self, directory):
        result = self.run_passport(directory, "init", "--title", "اختبار", "--type", "quantitative")
        self.assertEqual(result.returncode, 0, result.stderr)

    def complete_review_gate(self, passport_dir, directory, gate):
        root = pathlib.Path(directory)
        document = root / f"{gate}.md"
        citations = root / f"{gate}-citations.json"
        draft_name = f"review-{gate.lower().replace('-', '')}"
        document.write_text(f"# {gate}\nنسخة كاملة للفحص.", encoding="utf-8")
        citations.write_text('{"citations":[]}', encoding="utf-8")
        saved = self.run_passport(passport_dir, "draft", "save", draft_name, "--file", str(document))
        self.assertEqual(saved.returncode, 0, saved.stderr)
        started = self.run_review(
            "start", "--passport", str(passport_dir), "--document", str(document),
            "--citation-inventory", str(citations), "--draft-name", draft_name, "--gate", gate,
        )
        self.assertEqual(started.returncode, 0, started.stderr)
        run_id = json.loads(started.stdout)["run_id"]
        reports = {
            "critic": {
                "coverage": [
                    {"criterion": criterion, "status": "checked", "evidence": "فُحص"}
                    for criterion in range(1, 12)
                ],
                "objections": [], "reply_assessments": [], "chain_gaps": [], "could_not_assess": [],
            },
            "integrity": {
                "verdict": "CLEAR", "findings": [], "chain": [],
                "counts": {"citations_checked": 0, "numbers_checked": 0, "claims_checked": 0},
                "could_not_check": [],
            },
            "verifier": {"sources": [], "could_not_verify": []},
        }
        for agent, report in reports.items():
            path = root / f"{gate}-{agent}.json"
            path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            recorded = self.run_review(
                "record", "--passport", str(passport_dir), "--document", str(document),
                "--citation-inventory", str(citations),
                "--run-id", run_id, "--agent", agent, "--report", str(path),
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
        finished = self.run_review(
            "finish", "--passport", str(passport_dir), "--document", str(document),
            "--citation-inventory", str(citations), "--run-id", run_id,
        )
        self.assertEqual(finished.returncode, 0, finished.stderr)

    def test_h21_checks_only_the_questions_section(self):
        text = (
            "# أسئلة البحث\nما أثر التعليم في الاتجاهات؟\n\n"
            "# مراجعة الفرضيات\nلا توجد أسئلة فرعية في هذا البحث.\n"
        )
        report = format_check.Rep()
        format_check.check_project_writing_rules(text, "thesis", report)
        h21 = next(item for item in report.items if item["check"] == "السؤال الرئيس وحده (H21)")
        self.assertEqual(h21["level"], "OK")

    def test_draft_save_without_file_has_cli_error_not_traceback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            result = self.run_passport(root, "draft", "save", "chapter")
            self.assertEqual(result.returncode, 2)
            self.assertIn("--file", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_passport_pack_creates_nested_output_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            output = pathlib.Path(temp) / "new" / "nested" / "passport.zip"
            packed = self.run_passport(root, "pack", str(output))
            self.assertEqual(packed.returncode, 0, packed.stderr)
            self.assertTrue(output.is_file())

    def test_concurrent_init_never_overwrites_a_passport(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            command = [
                sys.executable, str(SCRIPTS / "passport.py"), "--dir", str(root),
                "init", "--title", "اختبار", "--type", "quantitative",
            ]
            processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                         for _ in range(2)]
            results = [process.communicate(timeout=10) + (process.returncode,) for process in processes]
            self.assertEqual(sorted(result[2] for result in results), [0, 2])
            self.assertEqual(json.loads((root / "index.json").read_text(encoding="utf-8"))["title"], "اختبار")
            self.assertEqual(self.run_passport(root, "validate").returncode, 0)

    def test_request_log_and_session_guard_preserve_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            saved = self.run_passport(
                root, "request", "add",
                "--title", "تدقيق الفصل الرابع",
                "--details", "إعادة فحص الأرقام والمنهج وربط الاستنتاجات بالفرضيات.",
                "--status", "open",
            )
            self.assertEqual(saved.returncode, 0, saved.stderr)
            log = json.loads((root / "request_log.json").read_text(encoding="utf-8"))
            self.assertEqual(log[0]["title"], "تدقيق الفصل الرابع")
            self.assertIn("الفرضيات", log[0]["details"])
            guard = subprocess.run(
                [sys.executable, str(SCRIPTS / "session_guard.py"), "--dir", str(root),
                 "start", "--plugin-root", str(ROOT)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(guard.returncode, 0, guard.stderr)
            self.assertIn('"freshness": "fresh"', guard.stdout)
            status = subprocess.run(
                [sys.executable, str(SCRIPTS / "session_guard.py"), "--dir", str(root),
                 "status", "--plugin-root", str(ROOT)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertIn('"freshness": "fresh"', status.stdout)

    def test_session_guard_stops_when_plugin_version_or_policy_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            start = subprocess.run(
                [sys.executable, str(SCRIPTS / "session_guard.py"), "--dir", str(root),
                 "start", "--plugin-root", str(ROOT)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(start.returncode, 0, start.stderr)
            state_path = root / "session_state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["plugin_version"] = "0.0.1"
            state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            stale = subprocess.run(
                [sys.executable, str(SCRIPTS / "session_guard.py"), "--dir", str(root),
                 "status", "--plugin-root", str(ROOT)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(stale.returncode, 3)
            self.assertIn('"freshness": "stale"', stale.stdout)

    def test_session_guard_requires_ack_for_legacy_passport_with_work(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            draft = root / "draft.md"
            draft.write_text("# عنوان\nمسودة قديمة.", encoding="utf-8")
            saved = self.run_passport(passport_dir, "draft", "save", "old-draft", "--file", str(draft))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            (passport_dir / "session_state.json").unlink()
            command = [
                sys.executable, str(SCRIPTS / "session_guard.py"), "--dir", str(passport_dir),
                "start", "--plugin-root", str(ROOT),
            ]
            blocked = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 3)
            self.assertIn("session_state_missing", blocked.stdout)
            acknowledged = subprocess.run(command + ["--acknowledge-stale"], capture_output=True, text=True)
            self.assertEqual(acknowledged.returncode, 0, acknowledged.stderr)

    def test_workflow_router_selects_stage_and_valid_cli_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            command = [
                sys.executable, str(SCRIPTS / "workflow_router.py"),
                "--passport", str(passport_dir), "--plugin-root", str(ROOT), "--json",
            ]
            no_passport = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(no_passport.returncode, 0, no_passport.stderr)
            self.assertEqual(json.loads(no_passport.stdout)["mode"], "setup")
            self.init_passport(passport_dir)
            initial = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(initial.returncode, 0, initial.stderr)
            self.assertEqual(json.loads(initial.stdout)["mode"], "setup")
            stage_set = self.run_passport(passport_dir, "meta", "--set", "stage=S2")
            self.assertEqual(stage_set.returncode, 0, stage_set.stderr)
            planned = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(planned.returncode, 0, planned.stderr)
            result = json.loads(planned.stdout)
            self.assertEqual(result["mode"], "plan")
            self.assertTrue(all((ROOT / path).is_file() for path in result["read_first"]))
            for check in result["checks"]:
                argv = shlex.split(check)
                script = pathlib.Path(argv[1])
                self.assertTrue(script.is_file(), check)
                help_result = subprocess.run([sys.executable, str(script), "--help"],
                                             cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(help_result.returncode, 0, help_result.stderr)
            explicit = subprocess.run(command[:-1] + ["--intent", "instrument", "--json"],
                                      capture_output=True, text=True)
            self.assertEqual(explicit.returncode, 0, explicit.stderr)
            self.assertEqual(json.loads(explicit.stdout)["mode"], "instrument")
            continued = subprocess.run(command[:-1] + ["--intent", "continue", "--json"],
                                        capture_output=True, text=True)
            self.assertEqual(continued.returncode, 0, continued.stderr)
            self.assertEqual(json.loads(continued.stdout)["mode"], "plan")

    def test_workflow_router_references_exist_for_every_stage(self):
        self.assertEqual(set(workflow_router.GUIDE_BY_STAGE), set(workflow_router.STAGE_MODES))
        missing = [
            f"{stage}: {relative}"
            for stage, paths in workflow_router.GUIDE_BY_STAGE.items()
            for relative in paths
            if not (ROOT / relative).is_file()
        ]
        self.assertEqual(missing, [])

    def test_workflow_router_commands_have_valid_cli_syntax_for_every_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            passport_dir = pathlib.Path(temp) / "passport"
            self.init_passport(passport_dir)
            for mode in workflow_router.MODES:
                checks = workflow_router.checks_for(mode, ROOT)
                for check in checks:
                    argv = shlex.split(check)
                    script = pathlib.Path(argv[1])
                    self.assertTrue(script.is_file(), f"{mode}: {check}")
                    help_result = subprocess.run(
                        [sys.executable, str(script), "--help"],
                        cwd=ROOT, capture_output=True, text=True,
                    )
                    self.assertEqual(help_result.returncode, 0, f"{mode}: {help_result.stderr}")

    def test_legacy_passport_without_proposed_rules_still_validates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["fragments"].pop("proposed_rules")
            index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            (root / "proposed_rules.json").unlink()
            result = self.run_passport(root, "validate")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gate_pass_creates_recoverable_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            archive_dir = pathlib.Path(temp) / "outputs"
            self.init_passport(root)
            self.assertEqual(self.run_passport(root, "meta", "--set", "stage=G-A").returncode, 0)
            decision = {
                "t": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "stage": "G-A", "decision": "gate:G-A:passed", "by": "user",
            }
            self.assertEqual(self.run_passport(root, "append", "decisions", "--value",
                                               json.dumps(decision, ensure_ascii=False)).returncode, 0)
            premature = self.run_passport(root, "meta", "--set", "gate.G-A=passed")
            self.assertNotEqual(premature.returncode, 0)
            self.complete_review_gate(root, temp, "G-A")
            passed = self.run_passport(root, "meta", "--archive-dir", str(archive_dir),
                                       "--set", "gate.G-A=passed")
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertEqual(self.run_passport(root, "meta", "--set", "stage=G-B").returncode, 0)
            decision = {
                "t": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "stage": "G-B", "decision": "gate:G-B:passed", "by": "user",
            }
            self.assertEqual(self.run_passport(root, "append", "decisions", "--value",
                                               json.dumps(decision, ensure_ascii=False)).returncode, 0)
            premature = self.run_passport(root, "meta", "--set", "gate.G-B=passed")
            self.assertNotEqual(premature.returncode, 0)
            self.complete_review_gate(root, temp, "G-B")
            passed = self.run_passport(root, "meta", "--archive-dir", str(archive_dir),
                                       "--set", "gate.G-B=passed")
            self.assertEqual(passed.returncode, 0, passed.stderr)
            archives = sorted(archive_dir.glob("passport_*.zip"))
            self.assertEqual(len(archives), 2)
            restored = pathlib.Path(temp) / "restored-passport"
            result = self.run_passport(pathlib.Path(temp) / "unused", "restore", str(archives[-1]),
                                       "--dir", str(restored))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.run_passport(restored, "validate").returncode, 0)

    def test_restore_rejects_zip_slip_without_writing_outside_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            archive = root / "malicious.zip"
            outside = root / "outside.txt"
            import zipfile
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("../outside.txt", "unexpected")
            target = root / "restored"
            result = self.run_passport(root / "unused", "restore", str(archive), "--dir", str(target))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(outside.exists())
            self.assertFalse(target.exists())

    def test_user_edits_cli_requires_explicit_base_when_candidates_tie(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            first = root / "first.md"
            second = root / "second.md"
            edited = root / "edited.md"
            first.write_text("# عنوان\nالنص العربي الأصلي.", encoding="utf-8")
            second.write_text("# عنوان\nالنص العربي الأصلي.", encoding="utf-8")
            edited.write_text("# عنوان\nالنص العربي بعد التعديل.", encoding="utf-8")
            for name, file in (("ch1", first), ("ch1", second)):
                saved = self.run_passport(passport_dir, "draft", "save", name, "--file", str(file))
                self.assertEqual(saved.returncode, 0, saved.stderr)
            command = [sys.executable, str(SCRIPTS / "user_edits_diff.py"), str(edited),
                       "--passport", str(passport_dir), "--name", "ch1"]
            ambiguous = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(ambiguous.returncode, 1)
            chosen = subprocess.run(command + ["--base-version", "1"], capture_output=True, text=True)
            self.assertEqual(chosen.returncode, 0, chosen.stderr)
            self.assertIn('"status": "matched"', chosen.stdout)

    def test_user_edits_cli_saves_unapproved_corrections_draft(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            base, edited = root / "base.md", root / "edited.md"
            base.write_text("# عنوان\nالنص الأصلي في المسودة.", encoding="utf-8")
            edited.write_text("# عنوان\nالنص المعدل في المسودة.", encoding="utf-8")
            saved = self.run_passport(passport_dir, "draft", "save", "chapter", "--file", str(base))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            command = [
                sys.executable, str(SCRIPTS / "user_edits_diff.py"), str(edited),
                "--passport", str(passport_dir), "--name", "chapter", "--base-version", "1", "--save-draft",
            ]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            index = json.loads((passport_dir / "index.json").read_text(encoding="utf-8"))
            report_draft = next(draft for draft in index["drafts"] if draft["name"] == "corrections-log")
            report = json.loads((passport_dir / report_draft["file"]).read_text(encoding="utf-8"))
            self.assertTrue(report["corrections"])
            self.assertTrue(all(entry["accepted"] is None for entry in report["corrections"]))

    def test_learn_ignores_rejected_and_superseded_corrections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            for entry in (
                {"kind": "language", "before": "old", "after": "new", "accepted": True},
                {"kind": "language", "before": "x", "after": "y", "accepted": False},
            ):
                self.assertEqual(self.run_passport(root, "append", "corrections_log", "--value",
                                                   json.dumps(entry)).returncode, 0)
            proposal = self.run_passport(
                root, "learn", "--propose", "R03", "--rule", "قاعدة", "--scope", "كل الأقسام",
                "--evidence", "1",
            )
            self.assertEqual(proposal.returncode, 0, proposal.stderr)
            rejected = self.run_passport(
                root, "learn", "--propose", "R02", "--rule", "قاعدة مرفوضة", "--scope", "كل الأقسام",
                "--evidence", "2",
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertEqual(self.run_passport(root, "learn", "--approve", "R03").returncode, 0)
            self.assertEqual(self.run_passport(root, "learn", "--supersede", "1", "--reason", "رفض الباحث").returncode, 0)
            stale = self.run_passport(
                root, "learn", "--propose", "R04", "--rule", "قاعدة أخرى", "--scope", "كل الأقسام",
                "--evidence", "1",
            )
            self.assertNotEqual(stale.returncode, 0)
            self.assertEqual(self.run_passport(root, "validate").returncode, 0)

    def test_review_fallback_is_recorded_as_non_isolated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "passport"
            self.init_passport(root)
            result = self.run_passport(root, "review-log", "--isolated", "false")
            self.assertEqual(result.returncode, 0, result.stderr)
            audit = json.loads((root / "audit_log.json").read_text(encoding="utf-8"))
            self.assertFalse(audit[-1]["detail"]["isolated"])
            self.assertIn("ليست مراجعة معزولة", audit[-1]["detail"]["disclaimer"])

    def test_review_gate_requires_all_agents_and_invalidates_changed_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            document = root / "thesis.md"
            citations = root / "citations.json"
            draft_name = "thesis-review"
            document.write_text("# النسخة الكاملة\nنص للمراجعة. ادعاء موثق", encoding="utf-8")
            saved = self.run_passport(passport_dir, "draft", "save", draft_name, "--file", str(document))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            citations.write_text(
                json.dumps({"citations": [
                    {"citation_id": "C01", "source_id": "S01", "where": "الفصل الأول",
                     "citation_text": "ادعاء موثق", "claim": "ادعاء موثق", "page": "4"},
                ]}, ensure_ascii=False),
                encoding="utf-8",
            )
            started = self.run_review("start", "--passport", str(passport_dir),
                                      "--document", str(document), "--citation-inventory", str(citations),
                                      "--draft-name", draft_name,
                                      "--model-label", "test-model")
            self.assertEqual(started.returncode, 0, started.stderr)
            run_id = json.loads(started.stdout)["run_id"]

            reports = {
                "critic": {
                    "coverage": [
                        {"criterion": criterion, "status": "checked", "evidence": "فُحص"}
                        for criterion in range(1, 12)
                    ],
                    "objections": [], "reply_assessments": [], "chain_gaps": [], "could_not_assess": [],
                },
                "integrity": {
                    "verdict": "CLEAR", "findings": [], "chain": [],
                    "counts": {"citations_checked": 0, "numbers_checked": 0, "claims_checked": 0},
                    "could_not_check": [],
                },
                "verifier": {"sources": [], "could_not_verify": []},
            }
            paths = {}
            for agent, report in reports.items():
                paths[agent] = root / f"{agent}.json"
                paths[agent].write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

            critic = self.run_review("record", "--passport", str(passport_dir), "--document", str(document),
                                     "--citation-inventory", str(citations),
                                     "--run-id", run_id, "--agent", "critic", "--report", str(paths["critic"]))
            self.assertEqual(critic.returncode, 0, critic.stderr)
            incomplete = self.run_review("finish", "--passport", str(passport_dir), "--document", str(document),
                                         "--citation-inventory", str(citations),
                                         "--run-id", run_id)
            self.assertNotEqual(incomplete.returncode, 0)
            for agent in ("integrity", "verifier"):
                if agent == "verifier":
                    rejected = self.run_review(
                        "record", "--passport", str(passport_dir), "--document", str(document),
                        "--citation-inventory", str(citations), "--run-id", run_id,
                        "--agent", agent, "--report", str(paths[agent]),
                    )
                    self.assertNotEqual(rejected.returncode, 0)
                    source_result = {
                        "status": "partial",
                        "checks": {key: {"ok": False, "note": "غير مكتمل"}
                                   for key in ("V1", "V2", "V3", "V4", "V5", "V6")},
                        "record": {"title": "", "authors": [], "year": 0, "venue": "", "doi": "",
                                   "pdf_url": "", "access": "restricted", "type": "journal"},
                        "fields": {key: {"text": "", "page": ""} for key in
                                   ("goal", "method", "sample", "instrument", "results", "conclusion")},
                        "reason": "يلزم النص الكامل", "alternatives": [], "could_not_verify": ["النص الكامل"],
                    }
                    reports[agent] = {
                        "sources": [{"citation_id": "C01", "source_id": "S01", "result": source_result}],
                        "could_not_verify": [],
                    }
                    paths[agent].write_text(json.dumps(reports[agent], ensure_ascii=False), encoding="utf-8")
                result = self.run_review("record", "--passport", str(passport_dir), "--document", str(document),
                                         "--citation-inventory", str(citations),
                                         "--run-id", run_id, "--agent", agent, "--report", str(paths[agent]))
                self.assertEqual(result.returncode, 0, result.stderr)
            completed = self.run_review("finish", "--passport", str(passport_dir), "--document", str(document),
                                        "--citation-inventory", str(citations),
                                        "--run-id", run_id)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            archive = root / "passport.zip"
            packed = self.run_passport(passport_dir, "pack", str(archive))
            self.assertEqual(packed.returncode, 0, packed.stderr)
            restored = root / "restored-passport"
            restored_result = self.run_passport(root / "unused", "restore", str(archive), "--dir", str(restored))
            self.assertEqual(restored_result.returncode, 0, restored_result.stderr)
            for agent in ("critic", "integrity", "verifier"):
                self.assertTrue((restored / "reviews" / run_id / f"{agent}.json").is_file())
            document.write_text("# نسخة معدلة\nنص مختلف.", encoding="utf-8")
            status = self.run_review("status", "--passport", str(passport_dir), "--document", str(document),
                                     "--citation-inventory", str(citations),
                                     "--run-id", run_id)
            self.assertNotEqual(status.returncode, 0)
            self.assertEqual(json.loads(status.stdout)["freshness"], "stale")

    def test_gate_review_rejects_blocked_integrity_and_critical_objections(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            document = root / "thesis.md"
            citations = root / "citations.json"
            document.write_text("# النسخة\nنص.", encoding="utf-8")
            self.assertEqual(self.run_passport(passport_dir, "draft", "save", "gate-review",
                                               "--file", str(document)).returncode, 0)
            citations.write_text('{"citations":[]}', encoding="utf-8")
            started = self.run_review(
                "start", "--passport", str(passport_dir), "--document", str(document),
                "--citation-inventory", str(citations), "--draft-name", "gate-review", "--gate", "G-A",
            )
            self.assertEqual(started.returncode, 0, started.stderr)
            run_id = json.loads(started.stdout)["run_id"]
            reports = {
                "critic": {
                    "coverage": [{"criterion": i, "status": "checked", "evidence": "فحص"}
                                 for i in range(1, 12)],
                    "objections": [{"id": "O1", "severity": "critical", "criterion": 6,
                                    "failure_mode": "M4", "where": "الفصل الرابع",
                                    "evidence": "إجراء غير موثق", "problem": "اختلاق منهجي",
                                    "what_would_resolve": "إقرار الباحث"}],
                    "reply_assessments": [], "chain_gaps": [], "could_not_assess": [],
                },
                "integrity": {
                    "verdict": "BLOCKED",
                    "findings": [{"mode": "M4", "severity": "blocking", "where": "الفصل الرابع",
                                  "evidence": "إجراء غير موثق", "reason": "لا إقرار",
                                  "needs": "قرار الباحث"}],
                    "chain": [], "counts": {"citations_checked": 0, "numbers_checked": 0, "claims_checked": 0},
                    "could_not_check": [],
                },
                "verifier": {"sources": [], "could_not_verify": []},
            }
            for agent, report in reports.items():
                path = root / f"{agent}.json"
                path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
                result = self.run_review(
                    "record", "--passport", str(passport_dir), "--document", str(document),
                    "--citation-inventory", str(citations), "--run-id", run_id,
                    "--agent", agent, "--report", str(path),
                )
                self.assertEqual(result.returncode, 0, result.stderr)
            finished = self.run_review(
                "finish", "--passport", str(passport_dir), "--document", str(document),
                "--citation-inventory", str(citations), "--run-id", run_id,
            )
            self.assertNotEqual(finished.returncode, 0)
            self.assertIn("اعتراضات الناقد", finished.stderr)

    def test_reviewer_report_must_cover_all_eleven_criteria(self):
        incomplete = {
            "coverage": [{"criterion": 1, "status": "checked", "evidence": "فُحص"}],
            "objections": [], "reply_assessments": [], "chain_gaps": [], "could_not_assess": [],
        }
        with self.assertRaises(ValueError):
            validate_agents.validate_critic(incomplete)

    def test_verifier_batch_accepts_multiple_claims_for_one_source(self):
        source_result = {
            "status": "partial",
            "checks": {key: {"ok": False, "note": "غير مكتمل"} for key in ("V1", "V2", "V3", "V4", "V5", "V6")},
            "record": {"title": "", "authors": [], "year": 0, "venue": "", "doi": "", "pdf_url": "",
                       "access": "restricted", "type": "journal"},
            "fields": {key: {"text": "", "page": ""} for key in
                       ("goal", "method", "sample", "instrument", "results", "conclusion")},
            "reason": "يلزم النص الكامل", "alternatives": [], "could_not_verify": ["النص الكامل"],
        }
        batch = {
            "sources": [
                {"citation_id": "C01", "source_id": "S01", "result": source_result},
                {"citation_id": "C02", "source_id": "S01", "result": source_result},
            ],
            "could_not_verify": [],
        }
        validate_agents.validate_verifier(batch)
        batch["sources"][1]["citation_id"] = "C01"
        with self.assertRaises(ValueError):
            validate_agents.validate_verifier(batch)

    def test_agent_console_embeds_prompt_without_claude_frontmatter(self):
        with tempfile.TemporaryDirectory() as temp:
            output = pathlib.Path(temp) / "agents.html"
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "build_console.py"), str(output)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            html = output.read_text(encoding="utf-8")
            start = html.index("const AG=") + len("const AG=")
            end = html.index(";\nconst CRIT", start)
            prompts = json.loads(html[start:end])
            self.assertTrue(all(prompt.startswith("# الوكيل:") for prompt in prompts.values()))

    def test_review_run_invalidates_when_runtime_settings_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            passport_dir = root / "passport"
            self.init_passport(passport_dir)
            document = root / "thesis.md"
            settings = root / "settings.json"
            citations = root / "citations.json"
            document.write_text("# النسخة\nنص.", encoding="utf-8")
            saved = self.run_passport(passport_dir, "draft", "save", "settings-review", "--file", str(document))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            citations.write_text('{"citations":[]}', encoding="utf-8")
            settings.write_text('{"permissions":{"allow":["Agent"]}}', encoding="utf-8")
            started = self.run_review("start", "--passport", str(passport_dir),
                                      "--document", str(document), "--citation-inventory", str(citations),
                                      "--draft-name", "settings-review",
                                      "--runtime-config", str(settings))
            self.assertEqual(started.returncode, 0, started.stderr)
            run_id = json.loads(started.stdout)["run_id"]
            settings.write_text('{"permissions":{"deny":["Agent"]}}', encoding="utf-8")
            status = self.run_review("status", "--passport", str(passport_dir), "--document", str(document),
                                     "--citation-inventory", str(citations), "--run-id", run_id,
                                     "--runtime-config", str(settings))
            self.assertNotEqual(status.returncode, 0)
            self.assertEqual(json.loads(status.stdout)["freshness"], "stale")

    def test_page_map_handles_markers_and_rejects_non_citation_page_note(self):
        text = "Page 1 of 2\nabstract\n<!-- Page 2 -->\n(page number not for citation purposes)\nbody"
        anchors = page_map.build_page_map(text)
        self.assertEqual([anchor.page for anchor in anchors], ["1", "2"])
        self.assertEqual(page_map.map_position(anchors, text.index("body")).page, "2")
        self.assertEqual(page_map.map_position([], 20).confidence, "none")

    def test_page_map_labels_standalone_footer_mapping_low_confidence(self):
        text = "Article text\n\n17\n\nNext page text"
        anchors = page_map.build_page_map(text)
        mapping = page_map.map_position(anchors, text.index("Article"))
        self.assertEqual(mapping.page, "17")
        self.assertEqual(mapping.confidence, "low")

    def test_page_map_refuses_conflicting_header_and_footer(self):
        text = "Page 1 of 2\nArticle text\n\n2\nMore article text"
        anchors = page_map.build_page_map(text)
        mapping = page_map.map_position(anchors, text.index("Article"))
        self.assertIsNone(mapping.page)
        self.assertEqual(mapping.confidence, "conflict")

    def test_number_audit_requires_contextual_confirmation(self):
        source = (
            "Respondents endorsed the policy at 42% within classrooms. "
            "Patients received treatment at 42% under clinic protocols."
        )
        contexts = audit_numbers.contexts_for(source, "42%", 25)
        self.assertEqual(len(contexts), 2)
        self.assertTrue(audit_numbers.unrelated_contexts(contexts))
        self.assertEqual(audit_numbers.normalize_number("٤٢٫٠٪"), "42.0%")
        self.assertEqual(audit_numbers.contexts_for("نسبة 42 من العينة", "42%", 10), [])
        self.assertEqual(audit_numbers.normalize_number("−٤٢٫٠٪"), "-42.0%")

    def test_arabic_diff_survives_ligature_and_word_order_damage(self):
        self.assertGreater(
            user_edits_diff.containment("الأول في الرسالة العربية", "الرسالة العربية اﻷول في"),
            0.75,
        )
        changes = user_edits_diff.align_sentences(
            "الجملة الأصلية هنا. تفصيل إجرائي قديم.",
            "هنا الأصلية الجملة. بيانات عينة جديدة.",
        )
        self.assertIn("deleted", {item["operation"] for item in changes})
        self.assertIn("added", {item["operation"] for item in changes})

    def test_chain_check_flags_removed_question_reference(self):
        thesis = (
            "## أسئلة البحث\n1. ما أثر الخصوصية؟\n\n"
            "## الأهداف\n1. قياس أثر الخصوصية.\n\n"
            "## الفرضيات\n1. ترتبط الخصوصية بنتائج الدراسة، كما ورد في السؤال 2.\n"
        )
        report = chain_check.check(thesis)
        self.assertTrue(any(item["kind"] == "stale_question_reference" for item in report["findings"]))

    def test_chain_check_does_not_infer_missing_question_ids_from_prose(self):
        thesis = (
            "## أسئلة البحث\nما أثر الخصوصية في المشاركة؟\n\n"
            "## الأهداف\nقياس أثر الخصوصية.\n\n"
            "## الفرضيات\n1. ترتبط الخصوصية بنتائج الدراسة، كما ورد في السؤال 1.\n"
        )
        report = chain_check.check(thesis)
        self.assertFalse(any(item["kind"] == "stale_question_reference" for item in report["findings"]))
        self.assertTrue(any(item["kind"] == "question_hypothesis_alignment" for item in report["findings"]))

    def test_chain_check_flags_stale_intro_chapter_reference(self):
        thesis = (
            "## فهرس المحتويات\nالفصل 1\n\n"
            "## مقدمة\nتتضمن الرسالة الفصل 4 عن النتائج.\n\n"
            "# الفصل 1: المنهج\nنص.\n"
        )
        report = chain_check.check(thesis)
        self.assertTrue(any(item["kind"] == "stale_intro_chapter_reference" for item in report["findings"]))

    def test_instrument_check_requires_traceable_constructs_and_scoring(self):
        instrument = {
            "title": "أداة الدراسة",
            "instructions": "اختر الإجابة التي تمثلك.",
            "constructs": [{"name": "الخصوصية", "definition": "تعريف إجرائي"}],
            "axes": [{"name": "محور الخصوصية", "construct": "الخصوصية", "indicators": ["وضوح السياسة"],
                      "source_ids": ["S01"]}],
            "items": [
                {"id": "I1", "axis": "محور الخصوصية", "measure": "وضوح السياسة",
                 "text": "أفهم سياسة الخصوصية؟", "source_ids": ["S01"], "polarity": "positive"},
                {"id": "I2", "axis": "محور الخصوصية", "measure": "وضوح السياسة",
                 "text": "تهمل سياسة الخصوصية حقوق المستخدم؟", "source_ids": ["S01"],
                 "polarity": "negative", "reverse_scored": True},
            ],
            "response_scale": ["لا أوافق", "أوافق"],
            "scoring_key": {"لا أوافق": 1, "أوافق": 2},
            "reverse_scoring_key": {"لا أوافق": 2, "أوافق": 1},
            "class_intervals": [{"label": "منخفض", "min": 1, "max": 1.5},
                                {"label": "مرتفع", "min": 1.51, "max": 2}],
        }
        self.assertEqual(instrument_check.check(instrument, "الخصوصية")["status"], "STRUCTURE_OK")
        instrument["items"][0]["text"] = "لا أوافق فقط إذا كان أكثر وضوحاً"
        report = instrument_check.check(instrument)
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertTrue(any(item["check"] == "wording" for item in report["warnings"]))
        self.assertEqual(instrument_check.check([])["status"], "FAIL")
        instrument["response_scale"] = "غير صالحة"
        self.assertEqual(instrument_check.check(instrument)["status"], "FAIL")

    def test_instrument_rejects_unverified_sources_and_bad_reverse_mapping(self):
        instrument = {
            "title": "أداة الدراسة",
            "instructions": "اختر الإجابة التي تمثلك.",
            "constructs": [{"name": "الخصوصية", "definition": "تعريف إجرائي"}],
            "axes": [{"name": "محور الخصوصية", "construct": "الخصوصية", "indicators": ["وضوح السياسة"],
                      "source_ids": ["S01"]}],
            "items": [{"id": "I1", "axis": "محور الخصوصية", "measure": "وضوح السياسة",
                       "text": "أفهم سياسة الخصوصية؟", "source_ids": ["S01"], "reverse_scored": True}],
            "response_scale": ["لا أوافق", "أوافق"],
            "scoring_key": {"لا أوافق": 1, "أوافق": 2},
            "reverse_scoring_key": {"لا أوافق": 1, "أوافق": 2},
            "class_intervals": [{"label": "منخفض", "min": 1, "max": 1.5},
                                {"label": "مرتفع", "min": 1.51, "max": 2}],
        }
        report = instrument_check.check(instrument, verified_sources={"S01": {"status": "unverified"}})
        error_codes = {item["check"] for item in report["errors"]}
        self.assertIn("unverified_source", error_codes)
        self.assertIn("reverse_scoring_values", error_codes)

    def test_style_lint_instrument_mode_exempts_questionnaire_pronouns(self):
        rules = json.loads((SCRIPTS / "style_rules.json").read_text(encoding="utf-8"))
        text = "# تعليمات\nأنا أجيب عن الأسئلة بصدق.\n"
        thesis = style_lint.lint(text, rules)
        instrument = style_lint.lint(text, rules, kind="instrument")
        self.assertTrue(any(item["rule"].startswith("ضمير متكلم") for item in thesis["flags"]))
        self.assertFalse(any(item["rule"].startswith("ضمير متكلم") for item in instrument["flags"]))

    def test_style_lint_flags_vague_association_but_not_specific_statistics(self):
        rules = json.loads((SCRIPTS / "style_rules.json").read_text(encoding="utf-8"))
        vague = style_lint.lint(
            "# فقرة\nتوجد علاقة وثيقة بين المتغيرين.\n", rules
        )
        specific = style_lint.lint(
            "# فقرة\nظهر ارتباط طردي دال إحصائياً بين المتغيرين في العينة.\n", rules
        )
        self.assertTrue(any(item["pattern"] == 14 for item in vague["flags"]))
        self.assertFalse(any(item["pattern"] == 14 for item in specific["flags"]))

    def test_style_lint_preserves_specific_source_limitations(self):
        rules = json.loads((SCRIPTS / "style_rules.json").read_text(encoding="utf-8"))
        source_limit = style_lint.lint(
            "# حدود المصدر\nلم يذكر التقرير المنشور حجم العينة.\n"
            "ولا تتوفر معلومات كافية في النص لتحديد الإجراء.\n"
            "قد يرتبط المتغيران في هذا المجتمع.\n"
            "وبناءً على المعلومات المتاحة في السجل، لا يمكن تقدير النسبة.\n",
            rules,
        )
        ai_meta = style_lint.lint(
            "# فقرة\nفي حدود معرفتي، بدأت الظاهرة في هذا العقد.\n", rules
        )
        self.assertFalse(any(item["pattern"] == 23 for item in source_limit["flags"]))
        self.assertTrue(any(item["pattern"] == 23 and item["level"] == "red"
                            for item in ai_meta["flags"]))


if __name__ == "__main__":
    unittest.main()
