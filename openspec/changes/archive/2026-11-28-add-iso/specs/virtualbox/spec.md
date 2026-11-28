# Spec Delta

## ADDED Requirements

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
For a DVD drive with a medium, the provider SHALL run `VBoxManage storageattach <name> --storagectl SATA --port <port> --device 0 --type dvddrive --medium emptydrive --forceunmount`. When the command fails with `is locked` or `VBOX_E_INVALID_OBJECT_STATE` in its output, the provider SHALL wait 1 second and retry, up to 15 attempts. For an empty drive, it SHALL run no command.

#### Scenario: Running machine
- **GIVEN** the DVD drive of `build` is port 4 with `/home/themylogin/iso/TrueNAS-25.10.iso`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs `VBoxManage storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive --medium emptydrive --forceunmount`

#### Scenario: Lock during reboot
- **GIVEN** the first eject `storageattach` fails with `VBOX_E_INVALID_OBJECT_STATE` and the second succeeds
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs the eject `storageattach` two times, 1 second apart
- **AND** the call succeeds

#### Scenario: Empty drive
- **GIVEN** `showvminfo build --machinereadable` prints `"SATA-4-0"="emptydrive"` and `"SATA-IsEjected-4-0"="off"`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** it runs no `storageattach` and no `closemedium` command

### Requirement: ISO release
After a successful eject, the provider SHALL run `VBoxManage closemedium dvd <medium>` with the medium it read before the eject. When that command fails with `VBOX_E_OBJECT_IN_USE` in its output, the call SHALL succeed, because another machine still holds the ISO. Every other failure SHALL fail the call.

#### Scenario: Release
- **GIVEN** the DVD drive of `build` held `/home/themylogin/iso/TrueNAS-25.10.iso`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** right after the eject it runs `VBoxManage closemedium dvd /home/themylogin/iso/TrueNAS-25.10.iso`

#### Scenario: ISO shared with another machine
- **GIVEN** `closemedium dvd` fails with `VBOX_E_OBJECT_IN_USE`
- **WHEN** the provider ejects the ISO of `build`
- **THEN** the call succeeds
