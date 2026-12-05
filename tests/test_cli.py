"""Unit tests for the cross-platform CLI orchestrator."""

from __future__ import annotations

import io
import logging
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from types import FrameType
from unittest.mock import MagicMock, Mock

import pytest

from src import cli


@pytest.fixture(autouse=True)
def reset_cli_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate module-level child-process and logging state between tests."""
    monkeypatch.setattr(cli, "_api_process", None)
    monkeypatch.setattr(cli, "_ui_process", None)
    monkeypatch.setattr(cli, "_log_path", None)
    monkeypatch.setattr(cli, "configure_logging", Mock(return_value=None))
    monkeypatch.setattr(
        cli,
        "get_settings",
        Mock(return_value=Mock(log_level="INFO", gateway_api_key="")),
    )
    cli._shutdown_event.clear()
    yield
    cli._shutdown_event.clear()


def make_process_mock() -> Mock:
    """Return a process whose ``poll`` reports it is still running."""
    process = Mock()
    process.poll.return_value = None
    process.stdout = io.StringIO("")
    return process


def make_popen(events: list[str]) -> Mock:
    """Return a Popen stand-in that records which server was launched."""

    def spawn(command: list[str], **kwargs: object) -> Mock:
        if "streamlit" in command:
            events.append("ui")
        else:
            events.append("api")
        return make_process_mock()

    return Mock(side_effect=spawn)


def test_forward_output_forwards_each_line_stripped() -> None:
    """LOG-02: each subprocess line is forwarded at INFO without its newline."""
    sink = Mock()

    cli._forward_output(["line one\n", "line two\n"], sink)

    sink.info.assert_any_call("line one")
    sink.info.assert_any_call("line two")
    assert sink.info.call_count == 2


def test_spawn_reader_starts_daemon_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-02: output is read on a daemon thread bound to the process stdout."""
    thread = Mock()
    monkeypatch.setattr(cli.threading, "Thread", thread)
    process = make_process_mock()

    cli._spawn_reader(process)

    thread.assert_called_once()
    kwargs = thread.call_args.kwargs
    assert kwargs["daemon"] is True
    assert kwargs["target"] is cli._forward_output


def test_start_api_redirects_output_and_spawns_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LOG-02: the API process is spawned with piped, merged text output."""
    popen = Mock(return_value=make_process_mock())
    reader = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_spawn_reader", reader)

    cli._start_api()

    kwargs = popen.call_args.kwargs
    assert kwargs["stdout"] is subprocess.PIPE
    assert kwargs["stderr"] is subprocess.STDOUT
    assert kwargs["text"] is True
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["errors"] == "replace"
    reader.assert_called_once()


def test_start_ui_redirects_output_and_spawns_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LOG-02: the UI process is spawned with piped, merged text output."""
    popen = Mock(return_value=make_process_mock())
    reader = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_spawn_reader", reader)

    cli._start_ui()

    kwargs = popen.call_args.kwargs
    assert kwargs["stdout"] is subprocess.PIPE
    assert kwargs["stderr"] is subprocess.STDOUT
    assert kwargs["text"] is True
    reader.assert_called_once()


def test_start_api_returns_the_spawned_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-02: the spawned process is returned to the caller."""
    process = make_process_mock()
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(cli, "_spawn_reader", Mock())

    assert cli._start_api() is process


def test_configure_logging_resolves_level_and_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LOG-09: the level and non-empty gateway key are forwarded to the handler."""
    settings = Mock(log_level="debug", gateway_api_key="sk-123")
    monkeypatch.setattr(cli, "get_settings", Mock(return_value=settings))
    configure = Mock(return_value=Path("/tmp/app.log"))
    monkeypatch.setattr(cli, "configure_logging", configure)

    cli._configure_logging()

    configure.assert_called_once_with(level=logging.DEBUG, secrets=["sk-123"])
    assert cli._log_path == Path("/tmp/app.log")


def test_configure_logging_omits_empty_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-03: an unset gateway key is not passed to the redaction filter."""
    settings = Mock(log_level="INFO", gateway_api_key="")
    monkeypatch.setattr(cli, "get_settings", Mock(return_value=settings))
    configure = Mock(return_value=None)
    monkeypatch.setattr(cli, "configure_logging", configure)

    cli._configure_logging()

    configure.assert_called_once_with(level=logging.INFO, secrets=[])
    assert cli._log_path is None


def test_version_flag_prints_identifier_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI-01: ``--version`` prints the program name and identifier, then exits 0."""
    monkeypatch.setattr(cli, "get_version", lambda: "abc1234")

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--version"])

    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == "unesp-grader abc1234"


def test_launch_app_configures_logging_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-05: the full app configures logging before launching."""
    configure_logging = Mock()
    monkeypatch.setattr(cli, "_configure_logging", configure_logging)
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(subprocess, "Popen", make_popen([]))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli, "_open_browser", Mock())

    cli.main([])

    configure_logging.assert_called_once()


def test_api_only_configures_logging_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-05: api-only also configures logging."""
    configure_logging = Mock()
    monkeypatch.setattr(cli, "_configure_logging", configure_logging)
    monkeypatch.setattr(subprocess, "Popen", make_popen([]))
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())

    cli.main(["api-only"])

    configure_logging.assert_called_once()


def test_timeout_message_includes_log_path(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LOG-05: the backend-timeout message names the log file."""
    monkeypatch.setattr(cli, "_configure_logging", Mock())
    monkeypatch.setattr(cli, "_log_path", Path("/tmp/app.log"))
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=make_process_mock()))
    monkeypatch.setattr(cli, "_wait_healthy", Mock(side_effect=TimeoutError))
    monkeypatch.setattr(cli.webbrowser, "open", Mock())
    caplog.set_level(logging.ERROR)

    with pytest.raises(SystemExit):
        cli.main([])

    messages = [record.getMessage() for record in caplog.records]
    assert any("Detalhes salvos em /tmp/app.log" in message for message in messages)


def test_port_message_includes_log_path(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LOG-05: the port-in-use message names the log file."""
    monkeypatch.setattr(cli, "_configure_logging", Mock())
    monkeypatch.setattr(cli, "_log_path", Path("/tmp/app.log"))
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=make_process_mock()))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    probe = MagicMock()
    probe.bind.side_effect = OSError("address already in use")
    sock = MagicMock()
    sock.__enter__.return_value = probe
    monkeypatch.setattr(cli.socket, "socket", MagicMock(return_value=sock))
    monkeypatch.setattr(cli.webbrowser, "open", Mock())
    caplog.set_level(logging.ERROR)

    with pytest.raises(SystemExit):
        cli.main([])

    messages = [record.getMessage() for record in caplog.records]
    assert any("Detalhes salvos em /tmp/app.log" in message for message in messages)


def test_timeout_message_omits_path_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LOG-05: no path is claimed when the log file could not be created."""
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=make_process_mock()))
    monkeypatch.setattr(cli, "_wait_healthy", Mock(side_effect=TimeoutError))
    monkeypatch.setattr(cli.webbrowser, "open", Mock())
    caplog.set_level(logging.ERROR)

    with pytest.raises(SystemExit):
        cli.main([])

    messages = [record.getMessage() for record in caplog.records]
    assert any("O backend não ficou pronto" in message for message in messages)
    assert all("Detalhes salvos" not in message for message in messages)


def test_main_starts_api_server_on_loopback_8000(monkeypatch: pytest.MonkeyPatch) -> None:
    popen = make_popen([])
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli, "_open_browser", Mock())

    cli.main([])

    api_calls = [call for call in popen.call_args_list if "src.api.main:app" in call.args[0]]
    assert len(api_calls) == 1
    command = list(api_calls[0].args[0])
    assert "uvicorn" in command
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "8000"


def test_main_polls_health_until_200_before_starting_ui(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    def spawn(command: list[str], **kwargs: object) -> Mock:
        events.append(("ui" if "streamlit" in command else "api", None))
        return make_process_mock()

    responses = [Mock(status_code=503), Mock(status_code=200)]

    def fake_get(url: str, timeout: float) -> Mock:
        response = responses.pop(0)
        events.append(("health", response.status_code))
        events.append(("health-url", url))
        return response

    monkeypatch.setattr(subprocess, "Popen", Mock(side_effect=spawn))
    monkeypatch.setattr(cli.httpx, "get", Mock(side_effect=fake_get))
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli.time, "sleep", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli, "_open_browser", Mock())

    cli.main([])

    assert events == [
        ("api", None),
        ("health", 503),
        ("health-url", cli.API_HEALTH_URL),
        ("health", 200),
        ("health-url", cli.API_HEALTH_URL),
        ("ui", None),
    ]


def test_main_starts_streamlit_and_opens_browser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    popen = make_popen([])
    browser = Mock(return_value=True)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli.webbrowser, "open", browser)

    cli.main([])

    ui_calls = [call for call in popen.call_args_list if "streamlit" in call.args[0]]
    assert len(ui_calls) == 1
    command = list(ui_calls[0].args[0])
    assert "run" in command
    assert "src/ui/app.py" in command
    assert command[command.index("--server.address") + 1] == "127.0.0.1"
    assert command[command.index("--server.port") + 1] == "8501"
    browser.assert_called_once_with("http://127.0.0.1:8501")


def test_main_terminates_backend_and_exits_nonzero_when_health_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = make_process_mock()
    popen = Mock(return_value=api)
    browser = Mock()
    health = Mock(return_value=Mock(status_code=503))
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli.httpx, "get", health)
    monkeypatch.setattr(cli.time, "sleep", Mock())
    # Deadline is set at 0.0; the poll survives 29.9s but gives up at exactly 30.0s.
    # A 31s threshold would keep polling past 30.0s (extra call), so this pins 30s.
    monkeypatch.setattr(cli.time, "monotonic", Mock(side_effect=[0.0, 29.9, 30.0, 40.0]))
    monkeypatch.setattr(cli.webbrowser, "open", browser)

    with pytest.raises(SystemExit) as excinfo:
        cli.main([])

    assert excinfo.value.code != 0
    assert health.call_count == 2
    api.terminate.assert_called_once()
    assert popen.call_count == 1
    browser.assert_not_called()


def test_main_surfaces_error_and_exits_nonzero_when_ui_port_is_in_use(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = make_process_mock()
    popen = Mock(return_value=api)
    browser = Mock()
    probe = MagicMock()
    probe.bind.side_effect = OSError("address already in use")
    sock = MagicMock()
    sock.__enter__.return_value = probe
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli.socket, "socket", MagicMock(return_value=sock))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli.webbrowser, "open", browser)
    caplog.set_level(logging.ERROR)

    with pytest.raises(SystemExit) as excinfo:
        cli.main([])

    assert excinfo.value.code != 0
    probe.bind.assert_called_once_with((cli.UI_HOST, cli.UI_PORT))
    api.terminate.assert_called_once()
    assert popen.call_count == 1
    browser.assert_not_called()
    messages = [record.getMessage() for record in caplog.records]
    assert any(f"A porta {cli.UI_PORT}" in message for message in messages)


def test_main_logs_warning_and_continues_when_browser_fails(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    events: list[str] = []
    browser = Mock(side_effect=RuntimeError("no browser available"))
    monkeypatch.setattr(subprocess, "Popen", make_popen(events))
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli.webbrowser, "open", browser)
    caplog.set_level(logging.WARNING)

    cli.main([])

    assert events == ["api", "ui"]
    browser.assert_called_once_with("http://127.0.0.1:8501")
    messages = [record.getMessage() for record in caplog.records]
    assert any("Não foi possível abrir o navegador" in message for message in messages)


def test_main_terminates_both_children_on_sigint_and_sigterm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handlers: dict[int, Callable[[int, FrameType | None], object]] = {}

    def fake_signal(signum: int, handler: Callable[[int, FrameType | None], object]) -> None:
        handlers[signum] = handler

    api = make_process_mock()
    ui = make_process_mock()
    processes = iter([api, ui])
    monkeypatch.setattr(cli.signal, "signal", fake_signal)
    monkeypatch.setattr(
        subprocess, "Popen", Mock(side_effect=lambda *args, **kwargs: next(processes))
    )
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_open_browser", Mock())

    def trigger_shutdown() -> None:
        handler = handlers[cli.signal.SIGTERM]
        assert handler is cli._handle_signal
        handler(cli.signal.SIGTERM, None)

    monkeypatch.setattr(cli, "_wait_for_shutdown", trigger_shutdown)

    with pytest.raises(SystemExit) as excinfo:
        cli.main([])

    assert excinfo.value.code == 0
    assert cli.signal.SIGINT in handlers
    assert cli.signal.SIGTERM in handlers
    api.terminate.assert_called_once()
    ui.terminate.assert_called_once()


def test_api_only_starts_only_the_api_process(monkeypatch: pytest.MonkeyPatch) -> None:
    popen = make_popen([])
    browser = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli.webbrowser, "open", browser)

    cli.main(["api-only"])

    assert popen.call_count == 1
    command = list(popen.call_args.args[0])
    assert "src.api.main:app" in command
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "8000"
    assert not any("streamlit" in call.args[0] for call in popen.call_args_list)
    browser.assert_not_called()


def test_set_secrets_prompts_and_stores_each_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompts = Mock(side_effect=["key-value", "account-value", "gateway-value"])
    store = Mock()
    monkeypatch.setattr(cli.getpass, "getpass", prompts)
    monkeypatch.setattr(cli.keyring, "set_password", store)

    cli.main(["set-secrets"])

    assert prompts.call_count == 3
    prompted = " ".join(call.args[0] for call in prompts.call_args_list)
    for name in cli.SECRET_NAMES:
        assert name in prompted
    assert store.call_count == 3
    stored = {call.args[1]: call.args[2] for call in store.call_args_list}
    assert stored == {
        "GATEWAY_API_KEY": "key-value",
        "CF_ACCOUNT_ID": "account-value",
        "CF_GATEWAY_ID": "gateway-value",
    }
    assert all(call.args[0] == "unesp-grader" for call in store.call_args_list)


def test_set_secrets_skips_empty_values(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = Mock(side_effect=["", "account-value", ""])
    store = Mock()
    monkeypatch.setattr(cli.getpass, "getpass", prompts)
    monkeypatch.setattr(cli.keyring, "set_password", store)

    cli.main(["set-secrets"])

    assert prompts.call_count == 3
    store.assert_called_once_with("unesp-grader", "CF_ACCOUNT_ID", "account-value")


def test_set_secrets_never_prints_credential_values(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    prompts = Mock(side_effect=["secret-key", "secret-account", "secret-gateway"])
    input_mock = Mock(side_effect=AssertionError("input must not be used"))
    monkeypatch.setattr(cli.getpass, "getpass", prompts)
    monkeypatch.setattr(cli.keyring, "set_password", Mock())
    monkeypatch.setattr("builtins.input", input_mock)

    cli.main(["set-secrets"])

    captured = capsys.readouterr()
    for secret in ("secret-key", "secret-account", "secret-gateway"):
        assert secret not in captured.out
        assert secret not in captured.err
    assert prompts.call_count == 3
    input_mock.assert_not_called()


def test_windows_startup_uses_new_process_group(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    popen = Mock(return_value=make_process_mock())
    monkeypatch.setattr(subprocess, "Popen", popen)

    cli._start_api()
    cli._start_ui()

    assert popen.call_count == 2
    assert all(call.kwargs["creationflags"] == 0x200 for call in popen.call_args_list)


def test_shutdown_terminates_and_kills_both_children_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli.sys, "platform", "win32")
    api = make_process_mock()
    ui = make_process_mock()
    monkeypatch.setattr(cli, "_api_process", api)
    monkeypatch.setattr(cli, "_ui_process", ui)

    cli._shutdown()

    api.terminate.assert_called_once_with()
    ui.terminate.assert_called_once_with()
    api.kill.assert_called_once_with()
    ui.kill.assert_called_once_with()
    assert cli._api_process is None
    assert cli._ui_process is None


def test_atexit_backstop_terminates_running_children(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registered: list[Callable[[], None]] = []
    monkeypatch.setattr(cli.atexit, "register", registered.append)
    monkeypatch.setattr(cli.signal, "signal", Mock())
    monkeypatch.setattr(cli, "_port_in_use", Mock(return_value=False))
    monkeypatch.setattr(cli, "_wait_healthy", Mock())
    monkeypatch.setattr(cli, "_wait_for_shutdown", Mock())
    monkeypatch.setattr(cli, "_open_browser", Mock())
    monkeypatch.setattr(
        subprocess,
        "Popen",
        Mock(side_effect=[make_process_mock(), make_process_mock()]),
    )

    cli.main([])

    assert cli._shutdown in registered
    api = make_process_mock()
    ui = make_process_mock()
    monkeypatch.setattr(cli, "_api_process", api)
    monkeypatch.setattr(cli, "_ui_process", ui)

    registered[-1]()

    api.terminate.assert_called_once_with()
    ui.terminate.assert_called_once_with()


def test_posix_startup_does_not_use_new_process_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    popen = Mock(return_value=make_process_mock())
    monkeypatch.setattr(subprocess, "Popen", popen)

    cli._start_api()
    cli._start_ui()

    assert popen.call_count == 2
    assert all("creationflags" not in call.kwargs for call in popen.call_args_list)
