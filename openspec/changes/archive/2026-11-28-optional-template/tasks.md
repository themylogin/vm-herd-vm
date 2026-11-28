# Tasks

## 1. API

- [x] 1.1 Change `CreateVmParams.template` to `str | None = None` in `vm_herd_vm/api.py`, and run the `list_templates` check only for a string; change the `template` argument of `VmProvider.create_vm` in `vm_herd_vm/vms.py` and of `FakeVms.create_vm` in `tests/conftest.py` to `str | None`; verify `mypy` passes
- [x] 1.2 Add API tests; verify `tests/test_api.py` asserts that `create_vm` without `template` and with `list_templates` empty returns the VM item and records `None` as the template in `vms.calls`, and that `"template": 5` gives `-32602` with a message that contains `template`

## 2. Provider

- [x] 2.1 Skip the source lookup in the disk loop of `VirtualBox.create_vm` for `template is None` and log `no template; <vdi> stays blank`; verify `tests/test_virtualbox.py` asserts the blank-disk command list for `disks` 3 with `template` `None`, and three `no template; <vdi> stays blank` lines
- [x] 2.2 Update the `create_vm` section of `README.md`: drop `template` from the required params, state that `null` is the default and gives blank disks, and keep the copy rule for a string; verify the README example still matches `CreateVmParams`

## 3. Integration check

- [x] 3.1 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass

## Workflow follow-up

- Archive `add-iso` before this change, as the design describes.
