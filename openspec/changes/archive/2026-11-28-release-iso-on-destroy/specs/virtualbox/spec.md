# Spec Delta

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: ISO release
**Reason**: A machine keeps a read lock on its DVD image until it is unregistered, so `closemedium dvd` after the eject always fails with `locked for reading`.
**Migration**: `destroy_vm` closes the image after the unregister. See `ISO release on removal`.

## ADDED Requirements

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
