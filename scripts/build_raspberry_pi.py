"""Create a Raspberry Pi OS installation ZIP from this checkout."""

import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
RELEASE_FILES = (
    "README.md",
    "SETUP.md",
    "VERSION",
    "requirements.txt",
    "setup.sh",
    "RUN_VOLTMETER.sh",
    "app_update.py",
    "app_version.py",
    "config.py",
    "main.py",
    "serial_monitor.py",
)


def build() -> Path:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"Expected VERSION in major.minor.patch format, got {version!r}")

    files = [ROOT / name for name in RELEASE_FILES]
    for directory in ("core", "gui", "hardware"):
        files.extend(sorted((ROOT / directory).rglob("*.py")))

    name = f"piezoelectric-monitor-{version}-raspberry-pi-os"
    output = ROOT / "dist" / f"{name}.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            relative_path = path.relative_to(ROOT).as_posix()
            member = ZipInfo(f"{name}/{relative_path}")
            member.create_system = 3  # Preserve Unix permissions even when built on Windows.
            member.external_attr = (0o100755 if path.suffix == ".sh" else 0o100644) << 16
            content = path.read_bytes()
            if path.suffix == ".sh":
                content = content.replace(b"\r\n", b"\n")
            archive.writestr(member, content, compress_type=ZIP_DEFLATED)
    return output


if __name__ == "__main__":
    print(build().relative_to(ROOT).as_posix())
