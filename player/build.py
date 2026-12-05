"""Builds the Player build for the system it runs on (Windows or Linux).

    python player/build.py --version 1.0.0            build/stage + the installer in dist/
    python player/build.py --version 1.0.0 --no-package   only build/stage (to try it without installing)

What it puts in the package (and nothing else):
    runtime/   a standalone Python 3.12 (python-build-standalone), so the player needs no Python
    libs/<x>/  each service's packages in its own folder (the four services need different versions)
    app/       the code of the gateway, the three games, shared/, harness/ and the launcher
    web/       the Nuxt 4 pages, built ahead of time with `nuxi generate`
No .env, no keys, no test accounts, no databases, no logs: player data is made on the player's
computer, in their own data folder, on first run.

Needs on the build machine: Python 3.11+, Node.js (LTS), internet. Windows also needs Inno Setup 6
(ISCC.exe); Linux downloads appimagetool by itself.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "build"
STAGE = BUILD / "stage"
DIST = REPO / "dist"
SERVICES = ["gateway", "mystery", "kitchen", "quiz"]
CODE = ["shared", "harness"] + SERVICES
NEVER_COPY = shutil.ignore_patterns("tests", "__pycache__", "*.pyc", "*.sqlite", "*.sqlite-*", ".pytest_cache",
                                    "pytest.ini", "conftest.py", ".env", ".env.*", "logs", "traces")
PYTHON_SERIES = "3.12"
PBS_RELEASES = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest"
APPIMAGETOOL = "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
IS_WINDOWS = sys.platform == "win32"


def run(command, **kwargs):
    print("  $", " ".join(str(part) for part in command), flush=True)
    subprocess.run([str(part) for part in command], check=True, **kwargs)


def download(url, target: Path):
    headers = {"User-Agent": "ai-arcade-build"}
    if "api.github.com" in url and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300) as reply:
        target.write_bytes(reply.read())
    return target


def runtime_triple():
    machine = platform.machine().lower()
    if IS_WINDOWS:
        return "x86_64-pc-windows-msvc"
    if sys.platform.startswith("linux") and machine in ("x86_64", "amd64"):
        return "x86_64-unknown-linux-gnu"
    sys.exit(f"Player builds are made for Windows x64 and Linux x64, not {sys.platform} {machine}.")


def fetch_runtime():
    """A standalone Python with Tk (for the launcher window), from python-build-standalone."""
    print("1. Python runtime")
    url = os.environ.get("PBS_URL")
    if not url:
        listing = json.loads(download(PBS_RELEASES, BUILD / "pbs.json").read_text(encoding="utf-8"))
        wanted = f"-{runtime_triple()}-install_only.tar.gz"
        matches = [asset["browser_download_url"] for asset in listing["assets"]
                   if asset["name"].startswith(f"cpython-{PYTHON_SERIES}.") and asset["name"].endswith(wanted)]
        if not matches:
            sys.exit(f"No cpython {PYTHON_SERIES} {wanted} in the latest python-build-standalone release. Set PBS_URL.")
        url = sorted(matches)[-1]
    archive = download(url, BUILD / "python.tar.gz")
    with tarfile.open(archive) as tar:
        tar.extractall(BUILD / "runtime-unpacked", filter="data")
    shutil.move(str(BUILD / "runtime-unpacked" / "python"), str(STAGE / "runtime"))
    python = STAGE / "runtime" / ("python.exe" if IS_WINDOWS else "bin/python3")
    run([python, "-c", "import sys, tkinter; print(sys.version)"])
    return python


def install_libraries(python: Path):
    print("2. Packages, one folder per service")
    for service in SERVICES:
        wanted = [line for line in (REPO / service / "requirements.txt").read_text(encoding="utf-8").splitlines()
                  if line.strip() and not line.strip().startswith(("#", "pytest"))]
        requirements = BUILD / f"{service}-requirements.txt"
        requirements.write_text("\n".join(wanted) + "\n", encoding="utf-8")
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
             "--target", STAGE / "libs" / service, "-r", requirements])


def copy_code():
    print("3. Code")
    for folder in CODE:
        shutil.copytree(REPO / folder, STAGE / "app" / folder, ignore=NEVER_COPY)
    (STAGE / "app" / "player").mkdir(parents=True)
    for name in ("launcher.py", "serve.py"):
        shutil.copy2(REPO / "player" / name, STAGE / "app" / "player" / name)
    for name in ("ai-arcade.png", "ai-arcade.ico"):
        shutil.copy2(REPO / "player" / "assets" / name, STAGE / name)
    leftovers = [p for p in (STAGE / "app").rglob("*") if p.name in (".env", "dev_account.py") or p.suffix == ".sqlite"]
    if leftovers:
        sys.exit(f"Refusing to package developer files: {leftovers}")


def build_pages():
    print("4. Nuxt 4 pages")
    npm = "npm.cmd" if IS_WINDOWS else "npm"
    npx = "npx.cmd" if IS_WINDOWS else "npx"
    web = REPO / "web"
    run([npm, "ci"] if (web / "package-lock.json").exists() else [npm, "install"], cwd=web)
    run([npx, "nuxi", "generate"], cwd=web)
    shutil.copytree(web / ".output" / "public", STAGE / "web")
    if not (STAGE / "web" / "index.html").exists():
        sys.exit("nuxi generate made no index.html")


def package_windows(version):
    print("5. Windows installer (Inno Setup)")
    iscc = shutil.which("ISCC") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if not Path(iscc).exists():
        sys.exit("Inno Setup 6 is not installed (ISCC.exe). Install it, or use --no-package.")
    run([iscc, f"/DAppVersion={version}", f"/DStageDir={STAGE}", f"/DOutputDir={DIST}",
         REPO / "player" / "windows" / "ai-arcade.iss"])


def package_linux(version):
    print("5. Linux AppImage")
    appdir = BUILD / "AI_Arcade.AppDir"
    shutil.copytree(STAGE, appdir / "opt" / "ai-arcade", symlinks=True)
    shutil.copy2(REPO / "player" / "linux" / "AppRun", appdir / "AppRun")
    os.chmod(appdir / "AppRun", 0o755)
    shutil.copy2(REPO / "player" / "linux" / "ai-arcade.desktop", appdir / "ai-arcade.desktop")
    shutil.copy2(REPO / "player" / "assets" / "ai-arcade.png", appdir / "ai-arcade.png")
    tool = BUILD / "appimagetool"
    download(APPIMAGETOOL, tool)
    os.chmod(tool, 0o755)
    DIST.mkdir(exist_ok=True)
    target = DIST / f"AI-Arcade-{version}-x86_64.AppImage"
    run([tool, appdir, target], env=dict(os.environ, ARCH="x86_64", APPIMAGE_EXTRACT_AND_RUN="1"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--no-package", action="store_true")
    args = parser.parse_args()
    version = args.version.removeprefix("v")
    shutil.rmtree(BUILD, ignore_errors=True)
    STAGE.mkdir(parents=True)
    python = fetch_runtime()
    install_libraries(python)
    copy_code()
    build_pages()
    (STAGE / "VERSION").write_text(version + "\n", encoding="utf-8")
    if not args.no_package:
        package_windows(version) if IS_WINDOWS else package_linux(version)
    print("Done:", DIST if not args.no_package else STAGE)


if __name__ == "__main__":
    main()
