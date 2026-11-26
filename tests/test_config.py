from pathlib import Path

from pydantic import ValidationError
import pytest
import yaml

from vm_herd_vm.config import load_config

EXAMPLE = """\
vm:
  provider: virtualbox
  directory: "/home/themylogin/VirtualBox VMs"
  templates: "/home/themylogin/VirtualBox VMs/Templates"
ip:
  provider: dhcpd
  host: themylogin@192.168.0.1
  path: /var/lib/dhcp/dhcpd.leases
"""


def write(tmp_path: Path, text: str) -> str:
    path = tmp_path / "config.yaml"
    path.write_text(text)
    return str(path)


def test_example_file_loads(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, EXAMPLE))

    assert config.model_dump() == {
        "vm": {
            "provider": "virtualbox",
            "directory": "/home/themylogin/VirtualBox VMs",
            "templates": "/home/themylogin/VirtualBox VMs/Templates",
        },
        "ip": {"provider": "dhcpd", "host": "themylogin@192.168.0.1", "path": "/var/lib/dhcp/dhcpd.leases"},
    }


def test_unknown_provider_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="provider"):
        load_config(write(tmp_path, EXAMPLE.replace("provider: virtualbox", "provider: libvirt")))


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="memory"):
        load_config(
            write(tmp_path, EXAMPLE.replace("  provider: virtualbox\n", "  provider: virtualbox\n  memory: 1\n"))
        )


def test_relative_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="directory"):
        load_config(write(tmp_path, EXAMPLE.replace('directory: "/home/themylogin/VirtualBox VMs"', "directory: VMs")))


def test_relative_path_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="path"):
        load_config(write(tmp_path, EXAMPLE.replace("path: /var/lib/dhcp/dhcpd.leases", "path: dhcpd.leases")))


def test_empty_host_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="host"):
        load_config(write(tmp_path, EXAMPLE.replace("host: themylogin@192.168.0.1", 'host: ""')))


def test_missing_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="templates"):
        load_config(write(tmp_path, EXAMPLE.replace('  templates: "/home/themylogin/VirtualBox VMs/Templates"\n', "")))


def test_duplicate_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(yaml.constructor.ConstructorError, match="duplicate key 'ip'"):
        load_config(write(tmp_path, EXAMPLE + "ip:\n  provider: dhcpd\n  host: a\n  path: /b\n"))


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="config.yaml"):
        load_config(f"{tmp_path}/config.yaml")
