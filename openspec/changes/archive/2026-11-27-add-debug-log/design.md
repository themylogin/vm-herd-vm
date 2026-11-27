# Design

## Context

See proposal.md - Why.

- No module of `vm_herd_vm` uses `logging` today. `__main__.main` calls `uvicorn.run(app, host=..., port=...)`, so uvicorn applies its own log config and its own line format.
- Every external command goes through `commands.run`. `VirtualBox` and `Dhcpd` get `run` injected, and the tests inject `FakeRun`.
- Every request goes through the `rpc` handler in `app.create_app`, which passes the body text to `jsonrpcserver.async_dispatch`.
- The steps that run no command live in `VirtualBox` (`list_templates`, `create_vm`, `start_vm`, `stop_vm`, `unregister`, `destroy_vm`) and in `api.create_vm` (the MAC choice).

## Goals / Non-Goals

**Goals:**
- One log setup point in `main`. Modules only call `logging.getLogger(__name__)`.
- The command log sits in `commands.run`, so a new command gets logged with no extra code.
- The request log sits in the `rpc` handler, so a new JSON-RPC method gets logged with no extra code.

**Non-Goals:**
- Log lines in `FakeRun`. The command log tests run the real `run` with `sh` and `echo`, as `tests/test_commands.py` does today.
- A log line per `VBoxManage` argument parse or per regex match. The command log already holds the full output.

## Decisions

**Log setup in `main`.** `main` adds `--log-level` with `choices=["debug", "info", "warning", "error"]` and `default="debug"`. It then calls `logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")`, before `load_config`. It passes `log_config=None` and `log_level=args.log_level` to `uvicorn.run`. With `log_config=None`, uvicorn adds no handlers, so its loggers send their lines to the root handler in the same format. uvicorn still sets the level of its own loggers from `log_level`.
- Alternative: keep the uvicorn log config and add a handler for `vm_herd_vm` only. Rejected: two line formats on one stream.
- Alternative: set the level on the `vm_herd_vm` logger only and keep the root at `WARNING`. Rejected: one more logger setup line with no gain. The `debug` root level also shows the one asyncio line about the event loop selector, which is harmless.
- Alternative: a `--quiet` flag. Rejected: `--log-level` also lets the operator hide the uvicorn access lines with `warning`.

**Config line in `main`.** After `load_config` succeeds, `main` logs `config <path>: <config.model_dump_json()>`. The config holds no secrets: `ip.host` is a user and host, and `ssh` uses keys.

**Command log in `commands.run`.** `run` logs `run: <shlex.join(command)>` before `create_subprocess_exec`. It takes `time.monotonic()` before the start and after `wait()`. It then logs one record for both exit cases: `<shlex.join(command)> exited with code <code> in <seconds:.2f> s\nstdout:\n<stdout>\nstderr:\n<stderr>`. `CommandError.__init__` builds the same text without the time. `run` builds the log text itself, because a zero exit creates no `CommandError`.
- Alternative: log the output line by line while the command runs. Rejected: `communicate()` reads the pipes to the end, and no command here prints progress that the user waits for.
- Alternative: cut the output at a size limit. Rejected: the user asked for a verbose log, and the limit would hide the part of an output that matters.

**Lease read and `showvminfo` without stdout.** `run` gets the keyword `log_stdout: bool = True`. With `False`, the exit record drops `stdout:` and the output, and keeps the code, the time and stderr. `CommandError` keeps the full text, so a failed command still answers `-32000` with all the output. `Dhcpd.leases` and `VirtualBox.vm` pass `log_stdout=False`. `VirtualBox.vm` calls `self.run` directly for this, because `vboxmanage(*args)` takes no keyword. After the parse, `VirtualBox.vm` logs `<name>: state <state>, mac <mac>` from the item it returns. `Run` changes from a `Callable` alias to a `Protocol` with `async def __call__(self, command: list[str], log_stdout: bool = True) -> str`, because a `Callable` type cannot hold a keyword with a default. `FakeRun.__call__` takes the same keyword and appends each command with `log_stdout=False` to a new list `unlogged_stdout`, so `tests/test_dhcpd.py` and `tests/test_virtualbox.py` can assert the flag.
- Alternative: give `vboxmanage` the `log_stdout` keyword too. Rejected: `vm` is its only caller that needs it.
- Alternative: `run` skips stdout for any command that starts with `ssh`. Rejected: a hidden rule in `commands.py` that depends on the caller.
- Alternative: drop stdout of every successful command. Rejected: it also hides the short `VBoxManage` replies, such as the UUID from `createvm`.

**Request log in `app.rpc`.** The handler decodes the body, logs `request: <body>`, takes `time.monotonic()`, runs `async_dispatch`, and logs `response in <seconds:.2f> s: <response>` or `no response in <seconds:.2f> s`. The handler logs the raw body text, not a parsed form, so a body that is not JSON shows as it came in.

**Action log in `VirtualBox` and `api`.** Each module gets `log = logging.getLogger(__name__)`. The lines and their place:
- `list_templates`: `read <path>` before `read_text`.
- `create_vm` disk loop: `copy <source> to <vdi>` before `copyfile`, `copied <source> to <vdi> in <seconds:.2f> s` after it, or `no <source>; <vdi> stays blank` in a new `else` branch of `if source.is_file()`.
- `start_vm` and `stop_vm`: an `else` branch logs `<name> is <state>; no start` or `<name> is <state>; no power off`. `stopped(name)` returns a bool and the log needs the state word. So both methods read `state = (await self.vm(name))["state"]` and test `state in {"poweroff", "aborted", "saved"}`. `destroy_vm` calls `stop_vm`, so it keeps working. `stopped` loses its callers and goes away.
- `unregister`: the loop index gives the attempt number. Before `asyncio.sleep(1)` it logs `<name> is locked; attempt <index + 2> of 15 in 1 s`.
- `destroy_vm`: `remove <dir>` before `rmtree`, `removed <dir> in <seconds:.2f> s` after it, and `no directory <dir>` in a new `else` branch of `if target.is_dir()`.
- `api.create_vm`: after `generate_mac(used)`, it logs `MAC <mac> for <name>; <len(used)> MACs in use`. The MAC goes into a local variable for the log and the provider call.

All daemon lines use `log.debug`. Messages use `%s` arguments, not f-strings, so a filtered level skips the formatting.

**Duration text.** All durations use `time.monotonic()` and the format `.2f`. No helper wraps the two-line pattern. It occurs in four places (command, request, copy, removal), and each place logs a different message.

**Unit tests.** Tests use the pytest `caplog` fixture with `caplog.set_level(logging.DEBUG)`. They assert the literal message text. Lines with a duration get a `re.fullmatch` check on `in \d+\.\d\d s`. `tests/test_main.py` asserts the new uvicorn arguments `log_config=None` and `log_level="debug"`, the `info` case, and the argparse error for `--log-level trace`.

**Daemon log test.** pytest installs its own root handlers, and `logging.basicConfig` does nothing when handlers exist. So the format and level test starts the real daemon in a subprocess: `python -m vm_herd_vm --listen 127.0.0.1:<free port> --data-dir <tmp>` with the example config. Startup runs no command, so the check image needs no `VBoxManage`. The test waits for the `Uvicorn running on` line and posts `{"jsonrpc": "2.0", "id": 1, "method": "nope"}`. Then it stops the process and reads stderr. At the default level, stderr has the config, request and response lines and the uvicorn lines, all in the daemon format. With `--log-level info`, stderr has the uvicorn access line and no line of the daemon log.

## Risks / Trade-offs

- [Each `vm_ip` poll still logs one `showvminfo` run line, one exit line and one machine line per machine.] → Three short lines per machine. The operator passes `--log-level info` when the volume hurts.
- [A `showvminfo` output without `VMState` no longer shows in the log. The error names only the machine.] → Run `VBoxManage showvminfo <name> --machinereadable` by hand.
- [Concurrent calls interleave their lines with no request tag.] → The command lines name the machine. A request tag comes when a real log is hard to read.
- [The `basicConfig` setup moves the uvicorn lines from the uvicorn format to the daemon format.] → No tool parses the uvicorn lines today.

## Migration Plan

No data and no API change. The JSON-RPC behavior stays the same. Start the daemon again after the update. A start command without `--log-level` now writes the debug log.
