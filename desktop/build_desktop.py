"""Build script for Letterhead Studio Windows Offline Desktop & Setup.exe.

Produces:
1. desktop/assets/letterhead_studio.ico
2. frontend/out/ static Next.js export
3. desktop/dist/LetterheadStudio/LetterheadStudio.exe (PyInstaller --onedir)
4. desktop/staging/libreoffice/ (bundled offline LibreOffice runtime if present)
5. desktop/output/LetterheadStudio-Setup.exe (Inno Setup 6 offline installer)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
DESKTOP_DIR = REPO_ROOT / "desktop"
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"


def generate_brand_icon(icon_path: Path) -> None:
    """Create a multi-resolution crisp Windows .ico matching the Studio logo."""
    icon_path.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Cobalt rounded square badge
    draw.rounded_rectangle([12, 12, 244, 244], radius=52, fill=(37, 99, 235, 255))
    # Sheet silhouette inside badge
    draw.rounded_rectangle([58, 44, 198, 212], radius=18, fill=(255, 255, 255, 255))
    # Letterhead top header band
    draw.rounded_rectangle([74, 62, 182, 92], radius=8, fill=(37, 99, 235, 255))
    # Document lines
    for y, right in ((114, 178), (138, 170), (162, 152)):
        draw.rounded_rectangle([76, y, right, y + 12], radius=5, fill=(148, 163, 184, 255))
    # Bottom letterhead accent footer bar
    draw.rounded_rectangle([74, 188, 182, 198], radius=4, fill=(59, 130, 246, 255))

    img.save(
        icon_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )


def find_host_libreoffice_dir() -> Path | None:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LibreOffice",
        Path(r"C:\Program Files\LibreOffice"),
        Path(r"C:\Program Files (x86)\LibreOffice"),
    ]
    for root in candidates:
        if (root / "program" / "soffice.exe").is_file():
            return root
    which_soffice = shutil.which("soffice")
    if which_soffice:
        resolved = Path(which_soffice).resolve()
        if resolved.parent.name.lower() == "program":
            return resolved.parent.parent
    return None


def find_inno_compiler() -> Path | None:
    on_path = shutil.which("iscc")
    if on_path:
        return Path(on_path)
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def run_step(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed (exit={proc.returncode}): {' '.join(cmd)}")


def build_frontend_static_export() -> None:
    for rel in (".next", "out"):
        target = FRONTEND_DIR / rel
        if target.exists():
            shutil.rmtree(target)

    env = os.environ.copy()
    env["NEXT_PUBLIC_DESKTOP_EXPORT"] = "1"
    env.pop("NEXT_PUBLIC_API_URL", None)
    env.pop("VERCEL", None)

    pnpm_exe = shutil.which("pnpm.cmd") or shutil.which("pnpm") or "pnpm"
    run_step([pnpm_exe, "run", "build"], cwd=FRONTEND_DIR, env=env)

    index_html = FRONTEND_DIR / "out" / "index.html"
    if not index_html.is_file():
        raise RuntimeError(f"Expected static export file missing: {index_html}")


def run_pyinstaller(venv_python: Path) -> Path:
    for rel in ("build", "dist"):
        target = DESKTOP_DIR / rel
        if target.exists():
            shutil.rmtree(target)

    run_step(
        [
            str(venv_python),
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            str(DESKTOP_DIR / "LetterheadStudio.spec"),
        ],
        cwd=DESKTOP_DIR,
    )
    exe_path = DESKTOP_DIR / "dist" / "LetterheadStudio" / "LetterheadStudio.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"PyInstaller executable not created: {exe_path}")
    return exe_path


def _prune_staged_libreoffice(staging_lo: Path) -> None:
    """Strip non-Writer bloat (40+ foreign dictionaries, 10k+ translation files, docs, themes)."""
    for rel_file in ("LibreOffice.msi", "CREDITS.fodt", "LICENSE.html"):
        target = staging_lo / rel_file
        if target.is_file():
            target.unlink(missing_ok=True)

    for rel_dir in (
        "help",
        "readmes",
        "share/gallery",
        "share/template",
        "share/wizards",
        "share/firebird",
        "share/Scripts",
        "share/tipoftheday",
    ):
        target = staging_lo / rel_dir
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)

    ext_dir = staging_lo / "share" / "extensions"
    if ext_dir.is_dir():
        for child in ext_dir.iterdir():
            if child.is_dir() and child.name != "dict-en":
                shutil.rmtree(child, ignore_errors=True)

    cfg_dir = staging_lo / "share" / "config"
    if cfg_dir.is_dir():
        for zf in cfg_dir.glob("images_*.zip"):
            if zf.name != "images_colibre.zip":
                zf.unlink(missing_ok=True)

    res_dir = staging_lo / "program" / "resource"
    if res_dir.is_dir():
        keep_langs = {"common", "en", "en_us", "en_gb"}
        for child in res_dir.iterdir():
            if child.is_dir() and child.name.lower() not in keep_langs:
                shutil.rmtree(child, ignore_errors=True)


def stage_libreoffice(include_libreoffice: bool, refresh: bool = False) -> Path | None:
    staging_lo = DESKTOP_DIR / "staging" / "libreoffice"
    if not include_libreoffice:
        if staging_lo.exists():
            shutil.rmtree(staging_lo)
        return None

    if not refresh and (staging_lo / "program" / "soffice.exe").is_file():
        _prune_staged_libreoffice(staging_lo)
        print(f"\n>>> Reusing trimmed staged LibreOffice in {staging_lo}", flush=True)
        return staging_lo

    if staging_lo.exists():
        shutil.rmtree(staging_lo)

    lo_src = find_host_libreoffice_dir()
    if lo_src is None:
        raise RuntimeError(
            "LibreOffice directory was not found on this machine; cannot bundle offline Engine B."
        )

    print(f"\n>>> Staging LibreOffice from {lo_src} -> {staging_lo}", flush=True)
    staging_lo.parent.mkdir(parents=True, exist_ok=True)
    robocopy = shutil.which("robocopy")
    if robocopy:
        proc = subprocess.run(
            [
                robocopy,
                str(lo_src),
                str(staging_lo),
                "/MIR",
                "/NFL",
                "/NDL",
                "/NJH",
                "/NJS",
                "/MT:8",
                "/XF",
                "LibreOffice.msi",
                "CREDITS.fodt",
                "LICENSE.html",
            ],
            check=False,
        )
        if proc.returncode >= 8:
            raise RuntimeError(f"robocopy failed with exit code {proc.returncode}")
    else:
        shutil.copytree(lo_src, staging_lo, dirs_exist_ok=True)

    _prune_staged_libreoffice(staging_lo)
    files = list(f for f in staging_lo.rglob("*") if f.is_file())
    total_mb = sum(f.stat().st_size for f in files) / (1024 * 1024)
    print(f">>> Trimmed LibreOffice staged: {len(files)} files ({total_mb:.1f} MB)", flush=True)
    return staging_lo


def run_smoke_test(exe_path: Path, staged_lo: Path | None) -> None:
    temp_data = DESKTOP_DIR / "build" / "smoke_data"
    if temp_data.exists():
        shutil.rmtree(temp_data)
    temp_data.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["LETTERHEAD_DESKTOP_DATA_DIR"] = str(temp_data)
    env["LETTERHEAD_DESKTOP_SMOKE_TEST"] = "1"
    if staged_lo is not None:
        env["LIBREOFFICE_PATH"] = str(staged_lo / "program" / "soffice.exe")

    print(f"\n>>> {exe_path} --smoke-test", flush=True)
    proc = subprocess.run(
        [str(exe_path), "--smoke-test"],
        cwd=str(exe_path.parent),
        env=env,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        log_file = temp_data / "logs" / "letterhead_studio.log"
        log_tail = log_file.read_text(encoding="utf-8")[-1500:] if log_file.is_file() else ""
        raise RuntimeError(f"Smoke test failed (exit={proc.returncode}). Log:\n{log_tail}")

    if staged_lo is not None:
        fixture_docx = BACKEND_DIR / "tests" / "fixtures" / "sample_multipage_agreement.docx"
        if fixture_docx.is_file():
            lo_profile = temp_data / "lo_smoke_profile"
            lo_out = temp_data / "lo_smoke_out"
            lo_profile.mkdir(parents=True, exist_ok=True)
            lo_out.mkdir(parents=True, exist_ok=True)
            soffice = staged_lo / "program" / "soffice.exe"
            print(f"\n>>> Verifying staged LibreOffice DOCX->PDF: {soffice}", flush=True)
            lo_proc = subprocess.run(
                [
                    str(soffice),
                    "--headless",
                    "--nologo",
                    "--nodefault",
                    "--nolockcheck",
                    "--norestore",
                    "--nofirststartwizard",
                    f"-env:UserInstallation={lo_profile.resolve().as_uri()}",
                    "--convert-to",
                    "pdf:writer_pdf_Export",
                    "--outdir",
                    str(lo_out),
                    str(fixture_docx),
                ],
                cwd=str(temp_data),
                timeout=90,
                check=False,
            )
            rendered = lo_out / f"{fixture_docx.stem}.pdf"
            if lo_proc.returncode != 0 or not rendered.is_file():
                raise RuntimeError(f"Staged LibreOffice conversion failed (exit={lo_proc.returncode})")
            print(f">>> Staged LibreOffice rendered {rendered.name} ({rendered.stat().st_size} bytes)", flush=True)

    shutil.rmtree(temp_data, ignore_errors=True)


def build_inno_installer() -> Path:
    import time

    iscc = find_inno_compiler()
    if iscc is None:
        raise RuntimeError(
            "Inno Setup compiler (ISCC.exe) not found. Install JRSoftware.InnoSetup."
        )

    out_dir = DESKTOP_DIR / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_out = DESKTOP_DIR / "build" / "iscc_out"
    tmp_out.mkdir(parents=True, exist_ok=True)

    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            for leftover in tmp_out.glob("*.exe"):
                leftover.unlink(missing_ok=True)
            run_step(
                [str(iscc), f"/O{tmp_out}", str(DESKTOP_DIR / "installer.iss")],
                cwd=DESKTOP_DIR,
            )
            break
        except RuntimeError as exc:
            last_err = exc
            if attempt == 3:
                raise
            print(f">>> ISCC attempt {attempt} failed ({exc}); retrying in 2s...", flush=True)
            time.sleep(2.0)

    built_exe = tmp_out / "LetterheadStudio-Setup.exe"
    if not built_exe.is_file():
        raise RuntimeError(f"Installer not created in staging dir: {built_exe}")

    setup_exe = out_dir / "LetterheadStudio-Setup.exe"
    if setup_exe.exists():
        setup_exe.unlink(missing_ok=True)
    shutil.move(str(built_exe), str(setup_exe))
    if not setup_exe.is_file():
        raise RuntimeError(f"Installer not created: {setup_exe} ({last_err})")
    return setup_exe


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Letterhead Studio Desktop Installer")
    parser.add_argument(
        "--with-libreoffice",
        action="store_true",
        help="Bundle local LibreOffice (~702 MB) for offline DOCX/TXT Smart Reflow (larger installer).",
    )
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="Stop after creating PyInstaller EXE + smoke test without running Inno Setup.",
    )
    parser.add_argument(
        "--keep-staging",
        action="store_true",
        help="Keep intermediate desktop/build, desktop/dist, desktop/staging, and frontend/out files.",
    )
    parser.add_argument(
        "--package-only",
        action="store_true",
        help="Reuse existing desktop/dist and desktop/staging and run smoke + Inno Setup.",
    )
    args = parser.parse_args()

    venv_python = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    if not venv_python.is_file():
        venv_python = Path(sys.executable)

    include_libreoffice = bool(args.with_libreoffice)

    if not args.package_only:
        print("1/5 Generating Windows icon...", flush=True)
        generate_brand_icon(DESKTOP_DIR / "assets" / "letterhead_studio.ico")

        print("2/5 Exporting Next.js static frontend...", flush=True)
        build_frontend_static_export()

        print("3/5 Building PyInstaller bundle...", flush=True)
        exe_path = run_pyinstaller(venv_python)

        print("4/5 Staging LibreOffice (if requested)...", flush=True)
        staged_lo = stage_libreoffice(include_libreoffice=include_libreoffice)
    else:
        exe_path = DESKTOP_DIR / "dist" / "LetterheadStudio" / "LetterheadStudio.exe"
        staged_lo = stage_libreoffice(include_libreoffice=include_libreoffice)

    print("4b Running frozen executable smoke test...", flush=True)
    run_smoke_test(exe_path, staged_lo)

    if args.skip_installer:
        print(f"\nDone! Frozen desktop app ready at: {exe_path}", flush=True)
        return 0

    print("5/5 Building Inno Setup installer...", flush=True)
    setup_exe = build_inno_installer()
    size_mb = setup_exe.stat().st_size / (1024 * 1024)
    if not args.keep_staging:
        print("Cleaning temporary build/staging artifacts...", flush=True)
        for cleanup_dir in (
            DESKTOP_DIR / "build",
            DESKTOP_DIR / "dist",
            DESKTOP_DIR / "staging",
            FRONTEND_DIR / "out",
            FRONTEND_DIR / ".next" / "cache",
        ):
            if cleanup_dir.exists():
                shutil.rmtree(cleanup_dir, ignore_errors=True)
    print(f"\nSUCCESS! Installer created: {setup_exe} ({size_mb:.1f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
