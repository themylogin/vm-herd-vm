# Proposal

## Why

The daemon writes no log of its own. Only uvicorn prints its start lines and access lines. When a call is slow, hangs or fails, the operator cannot see which request came in, which `VBoxManage` or `ssh` command runs, or which step the daemon is at. The user wants a verbose debug log of every action and every command, on by default.

## What Changes

- **New option `--log-level`:** values `debug`, `info`, `warning` and `error`. The default is `debug`, so the debug log is on without the option (user choice). The option sets the level for the daemon log and for uvicorn.
- **One log stream:** all lines go to stderr in one format: time, level, logger name, message. The uvicorn lines use the same format.
- **Request log:** every JSON-RPC request body and its response body, with the time the call took.
- **Command log:** every external command before it starts, then its exit code, time, stdout and stderr in full. This covers each `VBoxManage` and `ssh` call. Two commands are exceptions, and the log omits their stdout (user choice). The lease read prints the full DHCP lease file. `VBoxManage showvminfo` prints a few hundred lines per machine and runs for every machine on each `list_vms`, also inside `start_vm`, `stop_vm`, `vm_ip` and `create_vm`. In place of that output, the log has one line per machine with its state and MAC.
- **Action log:** each step that runs no command: the config load, a template file read, a disk copy, a directory removal, a skipped start or stop, an unregister retry, and the MAC choice.
- All daemon lines use level `debug`. `--log-level info` hides them and keeps the uvicorn lines.

Out of scope: a log file, log rotation, structured (JSON) log lines, request IDs, and a log-level change without restart.

## Capabilities

### New Capabilities

- `debug-log`: what the daemon logs, at which level, in which format, and where the lines go: requests, commands and the actions without a command.

### Modified Capabilities

- `daemon`: the requirement "Command line" gets the optional `--log-level` option with the default `debug`.

## Impact

- Code: `vm_herd_vm/__main__.py` (option, log setup, config line, uvicorn arguments), `vm_herd_vm/app.py` (request log), `vm_herd_vm/commands.py` (command log), `vm_herd_vm/dhcpd.py` (lease read without stdout), `vm_herd_vm/virtualbox.py` (`showvminfo` without stdout, machine line, action log) and `vm_herd_vm/api.py` (action log).
- Tests: new log assertions in `tests/test_commands.py`, `tests/test_api.py`, `tests/test_virtualbox.py`, `tests/test_dhcpd.py` and `tests/test_main.py`. The uvicorn argument check in `tests/test_main.py` changes. `FakeRun` in `tests/conftest.py` accepts the new `run` keyword.
- Docs: `README.md` describes `--log-level` and the log.
- Dependencies: none. The change uses the standard `logging` module.
