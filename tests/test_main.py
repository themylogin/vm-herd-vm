from pathlib import Path
from typing import Any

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
    assert options == {"host": "127.0.0.1", "port": 8743}
    context = app.routes[0].endpoint.__closure__[0].cell_contents  # type: ignore[attr-defined]
    assert isinstance(context.vms, VirtualBox)
    assert context.vms.directory == Path("/home/themylogin/VirtualBox VMs")
    assert context.vms.templates == Path("/home/themylogin/VirtualBox VMs/Templates")
    assert isinstance(context.ips, Dhcpd)
    assert (context.ips.host, context.ips.path) == ("themylogin@192.168.0.1", "/var/lib/dhcp/dhcpd.leases")
