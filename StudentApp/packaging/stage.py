#!/usr/bin/env python3
"""Build StudentApp and stage OS-specific JavaFX, runtime JARs, and backend files."""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

JAVAFX_VERSION = "21.0.6"
JAVAFX_MODULES = ("base", "graphics", "controls", "fxml")
EXCLUDE_GROUP_IDS = (
    "junit,org.junit.jupiter,org.junit.platform,org.junit.vintage,"
    "org.opentest4j,org.apiguardian,org.hamcrest"
)


def detect_platform() -> tuple[str, list[str]]:
    arch = platform.machine().lower()
    if arch not in ("amd64", "x86_64"):
        raise RuntimeError(f"Unsupported architecture for staging: {platform.machine()!r}")
    if sys.platform == "win32":
        return "win", ["cmd.exe", "/d", "/c", "mvnw.cmd"]
    if sys.platform.startswith("linux"):
        return "linux", ["bash", "mvnw"]
    raise RuntimeError(f"Unsupported OS for staging: {sys.platform!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Package StudentApp and stage StudentApp/target/installer-input."
    )
    parser.add_argument(
        "--compose",
        required=True,
        help="Path to the pinned compose.yaml file to embed under backend/compose.yaml",
    )
    args = parser.parse_args(argv)

    # Resolve --compose before running Maven in StudentApp/
    compose_path = Path(args.compose).resolve()
    if not compose_path.is_file():
        raise FileNotFoundError(f"Compose file not found: {compose_path}")

    student_app_dir = Path(__file__).resolve().parents[1]
    repo_root = student_app_dir.parent
    readme_path = repo_root / "README.md"
    license_path = repo_root / "LICENSE"

    for required_file in (readme_path, license_path):
        if not required_file.is_file():
            raise FileNotFoundError(f"Required repository file missing: {required_file}")

    classifier, mvn_launcher = detect_platform()

    mvn_cmd = [
        *mvn_launcher,
        "-B",
        "-ntp",
        "-DskipTests",
        "clean",
        "package",
        "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies",
        "-DincludeScope=runtime",
        "-DoutputDirectory=target/package-deps",
        f"-DexcludeGroupIds={EXCLUDE_GROUP_IDS}",
    ]
    result = subprocess.run(mvn_cmd, cwd=student_app_dir, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Maven build/dependency copy failed with exit code {result.returncode}")

    target_dir = student_app_dir / "target"
    app_jar = target_dir / "StudentApp-1.0-SNAPSHOT.jar"
    if not app_jar.is_file():
        raise FileNotFoundError(f"Built application JAR not found: {app_jar}")

    deps_dir = target_dir / "package-deps"
    if not deps_dir.is_dir():
        raise FileNotFoundError(f"Dependency output directory not found: {deps_dir}")

    dep_jars = sorted(p for p in deps_dir.iterdir() if p.is_file() and p.suffix == ".jar")
    if not dep_jars:
        raise RuntimeError(f"No runtime JARs found in {deps_dir}")

    expected_fx = {
        f"javafx-{module}-{JAVAFX_VERSION}-{classifier}.jar"
        for module in JAVAFX_MODULES
    }
    fx_jars: list[Path] = []
    lib_jars: list[Path] = []

    for jar in dep_jars:
        name = jar.name
        if name in expected_fx:
            fx_jars.append(jar)
        elif name.startswith("javafx-"):
            # Exclude unclassified JavaFX stubs and non-matching classifiers
            continue
        else:
            lib_jars.append(jar)

    found_fx_names = {p.name for p in fx_jars}
    missing_fx = sorted(expected_fx - found_fx_names)
    if missing_fx:
        raise FileNotFoundError(
            f"Missing required JavaFX {classifier} JARs in {deps_dir}: {', '.join(missing_fx)}"
        )
    if len(fx_jars) != len(JAVAFX_MODULES):
        raise RuntimeError(
            f"Expected {len(JAVAFX_MODULES)} JavaFX JARs, found {len(fx_jars)}"
        )

    lib_names = {p.name for p in lib_jars}
    if "json-simple-1.1.jar" not in lib_names:
        raise FileNotFoundError(f"Required runtime dependency json-simple-1.1.jar missing from {deps_dir}")

    installer_input = target_dir / "installer-input"
    if installer_input.exists():
        shutil.rmtree(installer_input)

    fx_dir = installer_input / "fx"
    lib_dir = installer_input / "lib"
    backend_dir = installer_input / "backend"
    fx_dir.mkdir(parents=True)
    lib_dir.mkdir(parents=True)
    backend_dir.mkdir(parents=True)

    shutil.copy2(app_jar, installer_input / "StudentApp.jar")
    for jar in sorted(fx_jars):
        shutil.copy2(jar, fx_dir / jar.name)
    for jar in sorted(lib_jars):
        shutil.copy2(jar, lib_dir / jar.name)

    shutil.copy2(compose_path, backend_dir / "compose.yaml")
    shutil.copy2(readme_path, backend_dir / "README.md")
    shutil.copy2(license_path, installer_input / "LICENSE")

    print(
        f"Staged StudentApp ({classifier}): fx={len(fx_jars)} JARs, "
        f"lib={len(lib_jars)} JARs -> {installer_input}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
