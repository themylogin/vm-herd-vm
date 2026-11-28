# Tasks

## 1. Eject without a close

- [x] 1.1 Remove the `closemedium` step and its `VBOX_E_OBJECT_IN_USE` rule from `VirtualBox.eject_iso` in `vm_herd_vm/virtualbox.py`; verify `tests/test_virtualbox.py` asserts the eject command list ends with the `storageattach ... --medium emptydrive --forceunmount` command, and that the two close tests are removed

## 2. Release on destroy

- [x] 2.1 Add `VirtualBox.dvd_images(name)` as the design describes; verify `tests/test_virtualbox.py` asserts `["{3f2a-iso}"]` for a config file with one `Image` under `MediaRegistry/DVDImages` in the `http://www.virtualbox.org/` namespace, `[]` for a file without `DVDImages`, and the `no config file` error for `showvminfo` output without `CfgFile`
- [x] 2.2 Change `VirtualBox.destroy_vm` to the destroy order of the design; update the existing destroy tests with `CfgFile` and a config file without `DVDImages`; verify `tests/test_virtualbox.py` asserts `closemedium dvd {3f2a-iso}` as the last command after `unregistervm`, success with no directory left when the close fails with `is locked for reading by another task`, and the `VBOX_E_FILE_ERROR` error with no directory left for another failure
- [x] 2.3 Update `README.md`: in the `eject_iso` section, replace the close sentences with "The ISO stays known to VirtualBox until `destroy_vm`"; in the `destroy_vm` bullet, add that it closes the DVD images of the machine after the unregister and leaves an ISO that another machine holds; verify no README line says that `eject_iso` closes the ISO

## 3. Integration check

- [x] 3.1 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass

## 4. Workstation check

- [x] 4.1 Ask the user to run this on the workstation and report the output: `create_vm` with a real ISO, `start_vm`, `eject_iso`, `grep -A2 DVDImages "<CfgFile of the machine>"`, `destroy_vm`, and `VBoxManage list dvds`; verify `eject_iso` and `destroy_vm` return `null`, the `grep` shows the ISO `Image` after the eject, and `list dvds` has no entry for the ISO
