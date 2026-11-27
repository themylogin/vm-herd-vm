import argparse
import logging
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

log = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="vm-herd-vm")
    parser.add_argument("--listen", required=True, metavar="HOST:PORT")
    parser.add_argument("--data-dir", required=True, metavar="PATH")
    parser.add_argument("--log-level", choices=["debug", "info", "warning", "error"], default="debug")
    args = parser.parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config_path = f"{args.data_dir}/config.yaml"
    try:
        config = load_config(config_path)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise SystemExit(f"Cannot load {config_path}: {error}")
    log.debug("config %s: %s", config_path, config.model_dump_json())
    host, port = args.listen.rsplit(":", 1)
    context = Context(
        VirtualBox(Path(config.vm.directory), Path(config.vm.templates), run),
        Dhcpd(config.ip.host, config.ip.path, run),
    )
    uvicorn.run(create_app(context), host=host, port=int(port), log_config=None, log_level=args.log_level)


if __name__ == "__main__":
    main()
