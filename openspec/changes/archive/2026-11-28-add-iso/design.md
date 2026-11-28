# Design

## Context

See proposal.md - Why.

- `VirtualBox.create_vm` already sets `--boot1 dvd --boot2 disk` and makes the SATA controller with `--portcount <disks + 1>`. The disks use ports 1 to `disks`. Port `disks + 1` is above the port count; the old vm-herd code attached its ISO there, and `VBoxManage storageattach` raises the SATA port count to fit.
- `CreateVmParams` extends `VmSettings`, and `api.create_vm` passes the params model to the provider as `settings`.
- `VirtualBox.vm` parses `showvminfo --machinereadable` with `^(\w+)="(.*)"$`. Storage keys have the form `"SATA-4-0"="..."` with a quoted key, so that pattern does not match them.
- `VirtualBox.unregister` holds the only lock retry: 15 attempts, 1 second apart, on `is locked` or `VBOX_E_INVALID_OBJECT_STATE`.
- vm-herd calls `eject_iso` right after it sends `reboot` to the installer. The machine is then `running` and VirtualBox can hold a lock for a short time.

## Goals / Non-Goals

**Goals:**
- vm-herd can install from an ISO and boot the installed system with two calls: `create_vm` with `iso`, and `eject_iso` after the installer reboots.

**Non-Goals:**
- A method that inserts an ISO into an existing machine.
- `destroy_vm` closes an ISO that a machine still holds. A machine destroyed before its eject leaves the ISO in the VirtualBox media list until VBoxSVC restarts. The ISO file stays.
- An ISO directory in `config.yaml`. `iso` is any absolute path on the workstation.

## Decisions

**`iso` lives in `VmSettings`.** `VmSettings` gets `iso: Path | None = None`. The provider reads `settings.iso` and the `VmProvider.create_vm` signature stays. `CreateVmParams` inherits the field, so `iso` is optional in the API and `null` equals a missing param.
- Alternative: a separate `iso` argument of `VmProvider.create_vm`. Rejected: every other machine setting already travels in `VmSettings`.

**Path checks in `api.create_vm`.** After the name rule and before the template check, `create_vm` answers `-32602` with `ISO path {iso} is not absolute` for a relative path and `No ISO file {iso}` when `iso.is_file()` is false. The daemon and the ISO are on the same workstation, so the check sees the file that VirtualBox reads. Without it, `storageattach` fails after the registration and leaves a machine for `destroy_vm`.
- Alternative: a pydantic validator. Rejected: the other "unknown or taken" checks of `create_vm` give their own messages in `api.py`, and a validator message names the field but not the rule.

**DVD port `disks + 1`, port count unchanged.** The provider attaches the ISO with `storageattach --port <disks + 1> --type dvddrive` after the last disk. `--portcount` stays `disks + 1`, as in the old code, so the existing `storagectl` tests do not change.

**Eject finds the drive in `showvminfo`.** `VirtualBox.eject_iso(name)` reads `showvminfo <name> --machinereadable` with `log_stdout=False` and matches `^"SATA-IsEjected-(\d+)-0"=` for the port, then `^"SATA-<port>-0"="(.*)"$` for the medium. No match, or the medium `emptydrive`, logs `<name> has no ISO; no eject` and returns. The provider runs no state check: `storageattach` with `--forceunmount` works on a running and on a stopped machine.
- Alternative: compute the port from the disk count. Rejected: the daemon keeps no state, and `storagecontrollerportcount0` grows with the DVD attach, so the count does not tell if a drive exists.

**Shared lock retry.** The retry of `unregister` moves to `VirtualBox.retry_locked(name: str, *args: str) -> None`. `unregister` and the eject `storageattach` call it. It keeps the debug line `<name> is locked; attempt <n> of 15 in 1 s`. `closemedium` does not retry, because it runs after the drive is empty.

**Close right after the eject.** `eject_iso` runs `closemedium dvd <medium>` with the path it read before the eject. A `CommandError` with `VBOX_E_OBJECT_IN_USE` logs `<medium> is in use; not closed` and the call succeeds: an ISO that several machines share stays open until the last one ejects it. Every other failure raises and gives `-32000`.
- Alternative: close the ISO in `destroy_vm`. Rejected by the user: after the eject, `showvminfo` no longer names the ISO, and the daemon keeps no state.

**API method.** `api.eject_iso` uses `vm_action`, the same as `start_vm` and `stop_vm`, so an unknown name gives `-32602`. `app.py` registers it after `destroy_vm`. `VmProvider` gets `async def eject_iso(self, name: str) -> None`. `FakeVms.eject_iso` appends `("eject_iso", name)` to `calls` and calls `fail()`.

## Risks / Trade-offs

- [The `SATA-IsEjected-<port>-0` key name and the `emptydrive` value are from the VirtualBox source, not from a run here. No `VBoxManage` exists on this host] → Task 4.1 checks them on the workstation, and checks that `storageattach --port <disks + 1>` raises the port count.
- [The user's notes on the old code say that an empty drive keeps a read lock on the ISO until the machine is unregistered. Then `closemedium` right after the eject can fail] → Task 4.1 runs the eject on a real machine. If `closemedium` fails with `VBOX_E_OBJECT_IN_USE`, the call still succeeds, so the install flow does not break. The ISO then stays in `VBoxManage list dvds`, and the result goes back to the user.
- [The `VBOX_E_OBJECT_IN_USE` rule also hides a lock that the ejected machine itself holds] → Same check as above. The debug line names the medium.
- [`--forceunmount` on a running machine ejects a medium the guest still reads] → vm-herd ejects only after the installer sends `reboot`, so the installer no longer needs the ISO.
