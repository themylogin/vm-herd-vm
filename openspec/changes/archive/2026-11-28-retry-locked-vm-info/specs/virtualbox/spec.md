# Spec Delta

## ADDED Requirements

### Requirement: Machine read lock
When `VBoxManage showvminfo <name> --machinereadable` fails with `is locked` or `VBOX_E_INVALID_OBJECT_STATE` in its output, the provider SHALL wait 1 second and retry, up to 15 attempts. This SHALL hold for every read of the machine state and MAC, so for `list_vms`, `start_vm`, `stop_vm` and `destroy_vm`. Every other failure SHALL fail the call at once.

#### Scenario: Machine changes state during the list
- **GIVEN** `list vms` prints `"build" {u2}` and `"web" {u1}`
- **AND** the first `showvminfo build --machinereadable` fails with `VBOX_E_INVALID_OBJECT_STATE` and the second prints `VMState="running"`
- **WHEN** the provider lists the machines
- **THEN** it runs `showvminfo build --machinereadable` two times, 1 second apart
- **AND** the result has the item of `build` with state `running` and the item of `web`

#### Scenario: Lock outlasts the retries
- **GIVEN** every `showvminfo build --machinereadable` fails with `VBOX_E_INVALID_OBJECT_STATE`
- **WHEN** the provider lists the machines
- **THEN** it runs `showvminfo build --machinereadable` 15 times
- **AND** it fails with the output of the last attempt

#### Scenario: Other read failure
- **GIVEN** `showvminfo build --machinereadable` fails with `VBOX_E_OBJECT_NOT_FOUND`
- **WHEN** the provider lists the machines
- **THEN** it runs `showvminfo build --machinereadable` one time
- **AND** it fails at once with that output

#### Scenario: Start during a lock
- **GIVEN** the first `showvminfo build --machinereadable` fails with `is locked` and the second prints `VMState="poweroff"`
- **WHEN** the provider starts `build`
- **THEN** it runs `VBoxManage startvm build --type headless`
