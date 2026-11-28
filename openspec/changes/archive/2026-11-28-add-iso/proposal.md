# Proposal

## Why

vm-herd installs TrueNAS from an installer ISO, and `create_vm` cannot attach one. The boot order is already `dvd` first, so the installed system also needs a way to drop the ISO. Otherwise the next reboot starts the installer again.

## What Changes

- `create_vm` takes the optional param `iso`, an absolute path to an ISO file on the workstation. Without `iso`, the call works as today.
- A relative `iso` or a path that is not a file gives `-32602` before any machine work.
- The VirtualBox provider attaches the ISO as a DVD drive on SATA port `disks + 1`, after the disks.
- Add the JSON-RPC method `eject_iso` with the param `name`. It works on a running or a stopped machine.
- `eject_iso` leaves an empty DVD drive and then closes the ISO in VirtualBox. A machine with an empty drive or no drive gets no command.
- The README documents `iso` and `eject_iso`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vm-api`: `create_vm` gets the `iso` param and its checks; add the `eject_iso` method; the provider failure rule covers `eject_iso`.
- `virtualbox`: add how the provider attaches the ISO and how it ejects and closes it.

## Impact

- `vm_herd_vm/vms.py`: `VmSettings` gets `iso`; `VmProvider` gets `eject_iso`.
- `vm_herd_vm/api.py`: the `iso` checks in `create_vm` and the new `eject_iso`.
- `vm_herd_vm/app.py`: register `eject_iso`.
- `vm_herd_vm/virtualbox.py`: the DVD attach in `create_vm`, the new `eject_iso`, and a lock retry that `unregister` and `eject_iso` share.
- `tests/conftest.py`, `tests/test_api.py`, `tests/test_virtualbox.py`: the fake provider method and new tests.
- `README.md`: the `iso` param and an `eject_iso` section.
- No new dependency. No change to `config.yaml`. Clients that send no `iso` see no change.
