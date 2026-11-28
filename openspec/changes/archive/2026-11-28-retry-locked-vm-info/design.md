# Design

## Context

See proposal.md - Why.

- `VirtualBox.vm(name)` runs `showvminfo <name> --machinereadable` with `log_stdout=False` and parses `VMState` and `macaddress1`. `list_vms`, `start_vm` and `stop_vm` call it. `destroy_vm` calls it through `stop_vm`.
- `VirtualBox.retry_locked(name, *args)` runs `vboxmanage(*args)` 14 times on `is locked` or `VBOX_E_INVALID_OBJECT_STATE`, with `asyncio.sleep(1)` and the log line `<name> is locked; attempt <n> of 15 in 1 s` between attempts. The 15th attempt raises any error. It returns `None` and always logs stdout.
- The old vm-herd code treated an error as a lock when its text held `is locked` or `VBOX_E_INVALID_OBJECT_STATE`. `retry_locked` matches the same two markers.

## Goals / Non-Goals

**Goals:**
- One locked machine no longer fails `list_vms`, `start_vm` or `stop_vm`.

**Non-Goals:**
- A retry for the `showvminfo` reads in `eject_iso` and `dvd_images`. The request names `list_vms` only.
- A list that skips or marks a machine whose lock outlasts the retries. The call fails as today.
- Parallel reads in `list_vms`.

## Decisions

**Reuse `retry_locked`.** `retry_locked` gets the keyword `log_stdout: bool = True`, runs `self.run(["VBoxManage", *args], log_stdout=log_stdout)`, and returns the output as `str`. `vm` calls `await self.retry_locked(name, "showvminfo", name, "--machinereadable", log_stdout=False)`. `unregister` and `eject_iso` keep their calls and ignore the result.
- Alternative: a second retry loop in `vm`. Rejected: it copies the markers, the count and the log line.
- Alternative: retry in `list_vms` only. Rejected: `start_vm` and `stop_vm` read the state the same way and hit the same lock. One retry point in `vm` covers them all.

**Same markers.** The read retries on `is locked` and `VBOX_E_INVALID_OBJECT_STATE`, the markers of the old code and of `retry_locked`. A machine that disappears between `list vms` and `showvminfo` (`VBOX_E_OBJECT_NOT_FOUND`) still fails the call.

## Risks / Trade-offs

- [`list_vms` waits up to 14 s per locked machine, one machine after the other] → Locks last a few seconds. vm-herd already treats a slow or failed refresh as a refresh failure.
- [`start_vm` and `stop_vm` now wait instead of failing] → This matches `destroy_vm`, which waits on `unregistervm`.
