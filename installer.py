"""Shared user-level install and removal logic. Uninstall needs only Python."""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from gom import paths

SOURCE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
PREFIX = Path(os.environ.get("PREFIX") or DATA / "go-meter")
COMMAND = Path(os.environ.get("BIN_DIR") or Path.home() / ".local/bin") / "go-meter"
DESKTOP = DATA / "applications/go-meter.desktop"
ICON = DATA / "icons/hicolor/scalable/apps/go-meter.svg"
MARKER = PREFIX / ".go-meter-install"
LAUNCHERS = {"@command": COMMAND, "@desktop": DESKTOP, "@icon": ICON}
FILES = (
    "meter.py", "settings.ini", "conky.conf.in", "README.md", "LICENSE",
    "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md", "assets/go-meter.svg",
    "assets/widget-preview.svg", "assets/dashboard-preview.svg",
    *(str(p.relative_to(SOURCE)) for p in (SOURCE / "gom").glob("*.py")),
)


def check_paths():
    for path in (PREFIX, COMMAND, DESKTOP, ICON, paths.CONFIG, paths.STATE, paths.AUTOSTART):
        if not path.is_absolute() or any(c in str(path) for c in "\r\n"):
            raise ValueError(f"Expected an absolute, single-line path: {path!s}")
    if PREFIX.resolve() in (Path("/"), Path.home().resolve(), SOURCE):
        raise ValueError(f"Choose a dedicated installation directory: {PREFIX}")
    for directory in (PREFIX, PREFIX / "gom", PREFIX / "assets"):
        if directory.is_symlink():
            raise ValueError(f"Refusing a symbolic link: {directory}")
    if not PREFIX.exists() or not any(PREFIX.iterdir()):
        return {}
    if MARKER.is_symlink() or not MARKER.is_file():
        raise ValueError(f"Not a Go Meter installation. Choose an empty PREFIX: {PREFIX}")
    manifest = json.loads(MARKER.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("application") != "Go Meter"
            or not isinstance(manifest.get("files"), dict)):
        raise ValueError(f"Invalid installation manifest: {MARKER}")
    # Only resolve relative files below known directories. Never trust an
    # absolute path in a manifest, even when removing an older release.
    for name in manifest["files"]:
        if name in LAUNCHERS:
            continue
        path = Path(name)
        if (path.parent not in (Path("."), Path("gom"), Path("assets"))
                or path.name in ("", "..") or path.is_absolute()):
            raise ValueError(f"Invalid installation path: {name}")
    return manifest["files"]


def installed_path(name):
    return LAUNCHERS.get(name, PREFIX / name)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def remove_matching(files):
    for name, checksum in files.items():
        path = installed_path(name)
        if not path.is_symlink() and path.is_file() and digest(path.read_bytes()) == checksum:
            path.unlink()


def contents():
    command = "#!/bin/sh\nexec " + shlex.join([sys.executable, "-B", str(PREFIX / "meter.py")]) + ' "$@"\n'
    template = (SOURCE / "go-meter.desktop").read_text(encoding="utf-8")
    desktop = template.replace("Exec=go-meter", "Exec=" + paths.desktop_exec_arg(COMMAND))
    return {
        "@command": (command.encode(), 0o755),
        "@desktop": (desktop.encode(), 0o644),
        "@icon": ((SOURCE / "assets/go-meter.svg").read_bytes(), 0o644),
        **{name: ((SOURCE / name).read_bytes(), 0o644) for name in FILES},
    }


def install(previous):
    try:
        from PyQt5 import QtGui, QtWidgets  # noqa: F401
    except ImportError:
        sys.exit("PyQt5 is required. On Debian/Ubuntu, run sudo apt install python3-pyqt5")
    files = contents()
    checksums = {name: digest(content) for name, (content, _) in files.items()}
    for name in files:
        path = installed_path(name)
        if path.is_symlink() or (path.exists() and (not path.is_file() or
                digest(path.read_bytes()) not in (previous.get(name), checksums[name]))):
            raise ValueError(f"Refusing to overwrite an unrelated or modified file: {path}")
    remove_matching({name: previous[name] for name in previous.keys() - files.keys()})
    manifest = {"application": "Go Meter", "files": checksums}
    paths.atomic_write(MARKER, json.dumps(manifest, sort_keys=True))
    for name, (content, mode) in files.items():
        paths.atomic_write(installed_path(name), content, mode=mode)
    print(f"Installed Go Meter in {PREFIX}")
    print("Start with", shlex.quote(str(COMMAND)), "or choose Go Meter in the application menu.")
    if str(COMMAND.parent) not in os.get_exec_path():
        print(f"Add {COMMAND.parent} to PATH to use the go-meter command.")


def uninstall(previous, purge):
    if MARKER.is_file():
        remove_matching(previous)
        MARKER.unlink()
        for directory in (PREFIX / "assets", PREFIX / "gom", PREFIX):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
    if paths.AUTOSTART.is_file() and not paths.AUTOSTART.is_symlink():
        entry = paths.AUTOSTART.read_text(encoding="utf-8", errors="replace")
        if "Name=Go Meter" in entry.splitlines() and "--autostart" in entry:
            paths.AUTOSTART.unlink()
    if purge:
        for directory in (paths.CONFIG, paths.STATE):
            if directory.is_symlink():
                directory.unlink()
            elif directory.is_dir():
                shutil.rmtree(directory)
        print("Removed Go Meter, settings and saved keys.")
    else:
        print(f"Removed Go Meter. Settings and saved keys kept in {paths.CONFIG}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    commands.add_parser("uninstall", allow_abbrev=False).add_argument("--purge", action="store_true")
    args = parser.parse_args()
    previous = check_paths()
    if args.action == "install":
        install(previous)
    else:
        uninstall(previous, args.purge)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Go Meter: {error}")
