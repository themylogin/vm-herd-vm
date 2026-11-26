# Tasks

## 1. Project scaffold

- [x] 1.1 Create `pyproject.toml` (project `vm-herd-vm`, package `vm_herd_vm`, Python >=3.13, deps `starlette`, `uvicorn[standard]`, `jsonrpcserver`, `pydantic`, `pyyaml`; dev `mypy`, `pytest`, `ruff`, `types-pyyaml`; the ruff, mypy strict and pytest config of vm-herd; script `vm-herd-vm = "vm_herd_vm.__main__:main"`), `.gitignore` (`/.venv`, `__pycache__`) and `vm_herd_vm/__init__.py`; verify `uv lock` in the check image writes `uv.lock`
- [x] 1.2 Create `Dockerfile` with a `check` target (uv 0.9.30 from `ghcr.io/astral-sh/uv`, `uv sync --locked`, copy `vm_herd_vm` and `tests`, command `ruff check && ruff format --check && mypy && pytest`) and `compose.yaml` with the `check` service under the `check` profile; verify `docker compose --profile check run --rm --build check` runs and reports no tests

## 2. Commands and config

- [x] 2.1 Write `vm_herd_vm/commands.py` with `run`, `CommandError` and the `Run` type from the design; verify `tests/test_commands.py` runs `["sh", "-c", "exit 3"]` and asserts the message holds the command, exit code 3 and the stderr text
- [x] 2.2 Write `vm_herd_vm/config.py` with `VirtualBoxConfig`, `DhcpdConfig`, `Config`, the duplicate-key loader and `load_config`; verify `tests/test_config.py` loads the example file of the `daemon` spec and rejects an unknown provider, an unknown key, a relative `directory`, a duplicate `ip` key and a missing file with messages that name the problem

## 3. Provider interfaces and VirtualBox

- [x] 3.1 Write `vm_herd_vm/vms.py` (`VmJson`, `VmSettings`, `VmProvider`) and `vm_herd_vm/ips.py` (`IpProvider`); verify `mypy` passes with a `FakeVms` and `FakeIps` in `tests/conftest.py` that implement both Protocols
- [x] 3.2 Write `vm_herd_vm/virtualbox.py` with `list_templates`, `list_vms` and `state`; verify `tests/test_virtualbox.py` feeds `list vms` and `showvminfo` output through `FakeRun` and asserts the sorted items, the lower-case colon MAC and `None` for a missing `macaddress1`
- [x] 3.3 Add `create_vm` to `virtualbox.py` (directory check, `createvm --basefolder`, `modifyvm`, `storagectl`, disk loop with template copy and `sethduuid`); verify tests assert the exact argument lists of the EFI and BIOS cases, the three blank disks case, the template-with-one-disk case (file copied, `closemedium` and `sethduuid` run for disk 1 only), and the refusal when the directory exists
- [x] 3.4 Add `start_vm`, `stop_vm` and `destroy_vm` to `virtualbox.py` (startable states, `controlvm poweroff`, `unregistervm --delete` with the lock wait, directory removal with path safety, `False` when nothing existed); verify tests cover saved and paused starts, running and poweroff stops, the two-attempt lock retry with a patched `asyncio.sleep`, the fail-fast on another error, the leftover directory, the templates directory refusal and the symlink refusal

## 4. dhcpd provider

- [x] 4.1 Write `vm_herd_vm/dhcpd.py` with `parse_leases` and `Dhcpd.leases`; verify `tests/test_dhcpd.py` asserts the `ssh <host> cat <path>` command, the later-block-wins case, the upper-case MAC case and the block without a `hardware ethernet` line

## 5. JSON-RPC API

- [x] 5.1 Write `vm_herd_vm/api.py` with `Context`, the param models, `list_templates`, `list_vms`, `start_vm`, `stop_vm`, `destroy_vm`, `vm_ip` and the error mapping, and `vm_herd_vm/app.py` with `create_app`; verify `tests/test_api.py` posts through `TestClient` and asserts the results, `-32601` for an unknown method, `-32700` for `hello`, `-32602` with `name` for `{"name": 5}`, `-32602` for an unknown machine, `null` and the IP for `vm_ip`, and `-32000` with the command text for a failing provider
- [x] 5.2 Add `create_vm` to `api.py` (param model, name rules, template check, duplicate check, lease read, MAC choice, provider call); verify tests assert the returned item and the recorded provider call, `-32602` naming `bridge_adapter` and `cpus` for a missing and a wrong param, `-32602` for `a/b`, `""` and a duplicate name, `-32602` for an unknown template, `-32000` with no provider call when the lease read fails, and a MAC outside the used set with prefix `08:00:27:`

## 6. Entry point and docs

- [x] 6.1 Write `vm_herd_vm/__main__.py` with `main(argv)` (argparse, `load_config`, provider construction from `provider`, `uvicorn.run`); verify `tests/test_main.py` asserts a `SystemExit` naming `--data-dir` when it is missing and a `SystemExit` naming the config path when the file is missing
- [x] 6.2 Write `README.md`: purpose, the config example, the host run command `uv run vm-herd-vm --listen 127.0.0.1:8743 --data-dir <data-dir>`, the no-authentication note, one `curl` example per method with its result, the error code table, and the check command; verify the config example parses with `load_config`

## 7. Integration check

- [x] 7.1 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass

## 8. Template settings

- [x] 8.1 Make `list_templates` return `{"name", "template"}` items for the directories that hold `template.yaml`, skip the others, and fail with `-32000` naming the file for invalid YAML; verify the provider tests cover the three cases, the API test asserts the item shape, and `create_vm` still rejects a template that is not listed
