"""Exercise updates against a local Git remote without internet access."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import app_update
from app_update import UpdateError, check_for_update, install_update


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.remote = root / "remote.git"
        self.publisher = root / "publisher"
        self.installed = root / "installed"
        self.git(root, "init", "--bare", str(self.remote))
        self.git(root, "clone", str(self.remote), str(self.publisher))
        self.git(self.publisher, "checkout", "-b", "main")
        (self.publisher / ".gitignore").write_text(
            "logs/\nrecording_settings.json\ngain_settings.json\n", encoding="utf-8"
        )
        (self.publisher / "main.py").write_text("print('old')\n", encoding="utf-8")
        (self.publisher / "requirements.txt").write_text("\n", encoding="utf-8")
        (self.publisher / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        self.commit("initial")
        self.git(self.publisher, "push", "-u", "origin", "main")
        self.git(root, "clone", "--branch", "main", str(self.remote), str(self.installed))

    def git(self, cwd, *args):
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message):
        self.git(self.publisher, "add", "--all")
        self.git(self.publisher, "-c", "user.name=Test", "-c", "user.email=test@example.com",
                 "commit", "-m", message)

    def test_one_click_update_keeps_local_data_and_settings(self):
        (self.installed / "logs").mkdir()
        data = self.installed / "logs" / "measurement.csv"
        data.write_text("time,voltage\n1,2\n", encoding="utf-8")
        settings = self.installed / "recording_settings.json"
        custom_folder = self.installed.parent / "External measurements"
        custom_folder.mkdir()
        custom_data = custom_folder / "measurement.csv"
        custom_data.write_bytes(b"time,voltage\n3,4\n")
        settings.write_text(f'{{"directory": "{custom_folder}", "max_data_lines": 25}}\n',
                            encoding="utf-8")
        gain = self.installed / "gain_settings.json"
        gain.write_bytes(b'{"auto": false, "gain": 32}\n')
        saved = {path: path.read_bytes() for path in (data, custom_data, settings, gain)}
        (self.publisher / "main.py").write_text("print('new')\n", encoding="utf-8")
        (self.publisher / "VERSION").write_text("0.2.0\n", encoding="utf-8")
        self.commit("new version")
        self.git(self.publisher, "push")

        info = check_for_update(self.installed)
        self.assertTrue(info.needs_update)
        self.assertFalse(info.requirements_changed)
        self.assertEqual((info.current_version, info.available_version), ("0.1.0", "0.2.0"))
        install_update(self.installed, info)
        self.assertEqual((self.installed / "main.py").read_text(encoding="utf-8"),
                         "print('new')\n")
        for path, contents in saved.items():
            self.assertEqual(path.read_bytes(), contents)
        self.assertFalse(check_for_update(self.installed).needs_update)

    def test_both_updaters_protect_ignored_files_and_empty_folders(self):
        launcher = self.installed / "UPDATE_VOLTMETER.sh"
        shutil.copy2(Path(app_update.__file__).with_name(launcher.name), launcher)
        logs = self.installed / "logs"
        logs.mkdir()
        (self.publisher / "logs").write_text("replacement", encoding="utf-8")
        self.commit("replace local folder with a file")
        self.git(self.publisher, "push")

        info = check_for_update(self.installed)
        with self.assertRaisesRegex(UpdateError, "would replace a local folder"):
            install_update(self.installed, info)
        result = subprocess.run(["bash", str(launcher)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(logs.is_dir())
        self.assertEqual(self.git(self.installed, "rev-parse", "HEAD"), info.current)

        (self.publisher / "logs").unlink()
        gain = self.installed / "gain_settings.json"
        gain.write_bytes(b'{"auto": false, "gain": 32}\n')
        (self.publisher / gain.name).write_bytes(b'{"auto": true, "gain": 1}\n')
        self.git(self.publisher, "add", "-f", gain.name)
        self.commit("publish default settings at the local path")
        self.git(self.publisher, "push")

        info = check_for_update(self.installed)
        with self.assertRaisesRegex(UpdateError, "would be overwritten"):
            install_update(self.installed, info)
        result = subprocess.run(["bash", str(launcher)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(gain.read_bytes(), b'{"auto": false, "gain": 32}\n')
        self.assertEqual(self.git(self.installed, "rev-parse", "HEAD"), info.current)

    def test_local_code_change_blocks_update_without_overwriting(self):
        path = self.installed / "main.py"
        path.write_text("site edit\n", encoding="utf-8")
        with self.assertRaisesRegex(UpdateError, "Local code changes"):
            check_for_update(self.installed)
        self.assertEqual(path.read_text(encoding="utf-8"), "site edit\n")

    def run_launcher(self):
        source = Path(app_update.__file__).parent
        launcher = self.installed / "RUN_VOLTMETER.sh"
        shutil.copy2(source / launcher.name, launcher)
        shutil.copy2(source / "app_update.py", self.installed)
        venv_bin = self.installed / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (venv_bin / "python").symlink_to(sys.executable)
        (self.installed / "main.py").write_text(
            "import os\nprint('App opened', os.getenv('VOLTMETER_STARTUP_UPDATE', ''))\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.pop("VOLTMETER_STARTUP_UPDATE", None)
        result = subprocess.run(["bash", str(launcher)], cwd=self.installed.parent,
                                env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return (self.installed / "launcher.log").read_text(encoding="utf-8")

    def test_launcher_checks_for_new_commit_with_same_version_and_keeps_edits(self):
        current = self.git(self.installed, "rev-parse", "HEAD")
        (self.publisher / "main.py").write_text("print('new')\n", encoding="utf-8")
        self.commit("new commit, same version")
        self.git(self.publisher, "push")
        available = self.git(self.publisher, "rev-parse", "HEAD")

        log = self.run_launcher()

        self.assertIn(f"App opened มีอัปเดตโปรแกรม ({current[:8]} → {available[:8]})", log)
        self.assertEqual(self.git(self.installed, "rev-parse", "HEAD"), current)
        self.assertIn("App opened", (self.installed / "main.py").read_text(encoding="utf-8"))

    def test_launcher_opens_app_when_remote_is_unavailable(self):
        self.git(self.installed, "remote", "set-url", "origin", str(self.remote.parent / "missing.git"))

        log = self.run_launcher()

        self.assertIn("Startup update check failed", log)
        self.assertIn("App opened", log)

    def test_deploying_only_the_updater_adds_the_rest_of_the_release(self):
        source = Path(app_update.__file__).with_name("UPDATE_VOLTMETER.sh")
        supplied = self.installed / source.name
        shutil.copy2(source, supplied)
        shipped = self.publisher / source.name
        shutil.copy2(source, shipped)
        shipped.write_text(shipped.read_text(encoding="utf-8") + "\n# Published copy\n",
                           encoding="utf-8")
        (self.publisher / "main.py").write_text("print('new')\n", encoding="utf-8")
        (self.publisher / "release-file.txt").write_text("published contents", encoding="utf-8")
        self.commit("publish updater and application")
        self.git(self.publisher, "push")

        collision = self.installed / "release-file.txt"
        collision.write_text("local contents", encoding="utf-8")
        result = subprocess.run([str(supplied)], cwd=self.installed.parent,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(supplied.read_bytes(), source.read_bytes())
        self.assertEqual(collision.read_text(encoding="utf-8"), "local contents")
        collision.unlink()

        result = subprocess.run([str(supplied)], cwd=self.installed.parent,
                                capture_output=True, text=True, timeout=15)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.git(self.installed, "rev-parse", "HEAD"),
                         self.git(self.publisher, "rev-parse", "HEAD"))
        self.assertEqual(supplied.read_bytes(), shipped.read_bytes())
        backup, = (self.installed / ".git").glob(f"voltmeter-launcher-backup.*/{source.name}")
        self.assertEqual(backup.read_bytes(), source.read_bytes())
        self.assertEqual((self.installed / "main.py").read_text(encoding="utf-8"), "print('new')\n")

    def test_dependency_failure_leaves_old_code_in_place(self):
        (self.publisher / "requirements.txt").write_text("new-package==1\n", encoding="utf-8")
        (self.publisher / "main.py").write_text("print('new')\n", encoding="utf-8")
        self.commit("new dependency")
        self.git(self.publisher, "push")
        info = check_for_update(self.installed)
        self.assertTrue(info.requirements_changed)
        actual_run = app_update._run

        def fail_pip(*args, repo, timeout=120):
            if args[:3] == (sys.executable, "-m", "pip"):
                raise UpdateError("package installation failed")
            return actual_run(*args, repo=repo, timeout=timeout)

        with patch("app_update._run", side_effect=fail_pip):
            with self.assertRaisesRegex(UpdateError, "package installation failed"):
                install_update(self.installed, info)
        self.assertEqual(self.git(self.installed, "rev-parse", "HEAD"), info.current)
        self.assertEqual((self.installed / "main.py").read_text(encoding="utf-8"),
                         "print('old')\n")


if __name__ == "__main__":
    unittest.main()
