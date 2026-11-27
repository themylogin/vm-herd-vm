import logging
from pathlib import Path
import re
import socket
import subprocess
import sys
from typing import Any
import urllib.request

import pytest
from starlette.applications import Starlette
import uvicorn

from tests.test_config import EXAMPLE
from vm_herd_vm.__main__ import main
from vm_herd_vm.dhcpd import Dhcpd
from vm_herd_vm.virtualbox import VirtualBox


def test_missing_data_dir_option(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--listen", "127.0.0.1:8743"])

    assert info.value.code == 2
    assert "--data-dir" in capsys.readouterr().err


def test_missing_config_file(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=f"Cannot load {tmp_path}/config.yaml"):
        main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path)])


def test_invalid_config_file(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text(EXAMPLE.replace("provider: dhcpd", "provider: nope"))

    with pytest.raises(SystemExit, match="provider"):
        main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path)])


def test_serves_the_configured_providers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "config.yaml").write_text(EXAMPLE)
    runs: list[tuple[Starlette, dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: runs.append((app, options)))

    main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path)])

    [(app, options)] = runs
    assert options == {"host": "127.0.0.1", "port": 8743, "log_config": None, "log_level": "debug"}
    context = app.routes[0].endpoint.__closure__[0].cell_contents  # type: ignore[attr-defined]
    assert isinstance(context.vms, VirtualBox)
    assert context.vms.directory == Path("/home/themylogin/VirtualBox VMs")
    assert context.vms.templates == Path("/home/themylogin/VirtualBox VMs/Templates")
    assert isinstance(context.ips, Dhcpd)
    assert (context.ips.host, context.ips.path) == ("themylogin@192.168.0.1", "/var/lib/dhcp/dhcpd.leases")


def test_log_level_option(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "config.yaml").write_text(EXAMPLE)
    runs: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: runs.append(options))

    main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path), "--log-level", "info"])

    assert runs[0]["log_level"] == "info"


def test_unknown_log_level(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path), "--log-level", "trace"])

    assert info.value.code == 2
    assert "--log-level" in capsys.readouterr().err


def test_config_is_logged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    (tmp_path / "config.yaml").write_text(EXAMPLE)
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: None)

    main(["--listen", "127.0.0.1:8743", "--data-dir", str(tmp_path)])

    [line] = caplog.messages
    assert line.startswith(f"config {tmp_path}/config.yaml: {{")
    assert '"host":"themylogin@192.168.0.1"' in line


def daemon_log(tmp_path: Path, *options: str) -> list[str]:
    (tmp_path / "config.yaml").write_text(EXAMPLE)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from vm_herd_vm.__main__ import main; main()",
            *("--listen", f"127.0.0.1:{port}", "--data-dir", str(tmp_path), *options),
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stderr is not None
    lines: list[str] = []
    for line in process.stderr:
        lines.append(line.rstrip("\n"))
        if "Uvicorn running on" in line:
            break
    body = b'{"jsonrpc": "2.0", "id": 1, "method": "nope"}'
    urllib.request.urlopen(f"http://127.0.0.1:{port}/api", body, timeout=10).read()
    process.terminate()
    lines.extend(line.rstrip("\n") for line in process.stderr)
    process.wait(timeout=10)
    return lines


def test_daemon_writes_the_debug_log_to_stderr(tmp_path: Path) -> None:
    lines = daemon_log(tmp_path)

    for line in lines:
        assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} (DEBUG|INFO|WARNING|ERROR) \S+: .*", line), line
    messages = [line.split(" ", 2)[2] for line in lines]
    config_line = f"DEBUG vm_herd_vm.__main__: config {tmp_path}/config.yaml: {{"
    assert any(message.startswith(config_line) for message in messages)
    assert 'DEBUG vm_herd_vm.app: request: {"jsonrpc": "2.0", "id": 1, "method": "nope"}' in messages
    assert any(message.startswith("DEBUG vm_herd_vm.app: response in ") for message in messages)
    assert any(message.startswith("INFO uvicorn.error: Uvicorn running on http://127.0.0.1:") for message in messages)
    assert any(message.startswith("INFO uvicorn.access: ") for message in messages)


def test_daemon_at_info_level_writes_no_debug_line(tmp_path: Path) -> None:
    lines = daemon_log(tmp_path, "--log-level", "info")

    assert not [line for line in lines if " DEBUG " in line]
    assert any(" INFO uvicorn.access: " in line and '"POST /api HTTP/1.1" 200' in line for line in lines)
