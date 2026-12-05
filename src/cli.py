"""Cross-platform CLI orchestrator for the UNESP grader application."""

from __future__ import annotations

import argparse
import atexit
import getpass
import logging
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Iterable
from pathlib import Path
from types import FrameType
from typing import Any, NoReturn

import httpx
import keyring

from src.core.config import get_settings
from src.core.logging import configure_logging, resolve_log_level
from src.core.version import get_version

API_HOST = "127.0.0.1"
API_PORT = 8000
UI_HOST = "127.0.0.1"
UI_PORT = 8501
API_HEALTH_URL = f"http://{API_HOST}:{API_PORT}/api/v1/health"
UI_URL = f"http://{UI_HOST}:{UI_PORT}"
HEALTH_TIMEOUT_SECONDS = 30.0
HEALTH_POLL_INTERVAL_SECONDS = 0.5
SECRET_SERVICE = "unesp-grader"
SECRET_NAMES = ("GATEWAY_API_KEY", "CF_ACCOUNT_ID", "CF_GATEWAY_ID")

logger = logging.getLogger(__name__)

_api_process: subprocess.Popen[str] | None = None
_ui_process: subprocess.Popen[str] | None = None
_shutdown_event = threading.Event()
_log_path: Path | None = None


def _configure_logging() -> None:
    """Resolve the log level and secrets, then install the file handler."""
    global _log_path
    settings = get_settings()
    secrets = [settings.gateway_api_key] if settings.gateway_api_key else []
    _log_path = configure_logging(
        level=resolve_log_level(settings.log_level),
        secrets=secrets,
    )
    logger.info("Starting unesp-grader %s", get_version())


def _log_path_suffix() -> str:
    """Return a pt-BR suffix naming the log file, or an empty string."""
    return f" Detalhes salvos em {_log_path}." if _log_path else ""


def _startup_kwargs() -> dict[str, Any]:
    """Return Windows-only flags that isolate child processes in their own group."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {}


def _forward_output(stream: Iterable[str], logger: logging.Logger) -> None:
    """Forward each subprocess output line (rstripped) to the logger at INFO."""
    for line in stream:
        logger.info(line.rstrip("\n"))


def _spawn_reader(process: subprocess.Popen[str]) -> None:
    """Read ``process.stdout`` on a daemon thread and forward it to the logger."""
    threading.Thread(
        target=_forward_output,
        args=(process.stdout, logger),
        daemon=True,
    ).start()


def _start_api() -> subprocess.Popen[str]:
    """Spawn the FastAPI server on loopback, capturing its output to the log."""
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "src.api.main:app",
            "--host",
            API_HOST,
            "--port",
            str(API_PORT),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **_startup_kwargs(),
    )
    _spawn_reader(process)
    return process


def _start_ui() -> subprocess.Popen[str]:
    """Spawn the Streamlit UI on loopback, capturing its output to the log."""
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "src/ui/app.py",
            "--server.address",
            UI_HOST,
            "--server.port",
            str(UI_PORT),
            "--server.headless",
            "true",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **_startup_kwargs(),
    )
    _spawn_reader(process)
    return process


def _wait_healthy(url: str, timeout: float = HEALTH_TIMEOUT_SECONDS) -> None:
    """Poll the health endpoint until it returns HTTP 200 or the timeout expires."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            response = httpx.get(url, timeout=5.0)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() >= deadline:
            raise TimeoutError(f"API did not become healthy at {url}")
        time.sleep(HEALTH_POLL_INTERVAL_SECONDS)


def _port_in_use(host: str, port: int) -> bool:
    """Return True when a socket cannot bind to the given address."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def _open_browser(url: str) -> None:
    """Open the UI in the default browser, logging a warning if that fails."""
    try:
        opened = webbrowser.open(url)
    except Exception:
        logger.warning("Não foi possível abrir o navegador; acesse %s manualmente.", url)
        return
    if not opened:
        logger.warning("Não foi possível abrir o navegador; acesse %s manualmente.", url)


def _shutdown() -> None:
    """Terminate any running child processes."""
    global _api_process, _ui_process
    for process in (_api_process, _ui_process):
        if process is None or process.poll() is not None:
            continue
        process.terminate()
        if sys.platform == "win32":
            process.kill()
    _api_process = None
    _ui_process = None


def _handle_signal(signum: int, frame: FrameType | None) -> NoReturn:
    """Shut down children and exit cleanly on SIGINT/SIGTERM."""
    _shutdown_event.set()
    _shutdown()
    raise SystemExit(0)


def _install_lifecycle() -> None:
    """Register signal handlers and the atexit backstop."""
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    atexit.register(_shutdown)


def _wait_for_shutdown() -> None:
    """Block until a termination signal is delivered."""
    _shutdown_event.wait()


def main(argv: list[str] | None = None) -> None:
    """Dispatch the requested subcommand, defaulting to the full application."""
    args = _build_parser().parse_args(argv)
    if args.command == "api-only":
        run_api_only()
    elif args.command == "set-secrets":
        run_set_secrets()
    else:
        _launch_app()


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser with the standalone subcommands."""
    parser = argparse.ArgumentParser(
        prog="unesp-grader",
        description="Orquestrador local do corretor UNESP.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {get_version()}",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("api-only", help="Inicia apenas o backend FastAPI.")
    subparsers.add_parser(
        "set-secrets",
        help="Configura as credenciais no cofre do sistema.",
    )
    return parser


def _launch_app() -> None:
    """Start the API, wait for health, start the UI, open the browser, then block."""
    global _api_process, _ui_process

    _install_lifecycle()
    _configure_logging()
    _api_process = _start_api()
    try:
        _wait_healthy(API_HEALTH_URL)
    except TimeoutError:
        logger.error(
            "O backend não ficou pronto em 30 segundos; encerrando a aplicação.%s",
            _log_path_suffix(),
        )
        _shutdown()
        raise SystemExit(1) from None
    if _port_in_use(UI_HOST, UI_PORT):
        logger.error(
            "A porta %d já está em uso em %s; encerre o processo que a ocupa e tente novamente.%s",
            UI_PORT,
            UI_HOST,
            _log_path_suffix(),
        )
        _shutdown()
        raise SystemExit(1)
    _ui_process = _start_ui()
    _open_browser(UI_URL)
    _wait_for_shutdown()
    _shutdown()


def run_api_only() -> None:
    """Start only the FastAPI server and block until shutdown."""
    global _api_process

    _install_lifecycle()
    _configure_logging()
    _api_process = _start_api()
    _wait_for_shutdown()
    _shutdown()


def run_set_secrets() -> None:
    """Prompt for each credential and store non-empty values in the OS keyring."""
    for name in SECRET_NAMES:
        value = getpass.getpass(f"{name}: ")
        if not value:
            print(f"{name}: valor vazio; ignorado.")
            continue
        try:
            keyring.set_password(SECRET_SERVICE, name, value)
        except keyring.errors.NoKeyringError:
            print("Nenhum cofre de credenciais disponível; instale um backend de chaveiro.")
            return
        print(f"{name}: salvo com segurança.")
