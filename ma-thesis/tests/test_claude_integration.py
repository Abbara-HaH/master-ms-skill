import json
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKILL = ROOT / "ma-thesis"
INSTALLER = SKILL / "claude-code" / "install.sh"


class ClaudeToolSmokeTests(unittest.TestCase):
    def run_passport(self, *args, cwd):
        return subprocess.run(
            ["python3", str(SKILL / "scripts" / "passport.py"), *map(str, args)],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_all_python_tool_help_commands_exit_successfully(self):
        commands = [
            [SKILL / "scripts" / "passport.py", "--help"],
            [SKILL / "scripts" / "format_check.py", "--help"],
            [SKILL / "scripts" / "style_lint.py", "--help"],
            [SKILL / "scripts" / "guide_verify.py", "--help"],
            [SKILL / "scripts" / "validate_agents.py", "--help"],
            [SKILL / "tools" / "build_console.py", "--help"],
        ]
        for command in commands:
            with self.subTest(command=command[0].name):
                result = subprocess.run(
                    ["python3", *(str(part) for part in command)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_skill_declares_all_control_modes(self):
        skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        documented_modes = [
            "plan", "write", "lit", "continue", "fix", "adapt", "review",
            "verify", "humanize", "calibrate", "format", "status", "save", "load",
        ]
        for mode in documented_modes:
            with self.subTest(mode=mode):
                self.assertIn("`%s" % mode, skill_text)

    def test_agent_console_builder_writes_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = pathlib.Path(temp_dir) / "agents.html"
            result = subprocess.run(
                ["python3", str(SKILL / "tools" / "build_console.py"), str(output)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 1000)

    def test_format_and_style_command_modes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = pathlib.Path(temp_dir)
            draft = temp / "draft.md"
            draft.write_text("# عنوان تجريبي\n\nنص موجز.\n", encoding="utf-8")
            format_script = SKILL / "scripts" / "format_check.py"
            style_script = SKILL / "scripts" / "style_lint.py"
            cases = [
                ([str(format_script), str(draft)], 0),
                ([str(format_script), str(draft), "--kind", "abstract"], 0),
                ([str(format_script), str(draft), "--kind", "plan"], 1),
                ([str(format_script), str(draft), "--final", "--passport", temp / "missing"], 2),
            ]
            for args, expected in cases:
                with self.subTest(command=" ".join(map(str, args))):
                    result = subprocess.run(
                        ["python3", *map(str, args)],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

            profile = temp / "profile.json"
            calibration = subprocess.run(
                ["python3", str(style_script), "--calibrate", str(SKILL / "SKILL.md"), "--out", str(profile)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(calibration.returncode, 0, calibration.stderr)
            self.assertTrue(profile.is_file())
            comparison = subprocess.run(
                ["python3", str(style_script), "--compare", str(draft), str(draft)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(comparison.returncode, 0, comparison.stdout + comparison.stderr)
            self.assertIn("PASS", comparison.stdout)

    def test_installer_help_is_side_effect_free(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            claude_home = pathlib.Path(temp_dir) / ".claude"
            env = dict(os.environ, CLAUDE_HOME=str(claude_home))
            result = subprocess.run(
                ["bash", str(INSTALLER), "--help"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--project", result.stdout)
            self.assertFalse(claude_home.exists())

    def test_install_update_and_uninstall_preserve_backups(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            claude_home = pathlib.Path(temp_dir) / ".claude"
            env = dict(os.environ, CLAUDE_HOME=str(claude_home))
            install = subprocess.run(
                ["bash", str(INSTALLER), "--home", str(claude_home)],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
            skill_dir = claude_home / "skills" / "ma-thesis"
            agents_dir = claude_home / "agents"
            self.assertTrue((skill_dir / "SKILL.md").is_file())
            self.assertTrue((skill_dir / "scripts" / "passport.py").is_file())
            for name in ("verifier", "critic", "integrity"):
                agent = agents_dir / ("ma-thesis-" + name + ".md")
                self.assertTrue(agent.is_file())
                self.assertIn("name: ma-thesis-" + name, agent.read_text(encoding="utf-8"))

            update = subprocess.run(
                ["bash", str(INSTALLER), "--home", str(claude_home)],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(update.returncode, 0, update.stdout + update.stderr)
            self.assertTrue(list((claude_home / "skills").glob("ma-thesis.backup.*")))
            self.assertTrue(list(agents_dir.glob("ma-thesis-*.md.backup.*")))

            uninstall = subprocess.run(
                ["bash", str(INSTALLER), "--home", str(claude_home), "--uninstall"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(uninstall.returncode, 0, uninstall.stdout + uninstall.stderr)
            self.assertFalse(skill_dir.exists())
            for name in ("verifier", "critic", "integrity"):
                self.assertFalse((agents_dir / ("ma-thesis-" + name + ".md")).exists())
            self.assertTrue(list((claude_home / "skills").glob("ma-thesis.backup.*")))

    def test_project_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = pathlib.Path(temp_dir)
            for args in (["--project"], ["--project", "--uninstall"]):
                result = subprocess.run(
                    ["bash", str(INSTALLER), *args],
                    cwd=project,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                skill_dir = project / ".claude" / "skills" / "ma-thesis"
                if "--uninstall" in args:
                    self.assertFalse(skill_dir.exists())
                else:
                    self.assertTrue((skill_dir / "SKILL.md").is_file())

    def test_passport_command_lifecycle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cwd = pathlib.Path(temp_dir)
            passport_dir = cwd / "passport"
            commands = [
                (["--dir", passport_dir, "init", "--title", "اختبار", "--type", "quantitative"], 0),
                (["--dir", passport_dir, "show"], 0),
                (["--dir", passport_dir, "meta", "--set", "stage=S1"], 0),
                (["--dir", passport_dir, "write", "sources", "--key", "S01",
                  "--value", '{"status":"candidate","title":"مصدر تجريبي"}'], 0),
                (["--dir", passport_dir, "read", "sources", "--key", "S01"], 0),
                (["--dir", passport_dir, "append", "decisions", "--value", '{"decision":"قرار"}'], 0),
                (["--dir", passport_dir, "draft", "save", "plan", "--file", SKILL / "SKILL.md"], 0),
                (["--dir", passport_dir, "draft", "list"], 0),
                (["--dir", passport_dir, "draft", "get", "plan", "--version", "1"], 0),
                (["--dir", passport_dir, "validate"], 0),
                (["--dir", passport_dir, "pack", cwd / "passport.zip"], 0),
                (["unpack", cwd / "passport.zip", "--dir", cwd / "restored"], 0),
                (["--dir", passport_dir, "del", "sources", "--key", "S01"], 0),
                (["--dir", passport_dir, "rehash", "--confirm"], 0),
            ]
            for args, expected in commands:
                with self.subTest(command=" ".join(map(str, args))):
                    result = self.run_passport(*args, cwd=cwd)
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_plugin_manifest_is_valid_json(self):
        manifest = json.loads((SKILL / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "ma-thesis")
        self.assertIn("version", manifest)


if __name__ == "__main__":
    unittest.main()
