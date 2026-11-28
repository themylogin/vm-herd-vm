# virtualbox Specification

## Purpose

Defines how the VirtualBox provider realizes the VM methods with `VBoxManage`: the inventory, the machine settings, the disk layout, the start and stop rules, the removal and its path safety.

## Requirements

### Requirement: Machine inventory
The provider SHALL list machines with `VBoxManage list vms` and SHALL read each machine with `VBoxManage showvminfo <name> --machinereadable`. `state` SHALL be the `VMState` value. `mac` SHALL be `macaddress1` in lower-case colon form.

#### Scenario: One machine
- **GIVEN** `list vms` prints `"build" {uuid}` and `showvminfo build --machinereadable` prints `VMState="running"` and `macaddress1="080027A1B2C3"`
- **WHEN** the provider lists the machines
- **THEN** the result is `[{"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"}]`

### Requirement: Registration
The provider SHALL register a new machine with `VBoxManage createvm --name <name> --ostype <os_type> --register --basefolder <vm.directory>`, so its files live in `<vm.directory>/<name>`. It SHALL refuse the create with an error that names the directory when `<vm.directory>/<name>` exists.

#### Scenario: Register
- **GIVEN** `vm.directory` is `/home/themylogin/VirtualBox VMs`
- **WHEN** the provider creates `build` with `os_type` `Debian_64`
- **THEN** it runs `VBoxManage createvm --name build --ostype Debian_64 --register --basefolder "/home/themylogin/VirtualBox VMs"` first

#### Scenario: Directory exists
- **GIVEN** `/home/themylogin/VirtualBox VMs/build` exists
- **WHEN** the provider creates `build`
- **THEN** it fails with a message that contains `/home/themylogin/VirtualBox VMs/build`
- **AND** it runs no `VBoxManage` command

### Requirement: Machine settings
After the registration, the provider SHALL run `VBoxManage modifyvm <name>` with `--cpus <cpus>`, `--memory <memory>`, `--nic1 bridged`, `--bridgeadapter1 <bridge_adapter>`, `--macaddress1 <mac without colons>`, `--cableconnected1 on`, `--boot1 dvd`, `--boot2 disk`, `--boot3 none`, `--boot4 none`, `--audio-enabled off` and `--firmware efi64` for `efi` true or `bios` for `efi` false.

#### Scenario: EFI machine
- **WHEN** the provider creates a machine with `cpus` 4, `memory` 6144, `bridge_adapter` `enp3s0`, MAC `08:00:27:a1:b2:c3` and `efi` true
- **THEN** the `modifyvm` call has `--cpus 4 --memory 6144 --nic1 bridged --bridgeadapter1 enp3s0 --macaddress1 080027a1b2c3 --cableconnected1 on --boot1 dvd --boot2 disk --boot3 none --boot4 none --audio-enabled off --firmware efi64`

#### Scenario: BIOS machine
- **WHEN** the provider creates a machine with `efi` false
- **THEN** the `modifyvm` call ends with `--firmware bios`

### Requirement: Disks
The provider SHALL add a controller with `VBoxManage storagectl <name> --name SATA --add sata --controller IntelAhci --portcount <disks + 1> --bootable on`. For each index from 1 to `disks`, it SHALL create `<vm.directory>/<name>/disk<index>.vdi` with `createmedium disk --filename <vdi> --size <disk_size * 1024>` and attach it with `storageattach <name> --storagectl SATA --port <index> --device 0 --type hdd --medium <vdi>`.

#### Scenario: Three blank disks
- **GIVEN** the template `Blank` has no disk file
- **WHEN** the provider creates `build` from `Blank` with `disks` 3 and `disk_size` 16
- **THEN** it runs `storagectl` with `--portcount 4`
- **AND** it runs `createmedium` with `--size 16384` and `storageattach` for `disk1.vdi`, `disk2.vdi` and `disk3.vdi`

### Requirement: Template disk copy
When `<vm.templates>/<template>/disk<index>.vdi` exists, the provider SHALL, after `createmedium` and before `storageattach`, run `closemedium disk <vdi>`, copy the template file over `<vdi>`, and run `internalcommands sethduuid <vdi>`. The fresh UUID keeps two machines from one template apart.

#### Scenario: Template with one disk
- **GIVEN** `Ubuntu-CLI` holds `disk1.vdi` only
- **WHEN** the provider creates `build` from `Ubuntu-CLI` with `disks` 2
- **THEN** `disk1.vdi` of `build` is a copy of the template file with a new UUID
- **AND** `disk2.vdi` of `build` is a blank disk

### Requirement: Template disks
To make the template `<name>` from the machine `<vm>`, the provider SHALL create `<vm.templates>/<name>`. It SHALL copy `<vm.directory>/<vm>/disk<index>.vdi` to `<vm.templates>/<name>/disk<index>.vdi` for index 1, 2 and so on, and stop at the first index with no file. It SHALL run no `VBoxManage` command. It SHALL refuse with an error that names the directory when `<vm.templates>/<name>` exists.

#### Scenario: Two disks
- **GIVEN** `<vm.directory>/build` holds `disk1.vdi`, `disk2.vdi` and `disk4.vdi`
- **WHEN** the provider makes the template `Ubuntu-CLI` from `build`
- **THEN** `<vm.templates>/Ubuntu-CLI` holds copies of `disk1.vdi` and `disk2.vdi`
- **AND** it holds no `disk4.vdi`
- **AND** the provider runs no command

#### Scenario: Directory exists
- **GIVEN** `<vm.templates>/Blank` exists without `template.yaml`
- **WHEN** the provider makes the template `Blank`
- **THEN** it fails with a message that contains `<vm.templates>/Blank`
- **AND** `<vm.templates>/Blank` stays as it was

#### Scenario: Missing templates directory
- **GIVEN** `vm.templates` does not exist
- **WHEN** the provider makes the template `Ubuntu-CLI`
- **THEN** it creates `vm.templates` and `<vm.templates>/Ubuntu-CLI`

### Requirement: Template file
After the last disk copy, the provider SHALL write the `template` value as YAML to `<vm.templates>/<name>/template.yaml`. Parsing that file SHALL give the same value. Until the provider writes that file, `list_templates` SHALL not return `<name>`.

#### Scenario: Written last
- **WHEN** the provider makes the template `Ubuntu-CLI` with `template` `{"cpus": 2, "disks": 6}`
- **THEN** `template.yaml` appears after the disk copies
- **AND** `list_templates` returns `{"name": "Ubuntu-CLI", "template": {"cpus": 2, "disks": 6}}`

### Requirement: Template cleanup
When a step of the template creation fails after the provider created `<vm.templates>/<name>`, the provider SHALL remove that directory and then fail with the error of the step.

#### Scenario: Copy fails
- **GIVEN** the copy of `disk2.vdi` fails
- **WHEN** the provider makes the template `Ubuntu-CLI` from `build`
- **THEN** it fails with the error of the copy
- **AND** `<vm.templates>/Ubuntu-CLI` does not exist

### Requirement: Start
The provider SHALL run `VBoxManage startvm <name> --type headless` when the machine state is `poweroff`, `aborted` or `saved`. For every other state, among them `running` and `paused`, it SHALL run no start command.

#### Scenario: Saved machine
- **GIVEN** the state of `build` is `saved`
- **WHEN** the provider starts `build`
- **THEN** it runs `VBoxManage startvm build --type headless`

#### Scenario: Paused machine
- **GIVEN** the state of `build` is `paused`
- **WHEN** the provider starts `build`
- **THEN** it runs no `startvm` command

### Requirement: Stop
The provider SHALL run `VBoxManage controlvm <name> poweroff` when the machine state is not `poweroff`, `aborted` or `saved`. For those three states, it SHALL run no command.

#### Scenario: Running machine
- **GIVEN** the state of `build` is `running`
- **WHEN** the provider stops `build`
- **THEN** it runs `VBoxManage controlvm build poweroff`

#### Scenario: Stopped machine
- **GIVEN** the state of `build` is `poweroff`
- **WHEN** the provider stops `build`
- **THEN** it runs no `controlvm` command

### Requirement: Removal
For a registered machine, the provider SHALL stop it, then run `VBoxManage unregistervm <name> --delete`. When that command fails with `is locked` or `VBOX_E_INVALID_OBJECT_STATE` in its output, the provider SHALL wait 1 second and retry, up to 15 attempts. After the unregister, or for a machine VirtualBox does not know, it SHALL remove `<vm.directory>/<name>` when it exists.

#### Scenario: Lock after power off
- **GIVEN** the first `unregistervm` fails with `VBOX_E_INVALID_OBJECT_STATE` and the second succeeds
- **WHEN** the provider destroys `build`
- **THEN** it runs `unregistervm` two times, 1 second apart
- **AND** the call succeeds

#### Scenario: Other failure
- **GIVEN** `unregistervm` fails with `VBOX_E_FILE_ERROR`
- **WHEN** the provider destroys `build`
- **THEN** it fails at once with that output

### Requirement: Removal path safety
The provider SHALL remove only a directory that sits directly inside `vm.directory`. It MUST NOT remove `vm.templates`. It MUST NOT remove a path that resolves outside `vm.directory`. A refused removal SHALL fail with a message that names the path.

#### Scenario: Templates directory
- **GIVEN** `vm.templates` is `<vm.directory>/Templates`
- **WHEN** the provider destroys `Templates`
- **THEN** it refuses and fails with a message that contains `Templates`

#### Scenario: Symlink out of the directory
- **GIVEN** `<vm.directory>/build` is a symlink to `/home/themylogin`
- **WHEN** the provider destroys `build`
- **THEN** it refuses and `/home/themylogin` stays

### Requirement: Command failure
A `VBoxManage` call that exits with a non-zero code SHALL fail with a message that holds the command, the exit code, the standard output and the standard error.

#### Scenario: Failed command
- **GIVEN** `VBoxManage startvm build --type headless` exits with code 1 and prints `VBoxManage: error: The machine 'build' is already locked` to stderr
- **WHEN** the provider starts `build`
- **THEN** it fails with a message that contains `startvm build` and `already locked`
