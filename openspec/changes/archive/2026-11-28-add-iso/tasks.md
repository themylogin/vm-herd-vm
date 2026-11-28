# Tasks

## 1. ISO on create

- [x] 1.1 Add `iso: Path | None = None` to `VmSettings` in `vm_herd_vm/vms.py`; verify `mypy` passes and the existing `create_vm` tests still pass
- [x] 1.2 In `api.create_vm`, after the name rule, answer `-32602` with `ISO path {iso} is not absolute` and `No ISO file {iso}`; verify `tests/test_api.py` asserts both messages for `TrueNAS-25.10.iso` and a missing `/tmp/.../nope.iso`, `-32602` naming `iso` for `"iso": 5`, and no `create_vm` call in `vms.calls` for each refusal
- [x] 1.3 Add an API test with `iso` set to a file in `tmp_path`; verify the `create_vm` entry in `vms.calls` holds that path in the settings dump, and the existing test without `iso` holds `"iso": None`
- [x] 1.4 In `VirtualBox.create_vm`, run the `dvddrive` attach on port `disks + 1` after the last disk when `settings.iso` is set; verify `tests/test_virtualbox.py` asserts the full command list for `disks` 3 with `/home/themylogin/iso/TrueNAS-25.10.iso` ending in `--port 4 --device 0 --type dvddrive --medium /home/themylogin/iso/TrueNAS-25.10.iso`, and no `dvddrive` command without `iso`
- [x] 1.5 Document `iso` in the `create_vm` section of `README.md`: optional absolute path, the DVD drive on the port after the disks, the boot order, and the two `-32602` checks; change "All params are required" to name `iso` as the exception; add "or the ISO file is missing" to the `-32602` row; verify the README example still matches `CreateVmParams`

## 2. Lock retry

- [x] 2.1 Move the retry loop of `VirtualBox.unregister` to `retry_locked(name: str, *args: str) -> None` and call it from `unregister`; verify the existing `Lock after power off` and `Other failure` tests in `tests/test_virtualbox.py` pass unchanged

## 3. Eject

- [x] 3.1 Add `eject_iso(name)` to `VmProvider` in `vm_herd_vm/vms.py` and to `FakeVms` in `tests/conftest.py` as the design describes; verify `mypy` passes
- [x] 3.2 Write `VirtualBox.eject_iso`: the `showvminfo` read, the `SATA-IsEjected-<port>-0` lookup, the eject through `retry_locked`, and `closemedium dvd <medium>` with the `VBOX_E_OBJECT_IN_USE` rule, with the design log lines; verify `tests/test_virtualbox.py` asserts the `storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive --medium emptydrive --forceunmount` and `closemedium dvd /home/themylogin/iso/TrueNAS-25.10.iso` commands in that order
- [x] 3.3 Add provider tests for the edge cases; verify `tests/test_virtualbox.py` asserts only the `showvminfo` command for `"SATA-4-0"="emptydrive"` and for a machine with disks only, two eject commands after one `VBOX_E_INVALID_OBJECT_STATE` failure, success when `closemedium` fails with `VBOX_E_OBJECT_IN_USE`, and the original error when it fails with `VBOX_E_FILE_ERROR`
- [x] 3.4 Add `api.eject_iso` on `vm_action` and register `eject_iso` in `vm_herd_vm/app.py`; verify `tests/test_api.py` asserts `null` with `("eject_iso", "build")` in `vms.calls`, `-32602` with `nope` for an unknown machine, and `-32000` with `Could not mount the media` for a failing fake provider
- [x] 3.5 Add an `eject_iso` section to `README.md` after `start_vm, stop_vm, destroy_vm`, with a `curl` example, the `null` result, the hot eject, the close of the ISO, the no-op for an empty drive, and the vm-herd use after the installer reboot; verify the example params match `NameParams`

## 4. Integration check

- [ ] 4.1 Ask the user to run this on the workstation and report the output: `create_vm` with `disks` 1 and a real ISO, `VBoxManage showvminfo <name> --machinereadable | grep SATA`, `start_vm`, `eject_iso`, the same `grep` again, and `VBoxManage list dvds`; verify the output has `"SATA-IsEjected-2-0"`, then `"SATA-2-0"="emptydrive"`, and no entry for the ISO in `list dvds`
- [x] 4.2 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass
