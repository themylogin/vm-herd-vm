# Tasks

## 1. Lock retry on the machine read

- [x] 1.1 Change `VirtualBox.retry_locked` in `vm_herd_vm/virtualbox.py` to take `log_stdout` and return the output, as the design describes; verify the existing `unregistervm` and eject lock tests in `tests/test_virtualbox.py` still pass unchanged
- [x] 1.2 Make `VirtualBox.vm` read `showvminfo` through `retry_locked` with `log_stdout=False`; verify new tests in `tests/test_virtualbox.py` assert: `list_vms` with a first `VBOX_E_INVALID_OBJECT_STATE` read of `build` returns both items, runs that read two times, sleeps `[1]` and logs `build is locked; attempt 2 of 15 in 1 s`; a read that is always locked runs 15 times and raises; a `VBOX_E_OBJECT_NOT_FOUND` read runs one time and raises; `start_vm` after one `is locked` read runs `VBoxManage startvm build --type headless`; the read stays in `run.unlogged_stdout`
- [x] 1.3 Update `README.md`: in the `list_vms` section, add "When VirtualBox holds the lock of a machine, the daemon retries its read up to 15 times, 1 s apart."; verify the sentence is in the `list_vms` section

## 2. Integration check

- [x] 2.1 Run `docker compose --profile check run --rm --build check` and verify ruff, ruff format, mypy and pytest all pass

## 3. Workstation check

- [ ] 3.1 Ask the user to call `list_vms` on the workstation while a machine starts or stops, and to report the result and the debug log; verify the call returns the list, and the log shows the `is locked; attempt` line when the read hit the lock
