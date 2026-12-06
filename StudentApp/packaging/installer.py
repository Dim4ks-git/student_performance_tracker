#!/usr/bin/env python3
"""Build the native MSI (Windows x64) or RPM (Linux x86_64) installer via JDK 25 jpackage."""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION_RE = re.compile(r"^1\.0\.([1-9][0-9]*)$")
WIN_UPGRADE_UUID = "069e8a69-51a0-40e6-a56b-15fa9e3ea80c"
LINUX_RPM_DEPS = "gtk3, fontconfig, dejavu-sans-fonts, mesa-libGL, libXtst, libXxf86vm"


def validate_version(version: str) -> str:
    match = VERSION_RE.fullmatch(version)
    if not match:
        raise ValueError(f"Invalid version {version!r}; expected 1.0.N with N in 1..65535")
    patch = int(match.group(1))
    if not (1 <= patch <= 65535):
        raise ValueError(f"Version patch component out of range 1..65535: {patch}")
    return version


def detect_target() -> str:
    arch = platform.machine().lower()
    if arch not in ("amd64", "x86_64"):
        raise RuntimeError(f"Unsupported architecture: {platform.machine()!r}; x64 required")
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise RuntimeError(f"Unsupported OS: {sys.platform!r}")


def find_jpackage() -> str:
    exe_name = "jpackage.exe" if sys.platform == "win32" else "jpackage"
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidate = Path(java_home) / "bin" / exe_name
        if candidate.is_file():
            return str(candidate)
    resolved = shutil.which(exe_name)
    if resolved:
        return resolved
    raise FileNotFoundError(f"Could not locate {exe_name} on JAVA_HOME or PATH")


def verify_jdk25_jpackage(jpackage_bin: str) -> str:
    result = subprocess.run(
        [jpackage_bin, "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"jpackage --version failed: {result.stderr.strip()}")
    ver = result.stdout.strip()
    if not re.match(r"^25(?:\D|$)", ver):
        raise RuntimeError(f"JDK 25 jpackage required, found version {ver!r}")
    return ver


def build_command(
    *,
    jpackage_bin: str,
    target_os: str,
    version: str,
    installer_input: Path,
    dest_dir: Path,
    lib_jars: list[Path],
) -> tuple[list[str], str, str]:
    cp_entries = ["$APPDIR/StudentApp.jar", *(f"$APPDIR/lib/{jar.name}" for jar in lib_jars)]
    classpath_value = os.pathsep.join(cp_entries)

    cmd = [
        jpackage_bin,
        "--name",
        "StudentApp",
        "--app-version",
        version,
        "--input",
        str(installer_input),
        "--dest",
        str(dest_dir),
        "--main-jar",
        "StudentApp.jar",
        "--main-class",
        "com.agile.studentapp.Launcher",
        "--add-modules",
        "java.se,jdk.unsupported",
        "--java-options",
        "--module-path=$APPDIR/fx",
        "--java-options",
        "--add-modules=javafx.controls,javafx.fxml",
        "--java-options",
        "--enable-native-access=javafx.graphics",
        "--java-options",
        f"-Djava.class.path={classpath_value}",
    ]

    if target_os == "windows":
        cmd.extend(
            [
                "--type",
                "msi",
                "--install-dir",
                "StudentApp",
                "--win-menu",
                "--win-shortcut",
                "--win-upgrade-uuid",
                WIN_UPGRADE_UUID,
            ]
        )
        return cmd, ".msi", f"StudentApp-{version}-windows-x64.msi"

    cmd.extend(
        [
            "--type",
            "rpm",
            "--install-dir",
            "/opt",
            "--linux-package-name",
            "studentapp",
            "--linux-app-release",
            "1",
            "--linux-shortcut",
            "--linux-rpm-license-type",
            "MIT",
            "--linux-package-deps",
            LINUX_RPM_DEPS,
        ]
    )
    return cmd, ".rpm", f"studentapp-{version}-1.x86_64.rpm"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build native StudentApp MSI/RPM installer from staged installer-input."
    )
    parser.add_argument("--version", required=True, help="Suite version 1.0.N (1 <= N <= 65535)")
    parser.add_argument("--out", required=True, help="Output directory for the native installer")
    args = parser.parse_args(argv)

    version = validate_version(args.version)
    target_os = detect_target()
    jpackage_bin = find_jpackage()
    verify_jdk25_jpackage(jpackage_bin)

    student_app_dir = Path(__file__).resolve().parents[1]
    installer_input = student_app_dir / "target" / "installer-input"
    if not installer_input.is_dir():
        raise FileNotFoundError(
            f"Staged installer input directory not found: {installer_input} (run stage.py first)"
        )

    app_jar = installer_input / "StudentApp.jar"
    fx_dir = installer_input / "fx"
    lib_dir = installer_input / "lib"
    compose_file = installer_input / "backend" / "compose.yaml"
    if not app_jar.is_file():
        raise FileNotFoundError(f"Missing staged app JAR: {app_jar}")
    if not compose_file.is_file():
        raise FileNotFoundError(f"Missing staged backend Compose file: {compose_file}")
    expected_classifier = "win" if target_os == "windows" else "linux"
    expected_fx = {
        f"javafx-{module}-21.0.6-{expected_classifier}.jar"
        for module in ("base", "graphics", "controls", "fxml")
    }
    if not fx_dir.is_dir():
        raise FileNotFoundError(f"Missing staged JavaFX directory: {fx_dir}")
    found_fx = {p.name for p in fx_dir.iterdir() if p.is_file() and p.suffix == ".jar"}
    missing_fx = sorted(expected_fx - found_fx)
    if missing_fx:
        raise FileNotFoundError(
            f"Missing staged JavaFX JARs in {fx_dir}: {', '.join(missing_fx)}"
        )

    if not lib_dir.is_dir():
        raise FileNotFoundError(f"Missing staged library directory: {lib_dir}")
    lib_jars = sorted(
        (p for p in lib_dir.iterdir() if p.is_file() and p.suffix == ".jar"),
        key=lambda p: p.name,
    )
    if not any(p.name == "json-simple-1.1.jar" for p in lib_jars):
        raise FileNotFoundError(f"Missing json-simple-1.1.jar in {lib_dir}")

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="studentapp-jpackage-") as tmp:
        dest_dir = Path(tmp) / "dest"
        dest_dir.mkdir()

        cmd, ext, public_name = build_command(
            jpackage_bin=jpackage_bin,
            target_os=target_os,
            version=version,
            installer_input=installer_input,
            dest_dir=dest_dir,
            lib_jars=lib_jars,
        )

        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"jpackage exited with status {result.returncode}")

        outputs = sorted(p for p in dest_dir.iterdir() if p.is_file() and p.suffix == ext)
        if len(outputs) != 1:
            raise RuntimeError(
                f"Expected exactly 1 {ext} output in {dest_dir}, found {len(outputs)}: "
                f"{[p.name for p in outputs]}"
            )
        produced = outputs[0]
        if produced.stat().st_size <= 0:
            raise RuntimeError(f"Produced installer is empty: {produced}")

        final_path = out_dir / public_name
        shutil.copy2(produced, final_path)

    print(f"Built {target_os} installer: {final_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
