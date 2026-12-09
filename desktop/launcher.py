"""Offline Windows desktop launcher for Letterhead Studio.

Starts the bundled FastAPI server (Engine A PyMuPDF + Engine B LibreOffice + SQLite)
on a local loopback port, serves the static Next.js UI directly from FastAPI, and
opens inside an Edge WebView2 window (with automatic default-browser fallback).
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _repo_or_bundle_roots() -> tuple[Path, Path]:
    """Return (resource_root, app_dir) for frozen PyInstaller and dev runs."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        meipass = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
        return meipass, exe_dir
    repo_root = Path(__file__).resolve().parents[1]
    backend_dir = repo_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    return repo_root, repo_root


def _resolve_user_data_dir() -> Path:
    explicit = os.environ.get("LETTERHEAD_DESKTOP_DATA_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        return (base / "LetterheadStudio").resolve()
    return (Path.home() / ".letterhead-studio").resolve()


def _configure_logging_and_stdio(data_dir: Path) -> logging.Logger:
    logs_dir = data_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "letterhead_studio.log"

    # In --noconsole Windows PyInstaller builds, stdout/stderr are None; redirect
    # cleanly so third-party libraries never crash calling .write() or .isatty().
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    logger = logging.getLogger("letterhead_desktop")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(
            log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
    return logger


def _get_or_create_signing_secret(data_dir: Path) -> str:
    secret_path = data_dir / "signing_secret.key"
    if secret_path.is_file():
        existing = secret_path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    generated = secrets.token_urlsafe(48)
    secret_path.write_text(generated, encoding="utf-8")
    return generated


def _pick_local_port(preferred_port: int = 18421) -> int:
    for candidate in (preferred_port, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", candidate))
                return int(sock.getsockname()[1])
            except OSError:
                continue
    raise RuntimeError("Could not bind a free local port on 127.0.0.1.")


def _find_bundled_frontend_dir(resource_root: Path, app_dir: Path) -> Path:
    candidates = [
        resource_root / "web",
        app_dir / "web",
        app_dir / "_internal" / "web",
        resource_root / "frontend" / "out",
    ]
    for path in candidates:
        if (path / "index.html").is_file():
            return path
    raise RuntimeError(
        "Static frontend assets ('web/index.html') were not found in the application bundle."
    )


def _find_bundled_soffice(resource_root: Path, app_dir: Path) -> Path | None:
    for root in (app_dir, resource_root, app_dir / "_internal"):
        candidate = root / "libreoffice" / "program" / "soffice.exe"
        if candidate.is_file():
            return candidate
    return None


def _http_local(
    port: int, method: str, path: str, timeout_seconds: float = 5.0
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout_seconds)
    try:
        conn.request(method, path)
        resp = conn.getresponse()
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, headers, body
    finally:
        conn.close()


def _wait_for_health(port: int, timeout_seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            status_code, _, _ = _http_local(port, "GET", "/api/v1/system/health", timeout_seconds=1.5)
            if status_code == 200:
                return True
        except Exception:
            time.sleep(0.15)
    return False


def _launch_browser_fallback_ui(base_url: str, logger: logging.Logger) -> None:
    webbrowser.open(base_url)
    try:
        import tkinter as tk

        root = tk.Tk()
        root.title("Letterhead Studio (Local Server)")
        root.geometry("430x165")
        root.resizable(False, False)

        frame = tk.Frame(root, padx=16, pady=14)
        frame.pack(fill="both", expand=True)

        tk.Label(
            frame,
            text="Letterhead Studio is running offline on your PC.",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        tk.Label(
            frame,
            text=f"Address: {base_url}\nKeep this window open while working; close it to shut down.",
            justify="left",
            pady=6,
        ).pack(anchor="w")

        btns = tk.Frame(frame, pady=6)
        btns.pack(anchor="e")
        tk.Button(btns, text="Open Studio", command=lambda: webbrowser.open(base_url)).pack(
            side="left", padx=6
        )
        tk.Button(btns, text="Quit", command=root.destroy).pack(side="left")
        root.mainloop()
    except Exception as exc:
        logger.warning("Fallback control window closed/unavailable: %s", exc)


def main() -> int:
    resource_root, app_dir = _repo_or_bundle_roots()
    data_dir = _resolve_user_data_dir()
    storage_dir = data_dir / "storage"
    webview_dir = data_dir / "webview"
    storage_dir.mkdir(parents=True, exist_ok=True)
    webview_dir.mkdir(parents=True, exist_ok=True)

    logger = _configure_logging_and_stdio(data_dir)
    logger.info("Starting Letterhead Studio Desktop (frozen=%s)", getattr(sys, "frozen", False))

    port = _pick_local_port(18421)
    base_url = f"http://127.0.0.1:{port}"
    frontend_dir = _find_bundled_frontend_dir(resource_root, app_dir)
    bundled_soffice = _find_bundled_soffice(resource_root, app_dir)

    # Configure backend environment BEFORE importing backend modules.
    os.environ["APP_ENV"] = "production"
    os.environ["DOWNLOAD_SIGNING_SECRET"] = _get_or_create_signing_secret(data_dir)
    os.environ["CORS_ORIGINS"] = base_url
    os.environ["CORS_ORIGIN_REGEX"] = ""
    os.environ["STORAGE_ROOT"] = str(storage_dir)
    os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{(storage_dir / 'letterhead_studio.db').as_posix()}"
    os.environ["REDIS_URL"] = ""
    os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
    os.environ["FRONTEND_DIST_DIR"] = str(frontend_dir)
    if bundled_soffice is not None:
        os.environ["LIBREOFFICE_PATH"] = str(bundled_soffice)

    try:
        logger.info("Resolved frontend=%s, bundled_lo=%s", frontend_dir, bundled_soffice)
        import uvicorn
        from app.core.config import get_settings
        from app.db.base import Base
        from app.db.session import engine
        import app.models  # noqa: F401
        from app.main import create_app

        get_settings.cache_clear()
        settings = get_settings()
        settings.ensure_storage_dirs()
        Base.metadata.create_all(bind=engine)

        app = create_app()
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            access_log=False,
        )
        server = uvicorn.Server(config)

        server_thread = threading.Thread(target=server.run, name="uvicorn-desktop", daemon=True)
        server_thread.start()
        logger.info("Waiting for backend health on port %s...", port)

        if not _wait_for_health(port, timeout_seconds=20.0):
            logger.error("Local backend failed to answer health check within timeout.")
            server.should_exit = True
            return 1

        logger.info("Backend healthy at %s (bundled LibreOffice=%s)", base_url, bundled_soffice)

        if "--smoke-test" in sys.argv or os.environ.get("LETTERHEAD_DESKTOP_SMOKE_TEST", "") == "1":
            try:
                st, _, h_raw = _http_local(port, "GET", "/api/v1/system/health", timeout_seconds=5.0)
                if st != 200:
                    raise RuntimeError(f"Health endpoint returned {st}")
                health_body = json.loads(h_raw.decode("utf-8"))
                if not health_body.get("database_connected"):
                    raise RuntimeError(f"Database check failed: {health_body}")

                st, _, _ = _http_local(port, "GET", "/", timeout_seconds=5.0)
                if st != 200:
                    raise RuntimeError(f"Unexpected root status: {st}")

                st, hdrs, _ = _http_local(port, "GET", "/pdf.worker.min.mjs", timeout_seconds=5.0)
                if st != 200:
                    raise RuntimeError(f"Unexpected .mjs status: {st}")
                ctype = hdrs.get("content-type", "")
                if "javascript" not in ctype.lower():
                    raise RuntimeError(f"Unexpected .mjs Content-Type: {ctype}")

                st, _, d_raw = _http_local(port, "POST", "/api/v1/jobs/demo", timeout_seconds=90.0)
                if st not in (200, 201):
                    raise RuntimeError(f"Demo endpoint failed ({st}): {d_raw[:300]!r}")
                demo_data = json.loads(d_raw.decode("utf-8"))
                jobs = demo_data.get("jobs") or []
                if not jobs or jobs[0].get("status") != "COMPLETED":
                    raise RuntimeError(f"Demo job did not complete: {demo_data}")
                dl_path = jobs[0].get("download_url")
                if not dl_path:
                    raise RuntimeError("Missing signed download_url from demo job")

                st, _, pdf_raw = _http_local(port, "GET", dl_path, timeout_seconds=10.0)
                if st != 200 or not pdf_raw.startswith(b"%PDF-"):
                    raise RuntimeError(f"Downloaded artifact invalid ({st})")

                print(f"SMOKE_OK {base_url} {json.dumps(health_body)}", flush=True)
                logger.info("Smoke test passed: %s", health_body)
                return 0
            finally:
                server.should_exit = True
                server_thread.join(timeout=4.0)

        force_browser = os.environ.get("LETTERHEAD_DESKTOP_BROWSER", "").strip() == "1"
        try:
            if force_browser:
                raise RuntimeError("Forced browser mode via LETTERHEAD_DESKTOP_BROWSER=1")
            import webview

            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.create_window(
                "Letterhead Studio",
                base_url,
                width=1360,
                height=860,
                min_size=(960, 640),
            )
            start_kwargs = {"private_mode": False, "storage_path": str(webview_dir)}
            if os.name == "nt":
                start_kwargs["gui"] = "edgechromium"
            webview.start(**start_kwargs)
        except Exception as exc:
            logger.info("Using browser fallback (%s)", exc)
            _launch_browser_fallback_ui(base_url, logger)
        finally:
            logger.info("Shutting down local server.")
            server.should_exit = True
            server_thread.join(timeout=4.0)

        return 0
    except BaseException as exc:
        logger.exception("Desktop launcher fatal error: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
