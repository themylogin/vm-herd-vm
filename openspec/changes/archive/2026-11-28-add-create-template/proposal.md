# Proposal

## Why

A template is a directory in `vm.templates` with `template.yaml` and the disk files `disk<n>.vdi`. Today a person makes it by hand: stop the machine, copy each disk, write the file. The JSON-RPC API has no method that makes a template from a prepared machine.

## What Changes

- Add the JSON-RPC method `create_template` with the params `vm`, `name` and `template`.
- `vm` names a machine that the provider knows. Its state must be `poweroff` or `aborted`. Other states give `-32602`.
- `name` is the name of the new template. It follows the VM name rules. A name that `list_templates` returns gives `-32602`.
- `template` is any JSON value. The daemon writes it as YAML to `template.yaml` and does not interpret it. A later `list_templates` returns the same value.
- The VirtualBox provider copies `disk1.vdi`, `disk2.vdi` and so on from `<vm.directory>/<vm>` to `<vm.templates>/<name>`, in order, until the next number is missing.
- The provider writes `template.yaml` after the last disk. A failed call removes the template directory that the call made.
- The README documents the method.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vm-api`: add the `create_template` method, its params, its name and state rules, and its failure mapping.
- `virtualbox`: add how the provider copies the disks, writes `template.yaml` and cleans up after a failure.

## Impact

- `vm_herd_vm/api.py`: new `create_template` and its param model. The VM name check moves to a function that `create_vm` and `create_template` share.
- `vm_herd_vm/app.py`: register the method.
- `vm_herd_vm/vms.py`: `VmProvider` gets `create_template`.
- `vm_herd_vm/virtualbox.py`: new `create_template`.
- `tests/conftest.py`, `tests/test_api.py`, `tests/test_virtualbox.py`: the fake provider method and new tests.
- `README.md`: a new `create_template` section.
- No new dependency. No change to `config.yaml`.
