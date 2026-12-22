"""Exercise the actual shell entry points inside an isolated XDG home."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name) / "home with $spaces 10%"
        home.mkdir()
        self.home = home
        self.data = home / "my data"
        self.prefix = self.data / "go-meter"
        self.command = home / ".local/bin/go-meter"
        self.launcher = self.data / "applications/go-meter.desktop"
        self.settings = home / "prefs/go-meter/settings.ini"
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(home), "PYTHON": sys.executable,
            "XDG_DATA_HOME": str(self.data), "XDG_CONFIG_HOME": str(home / "prefs"),
            "XDG_STATE_HOME": str(home / "state"), "QT_QPA_PLATFORM": "offscreen",
        }

    def invoke(self, script, *args, success=True):
        result = subprocess.run([REPO / script, *args], env=self.env, cwd=self.home, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout

    def test_round_trip_launcher_and_purge(self):
        self.invoke("install.sh")
        self.invoke("install.sh")
        self.assertEqual(self.invoke(self.command, "--version").strip(), "Go Meter 2.2.0")
        self.assertIn("Exec=\"", self.launcher.read_text(encoding="utf-8"))
        self.assertIn("%%", self.launcher.read_text(encoding="utf-8"))
        readme = (self.prefix / "README.md").read_text(encoding="utf-8")
        for target in re.findall(r'\]\(([^)]+)\)|src="([^"]+)"', readme):
            path = (target[0] or target[1]).split("#", 1)[0]
            if path and "://" not in path:
                self.assertTrue((self.prefix / path).is_file(), path)
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", self.launcher], env=self.env, check=True)
        self.assertFalse((self.prefix / "gom/__pycache__").exists())
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text("custom", encoding="utf-8")
        self.invoke("uninstall.sh", "--purgee", success=False)
        self.invoke("uninstall.sh", "--p", success=False)
        self.assertTrue(self.command.exists())
        self.invoke("uninstall.sh")
        for path in (self.prefix, self.launcher, self.command, self.data / "icons/hicolor/scalable/apps/go-meter.svg"):
            self.assertFalse(path.exists(), path)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "custom")
        self.invoke("uninstall.sh", "--purge")
        self.assertFalse(self.settings.parent.exists())

    def test_unrelated_prefix_or_symlink_is_never_deleted(self):
        self.env["PREFIX"] = str(self.home)
        survivor = self.home / "important"
        survivor.write_text("preserve", encoding="utf-8")
        self.invoke("uninstall.sh", success=False)
        self.assertTrue(survivor.is_file())
        other = self.home / "unrelated"
        other.mkdir()
        (other / "meter.py").write_text("preserve", encoding="utf-8")
        self.env["PREFIX"] = str(other)
        self.invoke("install.sh", success=False)
        self.invoke("uninstall.sh", success=False)
        link = self.home / "go-meter"
        link.symlink_to(other, target_is_directory=True)
        self.env["PREFIX"] = str(link)
        self.invoke("uninstall.sh", success=False)
        self.assertEqual((other / "meter.py").read_text(encoding="utf-8"), "preserve")

    def test_uninstall_preserves_other_files_in_managed_prefix(self):
        self.invoke("install.sh")
        other = self.prefix / "personal.txt"
        other.write_text("keep", encoding="utf-8")
        self.invoke("uninstall.sh")
        self.assertEqual(other.read_text(encoding="utf-8"), "keep")
        self.assertFalse((self.prefix / "meter.py").exists())

    def test_install_will_not_overwrite_existing_command(self):
        self.command.parent.mkdir(parents=True)
        self.command.write_text("my program", encoding="utf-8")
        self.invoke("install.sh", success=False)
        self.assertEqual(self.command.read_text(encoding="utf-8"), "my program")

    def test_update_removes_only_unmodified_obsolete_files(self):
        self.invoke("install.sh")
        marker = self.prefix / ".go-meter-install"
        manifest = json.loads(marker.read_text())
        old = "assets/previous-preview.svg"
        (self.prefix / old).write_bytes(b"old")
        manifest["files"][old] = hashlib.sha256(b"old").hexdigest()
        marker.write_text(json.dumps(manifest))
        self.invoke("install.sh")
        self.assertFalse((self.prefix / old).exists())
        self.command.write_text("customized", encoding="utf-8")
        self.invoke("install.sh", success=False)
        self.invoke("uninstall.sh")
        self.assertEqual(self.command.read_text(), "customized")
        self.assertFalse(self.prefix.exists())

    def test_manifest_cannot_select_an_external_file(self):
        self.invoke("install.sh")
        marker = self.prefix / ".go-meter-install"
        target = self.data / "unrelated"
        target.write_bytes(b"keep")
        manifest = json.loads(marker.read_text())
        manifest["files"]["../unrelated"] = hashlib.sha256(b"keep").hexdigest()
        marker.write_text(json.dumps(manifest))
        self.invoke("uninstall.sh", success=False)
        self.assertEqual(target.read_bytes(), b"keep")
        self.assertTrue(self.command.exists())
