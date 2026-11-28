# Proposal

## Why

`eject_iso` always fails on the workstation with `Medium ... is locked for reading by another task`. A machine keeps a read lock on its DVD image for as long as it exists, even after the drive is empty. So `closemedium dvd` can succeed only after `unregistervm`. The old vm-herd code closed the ISO at that point for the same reason.

## What Changes

- `eject_iso` only empties the DVD drive. It runs no `closemedium`.
- `destroy_vm` closes every DVD image of the machine after the unregister. It reads the images before the unregister, because the eject leaves no ISO in `showvminfo`.
- A close that fails because another machine still holds the ISO does not fail `destroy_vm`.
- `create_template` does not change. It keeps the machine, so the lock stays and a close cannot succeed there.
- The README describes the new close point.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vm-api`: `eject_iso` no longer releases the ISO; `destroy_vm` releases the ISOs of the machine.
- `virtualbox`: remove the release after the eject; add the image read before the unregister and the release after it.

## Impact

- `vm_herd_vm/virtualbox.py`: `eject_iso` loses the `closemedium` step; `destroy_vm` reads the machine config file and closes its DVD images.
- `tests/test_virtualbox.py`: the eject tests drop the close; new destroy tests.
- `README.md`: the `eject_iso` section and the `destroy_vm` bullet.
- No API change. No new dependency: the config file is XML, and the standard library reads it.
