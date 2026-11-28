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
When `<vm.templates>/<template>/disk<index>.vdi` exists, the provider SHALL, after `createmedium` and before `storageattach`, run `closemedium disk <vdi>`, copy the template file over `<vdi>`, and run `internalcommands sethduuid <vdi>`. The fresh UUID keeps two machines from one template apart. With `template` `null`, the provider SHALL read no file in `vm.templates`, and every disk SHALL stay blank.

#### Scenario: Template with one disk
- **GIVEN** `Ubuntu-CLI` holds `disk1.vdi` only
- **WHEN** the provider creates `build` from `Ubuntu-CLI` with `disks` 2
- **THEN** `disk1.vdi` of `build` is a copy of the template file with a new UUID
- **AND** `disk2.vdi` of `build` is a blank disk

#### Scenario: No template
- **WHEN** the provider creates `build` with `template` `null` and `disks` 3
- **THEN** it runs `createmedium` and `storageattach` for `disk1.vdi`, `disk2.vdi` and `disk3.vdi`
- **AND** it runs no `closemedium disk` and no `sethduuid` command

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

### Requirement: ISO attach
When `iso` is set, the provider SHALL run `VBoxManage storageattach <name> --storagectl SATA --port <disks + 1> --device 0 --type dvddrive --medium <iso>` after the last disk attach. When `iso` is `null`, it SHALL run no `dvddrive` attach. The controller port count SHALL stay `disks + 1`.

#### Scenario: Three disks and an ISO
- **GIVEN** the template `Blank` has no disk file
- **WHEN** the provider creates `build` from `Blank` with `disks` 3 and `iso` `/home/themylogin/iso/TrueNAS-25.10.iso`
- **THEN** it runs `storagectl` with `--portcount 4`
- **AND** its last command is `VBoxManage storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive --medium /home/themylogin/iso/TrueNAS-25.10.iso`

#### Scenario: No ISO
- **WHEN** the provider creates `build` with `iso` `null`
- **THEN** its last command is the `storageattach` of the last disk

### Requirement: DVD drive lookup
The provider SHALL read the DVD drive from `VBoxManage showvminfo <name> --machinereadable`. The drive SHALL be the SATA port `<port>` with a `SATA-IsEjected-<port>-0` key. Its medium SHALL be the value of `SATA-<port>-0`. The value `emptydrive` SHALL mean an empty drive.

#### Scenario: Drive with an ISO
- **GIVEN** `showvminfo build --machinereadable` prints `"SATA-4-0"="/home/themylogin/iso/TrueNAS-25.10.iso"` and `"SATA-IsEjected-4-0"="off"`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it treats port 4 as the DVD drive with the medium `/home/themylogin/iso/TrueNAS-25.10.iso`

#### Scenario: Disks only
- **GIVEN** `showvminfo build --machinereadable` prints `"SATA-1-0"` and no `SATA-IsEjected-` key
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs no `storageattach` and no `closemedium` command

### Requirement: ISO eject
For a DVD drive with a medium, the provider SHALL run `VBoxManage storageattach <name> --storagectl SATA --port <port> --device 0 --type dvddrive --medium emptydrive --forceunmount`. When the command fails with `is locked` or `VBOX_E_INVALID_OBJECT_STATE` in its output, the provider SHALL wait 1 second and retry, up to 15 attempts. For an empty drive, it SHALL run no command. The eject SHALL run no `closemedium` command.

#### Scenario: Running machine
- **GIVEN** the DVD drive of `build` is port 4 with `/home/themylogin/iso/TrueNAS-25.10.iso`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs `VBoxManage storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive --medium emptydrive --forceunmount`
- **AND** it runs no `closemedium` command

#### Scenario: Lock during reboot
- **GIVEN** the first eject `storageattach` fails with `VBOX_E_INVALID_OBJECT_STATE` and the second succeeds
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs the eject `storageattach` two times, 1 second apart
- **AND** the call succeeds

#### Scenario: Empty drive
- **GIVEN** `showvminfo build --machinereadable` prints `"SATA-4-0"="emptydrive"` and `"SATA-IsEjected-4-0"="off"`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs no `storageattach` and no `closemedium` command

### Requirement: DVD images of a machine
Before the unregister, the provider SHALL read the `CfgFile` value of `showvminfo <name> --machinereadable` and parse that file as XML. The DVD images of the machine SHALL be the `uuid` attributes of the `Image` elements under `MediaRegistry/DVDImages`. A missing `DVDImages` element SHALL give no images.

#### Scenario: One ISO
- **GIVEN** the config file of `build` has `<DVDImages><Image uuid="{3f2a-iso}" location="/home/themylogin/iso/TrueNAS-25.10.iso"/></DVDImages>` in its `MediaRegistry`
- **WHEN** the provider destroys `build`
- **THEN** it reads the image `{3f2a-iso}` before it runs `unregistervm`

#### Scenario: No DVD
- **GIVEN** the config file of `build` has no `DVDImages` element
- **WHEN** the provider destroys `build`
- **THEN** it runs no `closemedium` command

### Requirement: ISO release on removal
After `unregistervm` succeeds and the machine directory is removed, the provider SHALL run `VBoxManage closemedium dvd <uuid>` for each DVD image it read. When that command fails with `VBOX_E_OBJECT_IN_USE` or `is locked for reading` in its output, the provider SHALL go on, because another machine still holds the ISO. Every other failure SHALL fail the call.

#### Scenario: Release
- **GIVEN** the provider read the image `{3f2a-iso}` for `build`
- **WHEN** the provider destroys `build`
- **THEN** its last command is `VBoxManage closemedium dvd {3f2a-iso}`
- **AND** it runs that command after `unregistervm`

#### Scenario: ISO shared with another machine
- **GIVEN** `closemedium dvd {3f2a-iso}` fails with `is locked for reading by another task`
- **WHEN** the provider destroys `build`
- **THEN** the call succeeds
- **AND** `<vm.directory>/build` does not exist

#### Scenario: Other close failure
- **GIVEN** `closemedium dvd {3f2a-iso}` fails with `VBOX_E_FILE_ERROR`
- **WHEN** the provider destroys `build`
- **THEN** it fails with that output
- **AND** `<vm.directory>/build` does not exist
