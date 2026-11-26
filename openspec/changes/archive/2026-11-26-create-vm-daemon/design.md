# Design

## Context

See proposal.md - Why.

- **Source code to port:** `vm-herd-bak/vm_herd/vm/manager.py` (`VirtualBoxManager`: register, configure, disks, start, power off, unregister with lock wait, directory removal with path checks), `vm-herd-bak/vm_herd/vm/leases.py` (`parse_leases`, `ssh ... cat` read) and `vm-herd-bak/vm_herd/utils.py` (`run`, `CommandError`). The old code takes its settings from `vm_herd/config.py` constants and generates the MAC in the lifecycle job from the leases and the stored MACs.
- **Sibling daemon:** vm-herd-fs serves JSON-RPC 2.0 at `POST /api`, takes `--listen` and `--data-dir`, and uses the error codes `-32700`, `-32600`, `-32601`, `-32602`, `-32000`. vm-herd already has a client for that shape (`vm_herd/vm_herd_fs.py`: one POST per call, `VmHerdFsError(message)` for a JSON-RPC error).
- **Current vm-herd conventions:** Python 3.13, uv, `starlette` + `uvicorn` + `jsonrpcserver`, pydantic config with a YAML loader that rejects duplicate keys (`vm_herd/organizations.py`), ruff at 120 columns, `mypy --strict`, pytest with `starlette.testclient.TestClient`, checks in a Docker `check` profile.
- **Host:** `VBoxManage` and key-based `ssh` to the DHCP host live on the workstation of the user. The daemon must run there, as the user who owns the machines.

## Goals / Non-Goals

**Goals:**
- One `VmProvider` interface and one `IpProvider` interface, chosen from `config.yaml`. The JSON-RPC layer never imports `VBoxManage` or `ssh` details.
- Every external command goes through one injectable `run` function, so unit tests record the commands and script their output.
- Idempotent `start_vm` and `stop_vm`: a call in the target state runs no command.

**Non-Goals:**
- Rollback of a failed `create_vm`. The caller runs `destroy_vm`.
- Serialization of concurrent calls for one machine. The caller sends one call per machine at a time.
- A headless start option. The old code starts with `--type gui`; a param comes when a caller needs it.

## Decisions

**Project layout.** One Python project `vm-herd-vm` with the package `vm_herd_vm`, `pyproject.toml` with uv, `requires-python = ">=3.13"`, the ruff and mypy config of vm-herd, and `[project.scripts] vm-herd-vm = "vm_herd_vm.__main__:main"`. Modules:
- `__main__.py`: `main()` parses `--listen` and `--data-dir` with argparse, loads the config, builds the providers, and calls `uvicorn.run(app, host, port)`. `--listen` splits at the last `:`.
- `config.py`: pydantic models `VirtualBoxConfig` (`provider: Literal["virtualbox"]`, `directory`, `templates`), `DhcpdConfig` (`provider: Literal["dhcpd"]`, `host`, `path`), `Config` (`vm`, `ip`), all `extra="forbid"`; `load_config(path)` with the duplicate-key loader copied from vm-herd. Paths must start with `/`. A second provider later becomes a `Union` discriminated by `provider`.
- `commands.py`: `async run(cmd: list[str]) -> str` on `asyncio.create_subprocess_exec` and `CommandError(command, exit_code, stdout, stderr)` whose `str` holds all four. `Run = Callable[[list[str]], Awaitable[str]]`.
- `vms.py`: `VmJson` TypedDict (`name`, `state`, `mac`), `TemplateJson` TypedDict (`name`, `template: object`), pydantic `VmSettings` (`os_type`, `cpus`, `memory`, `disks`, `disk_size`, `bridge_adapter`, `efi`), and the `VmProvider` Protocol: `list_templates()`, `list_vms()`, `create_vm(name, template, settings, mac)`, `start_vm(name)`, `stop_vm(name)`, `destroy_vm(name)`. `destroy_vm` returns `False` when it found nothing to remove.
- `virtualbox.py`: `VirtualBox(directory: Path, templates: Path, run: Run)`, the port of `VirtualBoxManager`. `list_templates` globs `*/template.yaml` under `templates`, reads each file in a thread with the duplicate-key loader of `config.py`, and returns the parsed content as `template` without interpretation. A directory without the file is skipped. Invalid YAML raises `RuntimeError` that names the file, so the API answers `-32000`.
- `ips.py`: `IpProvider` Protocol with `leases() -> dict[str, str]` (MAC → IP).
- `dhcpd.py`: `Dhcpd(host, path, run)`, the port of `leases.py`.
- `api.py`: every JSON-RPC method, with `Context(vms: VmProvider, ips: IpProvider)`.
- `app.py`: `create_app(context)` returns a Starlette app with one route `POST /api`.
- Alternative: a `providers/` package with one module per provider. Rejected: two providers do not need a package; a flat layout matches vm-herd.

**Transport.** The route reads the body as text and passes it to `jsonrpcserver.async_dispatch(body, methods=..., context=context)`. jsonrpcserver produces `-32700`, `-32600` and `-32601` itself and returns an empty string for a notification; the route then answers `204`. Methods return `Success(...)`, `Error(-32602, message)` or `Error(-32000, message)`. `InvalidParams(message)` of jsonrpcserver puts the text into `data` and keeps the message `Invalid params`, so the methods build the `-32602` error themselves.

**Param validation in `api.py`.** Each method with params validates them with a pydantic model: `NameParams(name: str)` and `CreateVmParams(VmSettings)` plus `name` and `template`. Methods take `**params: object` and call `Model.model_validate(params)`; a `ValidationError` becomes `Error(-32602, ...)` with the flattened pydantic message, which names the field. Integer fields use `Field(ge=1)`.
- Alternative: rely on the signature check of jsonrpcserver. Rejected: it checks names, not types, so `"cpus": "four"` would reach `VBoxManage`.

**MAC choice lives in `api.create_vm`.** The method collects `used = {vm["mac"] for vm in await vms.list_vms()} | set(await ips.leases())`, draws `08:00:27:` plus three random bytes until the MAC is free, and passes it to the provider. The lease read runs before any provider work, so a failed read creates nothing. The prefix is the VirtualBox OUI; a later provider accepts any locally administered MAC, so the prefix stays here.
- Alternative: let the provider pick the MAC. Rejected: the provider would then need the lease source, and the MAC uniqueness rule is provider independent.

**Order of checks in `api.create_vm`.** Validate params, check the name syntax, `list_templates()` for the template, `list_vms()` for a duplicate name, `leases()`, pick the MAC, then `vms.create_vm(...)`. Every `-32602` case answers before the first `VBoxManage` write.

**VirtualBox provider.**
- `list_vms`: `list vms`, names from the regex `^"([^"]*)"`, then one `showvminfo <name> --machinereadable` per machine; `VMState` and `macaddress1` through regexes; the MAC is formatted as lower-case pairs joined by `:`. A missing `macaddress1` gives `None`.
- `state(name)` reads `VMState` for `start_vm`, `stop_vm` and `destroy_vm`. The set `{"poweroff", "aborted", "saved"}` decides: start runs `startvm --type gui` only in those states, stop runs `controlvm poweroff` only outside them.
- `create_vm`: refuse when `directory / name` exists, then `createvm` with `--basefolder`, `modifyvm`, `storagectl`, and the disk loop of the old `_create_disks` and `_apply_template_disk`. The file copy runs in `asyncio.to_thread(shutil.copyfile, ...)`. The sequence of `VBoxManage` arguments copies the old code; the spec lists them.
- `destroy_vm`: when registered, stop, then `unregistervm --delete` with the lock wait of the old `_unregister` (`is locked` or `VBOX_E_INVALID_OBJECT_STATE`, 15 attempts, 1 second). Then `removable_dir(name)` of the old code: resolve `directory / name`, refuse the templates directory and any path whose parent is not `directory`, then `shutil.rmtree` in a thread. Returns `False` when no machine and no directory existed, so the API answers `-32602`.
- `VBoxManage` is a fixed executable name; `run` finds it on `PATH`.

**dhcpd provider.** `leases()` runs `["ssh", host, "cat", path]` and returns `parse_leases(text)`, copied from the old code. `re.findall` keeps file order, so a later block for the same MAC overwrites an earlier one in the dict.

**Error mapping.** `api.py` catches `RuntimeError` (`CommandError` included) and `OSError` (file copy and removal) from the providers and answers `Error(-32000, str(error))`. The providers raise `RuntimeError` for their own refusals (directory exists, path safety, no `VMState` line).

**Tests.**
- `tests/conftest.py`: `FakeRun` records commands and answers from a dict of command prefix → output or `CommandError`; `FakeVms` and `FakeIps` implement the Protocols in memory.
- `tests/test_virtualbox.py`: drives `VirtualBox` with `FakeRun` and a `tmp_path` for `directory` and `templates`, asserts the exact argument lists, the disk copy, the lock retry (`asyncio.sleep` patched to count), and the path safety.
- `tests/test_dhcpd.py`: the parser on a sample lease text and the `ssh` command.
- `tests/test_api.py`: `TestClient(create_app(Context(FakeVms(), FakeIps())))` (needs `httpx2` in the dev group) posts to `/api` and asserts the result and error bodies of every scenario of `vm-api` and `vm-ip`.
- `tests/test_config.py`: the example file and each invalid case, with `tmp_path`.
- `tests/test_main.py`: argparse errors through `main([...])`.

**Checks in Docker, daemon on the host.** `Dockerfile` with a `check` target (uv sync with dev group, copy the package and tests, `ruff check && ruff format --check && mypy && pytest`) and `compose.yaml` with the `check` service under the `check` profile. There is no runtime image: `VBoxManage` cannot run in a container. The README documents `uv run vm-herd-vm --listen 127.0.0.1:8743 --data-dir ~/.vm-herd-vm` on the host.

## Risks / Trade-offs

- [`startvm --type gui` needs a desktop session] → The daemon runs inside the session of the user, like the old server did. A headless caller gets a `start_vm` param later.
- [No authentication: any process that reaches the address controls the machines] → The README says to bind to `127.0.0.1` or to an address the firewall limits to vm-herd.
- [`create_vm` holds the HTTP request for minutes while it copies disks] → uvicorn has no request timeout. The caller sets a long client timeout for `create_vm` and `destroy_vm`.
- [Two concurrent `create_vm` calls for one name both pass the duplicate check] → Accepted. vm-herd issues one call per name.
- [A failed `create_vm` leaves a registered machine or a directory] → The error reaches the caller, and `destroy_vm` removes both. No rollback code that can fail itself.
- [A stale lease returns an old IP after a restart of the machine] → The MAC stays the same, so dhcpd hands out the same address in practice. The caller may call `vm_ip` again.
- [`showvminfo` per machine makes `list_vms` cost one process per machine] → Accepted at this scale (a handful of machines).

## Migration Plan

New project, no data to migrate. Deploy: write `<data-dir>/config.yaml`, run `uv sync` and `uv run vm-herd-vm --listen 127.0.0.1:8743 --data-dir <data-dir>` on the workstation. Rollback: stop the process; it holds no state.
