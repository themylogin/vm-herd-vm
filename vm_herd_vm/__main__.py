import argparse
from pathlib import Path

from pydantic import ValidationError
import uvicorn
import yaml

from vm_herd_vm.api import Context
from vm_herd_vm.app import create_app
from vm_herd_vm.commands import run
from vm_herd_vm.config import load_config
from vm_herd_vm.dhcpd import Dhcpd
from vm_herd_vm.virtualbox import VirtualBox


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="vm-herd-vm")
    parser.add_argument("--listen", required=True, metavar="HOST:PORT")
    parser.add_argument("--data-dir", required=True, metavar="PATH")
    args = parser.parse_args(argv)
    config_path = f"{args.data_dir}/config.yaml"
    try:
        config = load_config(config_path)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise SystemExit(f"Cannot load {config_path}: {error}")
    host, port = args.listen.rsplit(":", 1)
    context = Context(
        VirtualBox(Path(config.vm.directory), Path(config.vm.templates), run),
        Dhcpd(config.ip.host, config.ip.path, run),
    )
    uvicorn.run(create_app(context), host=host, port=int(port))


if __name__ == "__main__":
    main()
