# Proposal

## Why

`list_vms` fails while one machine starts, stops or reboots. VirtualBox holds the machine lock for a short time, and `showvminfo` for that machine fails. One locked machine then fails the whole list. `unregistervm` and the ISO eject already wait such a lock out with `retry_locked`.

## What Changes

- The read of one machine (`showvminfo <name> --machinereadable`) goes through the lock retry: 15 attempts, 1 s apart, on `is locked` or `VBOX_E_INVALID_OBJECT_STATE`.
- `list_vms` gets this retry for each machine. So do the state reads of `start_vm`, `stop_vm` and `destroy_vm`, because they use the same read.
- Every other `showvminfo` failure still fails the call at once.
- The README `list_vms` section names the retry.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `virtualbox`: the machine inventory read retries on a lock.

## Impact

- `vm_herd_vm/virtualbox.py`: `retry_locked` returns the command output and takes `log_stdout`; `vm` uses it.
- `tests/test_virtualbox.py`: new tests for a locked read and for another read failure.
- `README.md`: the `list_vms` section.
- No API change. No new dependency.
