# Tasks

## 1. Provider

- [x] 1.1 Add `create_template(vm, name, template)` to `VmProvider` in `vm_herd_vm/vms.py` and to `FakeVms` in `tests/conftest.py` as the design describes; verify `mypy` passes
- [x] 1.2 Write `VirtualBox.create_template` in `vm_herd_vm/virtualbox.py`: the `Directory exists` refusal, `mkdir(parents=True)`, the disk copy loop, `template.yaml` by `yaml.safe_dump` last, and the cleanup on `BaseException`, with the design log lines; verify `tests/test_virtualbox.py` asserts copies of `disk1.vdi` and `disk2.vdi` and no `disk4.vdi`, no recorded command, the `copy`, `copied`, `no ... disks copied` and `write` lines, and that `list_templates` then returns `{"name": "Ubuntu-CLI", "template": {"cpus": 2, "disks": 6}}`
- [x] 1.3 Add provider tests for the edge cases; verify `tests/test_virtualbox.py` asserts the `Directory <vm.templates>/Blank exists` refusal with `Blank` unchanged, a created `vm.templates` when it was missing, and no `Ubuntu-CLI` directory plus the original error and the `remove` line when `shutil.copyfile` is patched to fail on `disk2.vdi`

## 2. API

- [x] 2.1 Move the VM name check of `api.create_vm` into `invalid_name` in `vm_herd_vm/api.py`; verify the existing `test_create_vm_with_a_bad_name` cases still pass
- [x] 2.2 Add `CreateTemplateParams` and `api.create_template` with the check order of the design, and register `create_template` in `vm_herd_vm/app.py`; verify `tests/test_api.py` asserts `null` and the later `list_templates` item for a `poweroff` and an `aborted` machine, `-32602` naming `template` and `vm` for a missing and a wrong param, `-32602` with `nope`, `running` and `Ubuntu-CLI` for an unknown machine, a running machine and a listed template, `-32602` for `a/b`, and no `create_template` call in `vms.calls` for each refusal
- [x] 2.3 Add the failure case; verify `tests/test_api.py` asserts `(-32000, "copy of disk2.vdi failed")` for a failing fake provider and no `Ubuntu-CLI` in a later `list_templates`
- [x] 2.4 Add a `create_template` section to `README.md` after `create_vm`, with a `curl` example, the `null` result, the params, the state rule, the disk copy rule, the write of `template.yaml` and the cleanup; also add "or the machine is not powered off" to the `-32602` row of the error table; verify the example params match `CreateTemplateParams`

## 3. Integration check

- [x] 3.1 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass
