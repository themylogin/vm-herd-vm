# Proposal

## Why

vm-herd needs to create, start, stop and destroy VirtualBox machines on the workstation and to learn their IPs. The code that did this lives in the old monolith `vm-herd-bak`, tied to its database, its FastAPI routes and its provisioning. vm-herd itself runs in Docker and cannot call `VBoxManage`. The VM work needs a daemon on the host with a small JSON-RPC API, like vm-herd-fs.

## What Changes

- **New project `vm-herd-vm`:** a Python daemon, package `vm_herd_vm`, started with `--listen <host:port>` and `--data-dir <path>`. It reads `<data-dir>/config.yaml` on start and does not start when the file is invalid.
- **Config:** a `vm` block (`provider`, `directory`, `templates`) and an `ip` block (`provider`, `host`, `path`). The only `vm` provider is `virtualbox`. The only `ip` provider is `dhcpd`.
- **Transport:** JSON-RPC 2.0 at `POST /api`, with the error codes of vm-herd-fs. Every call is synchronous: the response comes when the work is done or failed (user choice). The daemon keeps no job state and no database.
- **VM API:** `list_templates`, `list_vms`, `create_vm`, `start_vm`, `stop_vm`, `destroy_vm`. `create_vm` takes the machine settings as params (`os_type`, `cpus`, `memory`, `disks`, `disk_size`, `bridge_adapter`, `efi`) instead of the constants of the old code (user choice). It registers the machine, picks a free MAC, copies the template disks, and returns without a start.
- **IP API:** `vm_ip` returns the IP of a VM from the DHCP leases, or `null` when no lease holds its MAC (user choice). The caller polls.
- **Provider layer:** the VM methods and the IP method each call one provider interface. The VirtualBox provider is a port of `vm_herd/vm/manager.py` and `vm_herd/vm/leases.py` from `vm-herd-bak`, without the database, the status store, the work directories and the provisioning. A second provider plugs in through `config.yaml` later.
- **Checks:** ruff, mypy strict and pytest run in Docker through a `check` Compose profile. The daemon itself runs on the host, because it needs `VBoxManage` and `ssh`.

Out of scope: duplication of a VM, work directories and mounts (vm-herd-fs), provisioning over SSH, progress reporting, template settings files (`vm.yaml`), and a second provider.

## Capabilities

### New Capabilities

- `daemon`: the command line, the config file and its validation, the JSON-RPC transport and its error codes, and the provider selection.
- `vm-api`: the methods `list_templates`, `list_vms`, `create_vm`, `start_vm`, `stop_vm` and `destroy_vm`: params, results, name rules and errors, independent of the provider.
- `virtualbox`: how the VirtualBox provider realizes the VM methods: the `VBoxManage` calls, the disk layout, the MAC choice, the lock wait, and the path safety of the directory removal.
- `vm-ip`: the method `vm_ip`, and how the dhcpd provider reads and matches the leases.

### Modified Capabilities

None. The project is new.

## Impact

- New files: `pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `README.md`, `.gitignore`, the package `vm_herd_vm/` and `tests/`.
- Dependencies: `starlette`, `uvicorn[standard]`, `jsonrpcserver`, `pydantic`, `pyyaml`; dev: `mypy`, `pytest`, `ruff`, `types-pyyaml`.
- Host: the daemon runs as the user who owns the VirtualBox machines, with `VBoxManage` on `PATH` and key-based `ssh` to the DHCP host.
- vm-herd: a later change gives vm-herd a client for this API. This change does not touch vm-herd.
