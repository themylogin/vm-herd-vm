# Tasks

## 1. Log setup and config line

- [x] 1.1 In `vm_herd_vm/__main__.py`, add `--log-level` (choices `debug`, `info`, `warning`, `error`, default `debug`), call `logging.basicConfig` with the design format before `load_config`, and pass `log_config=None` and `log_level` to `uvicorn.run`; verify `tests/test_main.py` asserts `log_level="debug"` and `log_config=None` by default, `log_level="info"` for `--log-level info`, and exit code 2 with `--log-level` in stderr for `--log-level trace`
- [x] 1.2 Log `config <path>: <config JSON>` after a valid `load_config`; verify a `caplog` test in `tests/test_main.py` finds the line with `"host":"themylogin@192.168.0.1"` for the example config
- [x] 1.3 Update the Run section of `README.md`: describe `--log-level`, the default `debug`, stderr as the target, the line form, and `--log-level info` to hide the daemon lines; verify the documented command matches the argparse options

## 2. Command log

- [x] 2.1 In `vm_herd_vm/commands.py`, log `run: <command>` before the start and `<command> exited with code <code> in <seconds> s` with the full stdout and stderr after the exit, for zero and non-zero codes; verify `tests/test_commands.py` asserts both lines for `sh -c 'echo out; echo err >&2'`, the `exited with code 3` line with output for a failing command, and the shell quoting of an argument with a space
- [x] 2.2 Add the `log_stdout` keyword to `run`, turn `Run` into the `Protocol` from the design, give `FakeRun` the keyword and the `unlogged_stdout` list, and pass `log_stdout=False` in `Dhcpd.leases`; verify `tests/test_commands.py` asserts an exit line without `stdout:` but with the stderr for `log_stdout=False`, `tests/test_dhcpd.py` asserts the `ssh` command in `unlogged_stdout`, and `mypy` passes

## 3. Request log

- [x] 3.1 In `vm_herd_vm/app.py`, log `request: <body>` before the dispatch and `response in <seconds> s: <response>` or `no response in <seconds> s` after it; verify `tests/test_api.py` asserts the request and response lines for `list_vms`, a response line with `-32000` and `already locked` for a failing `start_vm`, and the `no response` line for a notification

## 4. Action log

- [x] 4.1 In `vm_herd_vm/api.py`, log `MAC <mac> for <name>; <count> MACs in use` after the MAC choice; verify `tests/test_api.py` asserts a line that ends with ` for build; 2 MACs in use` for one lease MAC and one machine MAC
- [x] 4.2 In `vm_herd_vm/virtualbox.py`, log `read <path>` in `list_templates` and the `copy`, `copied` and `stays blank` lines in the disk loop of `create_vm`; verify `tests/test_virtualbox.py` asserts the two `read` lines for two templates and the three disk lines for the template-with-one-disk case
- [x] 4.3 In `vm_herd_vm/virtualbox.py`, make `start_vm` and `stop_vm` read the state word, log `<name> is <state>; no start` and `<name> is <state>; no power off` for a skipped step, and remove `stopped`; verify the provider tests assert the `paused` start line and the `poweroff` stop line, and the existing start, stop and destroy tests still pass
- [x] 4.4 In `vm_herd_vm/virtualbox.py`, log `<name> is locked; attempt <next> of 15 in 1 s` before each retry wait in `unregister`, and the `remove`, `removed` and `no directory` lines in `destroy_vm`; verify the provider tests assert one `attempt 2 of 15` line for the two-attempt lock case, the `remove` and `removed` lines for the leftover directory, and `no directory` for a machine without a directory
- [x] 4.5 In `VirtualBox.vm`, run `showvminfo` through `self.run` with `log_stdout=False` and log `<name>: state <state>, mac <mac>` after the parse; verify the provider tests assert the `showvminfo` command in `unlogged_stdout`, the line `build: state running, mac 08:00:27:a1:b2:c3`, and `build: state poweroff, mac None` for a machine without `macaddress1`

## 5. Integration check

- [x] 5.1 Add a test in `tests/test_main.py` that starts `python -m vm_herd_vm` in a subprocess with the example config and a free port, waits for `Uvicorn running on`, posts the `nope` method, stops the process and reads stderr; verify the default run has the config, request and response lines and the uvicorn lines in the form `<time> <LEVEL> <logger>: <message>`, and the `--log-level info` run has the access line and no daemon line
- [x] 5.2 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass
