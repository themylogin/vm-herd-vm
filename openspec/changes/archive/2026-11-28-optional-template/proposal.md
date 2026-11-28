# Proposal

## Why

A machine that installs from an ISO starts with blank disks and needs no template. Today `create_vm` requires `template`, so a client must keep an empty template directory with a `template.yaml` only to get blank disks.

## What Changes

- The `create_vm` param `template` becomes a string or `null`. A missing `template` equals `null`.
- With `template` `null`, `create_vm` skips the template check, and every disk starts blank.
- A string `template` works as today: it must be a name that `list_templates` returns.
- The README documents the default.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vm-api`: `create_vm` params and the create rule for a `null` template.
- `virtualbox`: the template disk copy does not run for a `null` template.

## Impact

- `vm_herd_vm/api.py`: `CreateVmParams.template` and the template check in `create_vm`.
- `vm_herd_vm/vms.py`: the `template` argument of `VmProvider.create_vm` becomes `str | None`.
- `vm_herd_vm/virtualbox.py`: the disk loop skips the template lookup for `None`.
- `tests/conftest.py`, `tests/test_api.py`, `tests/test_virtualbox.py`: the fake signature and new tests.
- `README.md`: the `create_vm` section.
- Clients that send `template` see no change. The vm-herd client still sends a string.
