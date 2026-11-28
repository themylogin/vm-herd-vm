# Spec Delta

## MODIFIED Requirements

### Requirement: Create VM params
The method `create_vm` SHALL take the params `name`, `template`, `os_type`, `bridge_adapter` (strings), `cpus`, `memory`, `disks`, `disk_size` (integers of at least 1), `efi` (boolean), and `iso` (string or `null`). `memory` is in MB and `disk_size` in GB. All params except `iso` SHALL be required. A missing `iso` SHALL equal `null`. A missing or wrong param SHALL answer with error code `-32602` and a message that names the param.

#### Scenario: Full params
- **WHEN** a client calls `create_vm` with `{"name": "build", "template": "Ubuntu-CLI", "os_type": "Debian_64", "cpus": 4, "memory": 6144, "disks": 6, "disk_size": 16, "bridge_adapter": "enp3s0", "efi": true}`
- **THEN** the daemon creates the machine

#### Scenario: Missing param
- **WHEN** a client calls `create_vm` without `bridge_adapter`
- **THEN** the daemon answers with error code `-32602` and a message that contains `bridge_adapter`

#### Scenario: Wrong type
- **WHEN** a client calls `create_vm` with `"cpus": "four"`
- **THEN** the daemon answers with error code `-32602` and a message that contains `cpus`

#### Scenario: Wrong ISO type
- **WHEN** a client calls `create_vm` with `"iso": 5`
- **THEN** the daemon answers with error code `-32602` and a message that contains `iso`

### Requirement: Provider failure
When a provider command fails during `create_vm`, `start_vm`, `stop_vm`, `destroy_vm` or `eject_iso`, the daemon SHALL answer with error code `-32000`. The message SHALL hold the error text of the command.

#### Scenario: Start fails
- **GIVEN** the provider start command fails with the text `VBoxManage: error: The machine is already locked`
- **WHEN** a client calls `start_vm`
- **THEN** the daemon answers with error code `-32000` and a message that contains `already locked`

#### Scenario: Eject fails
- **GIVEN** the provider eject command fails with the text `VBoxManage: error: Could not mount the media`
- **WHEN** a client calls `eject_iso`
- **THEN** the daemon answers with error code `-32000` and a message that contains `Could not mount the media`

## ADDED Requirements

### Requirement: Create VM with an ISO
When `iso` is a string, `create_vm` SHALL give the new machine a DVD drive that holds that ISO. The machine SHALL boot from the DVD while the drive holds a medium, and from the disks otherwise. When `iso` is `null`, the machine SHALL get no DVD drive.

#### Scenario: Installer ISO
- **GIVEN** `/home/themylogin/iso/TrueNAS-25.10.iso` is a file
- **WHEN** a client calls `create_vm` with `"iso": "/home/themylogin/iso/TrueNAS-25.10.iso"`
- **THEN** the result is the VM item of the new machine
- **AND** the machine has a DVD drive with that ISO

#### Scenario: No ISO
- **WHEN** a client calls `create_vm` without `iso`
- **THEN** the machine has no DVD drive

### Requirement: ISO path checks
`create_vm` SHALL answer with error code `-32602` before any machine work when `iso` is a relative path or does not name a file. The message SHALL contain the path.

#### Scenario: Relative path
- **WHEN** a client calls `create_vm` with `"iso": "TrueNAS-25.10.iso"`
- **THEN** the daemon answers with error code `-32602` and a message that contains `TrueNAS-25.10.iso`
- **AND** the provider registers nothing

#### Scenario: Missing file
- **GIVEN** `/home/themylogin/iso/nope.iso` does not exist
- **WHEN** a client calls `create_vm` with `"iso": "/home/themylogin/iso/nope.iso"`
- **THEN** the daemon answers with error code `-32602` and a message that contains `/home/themylogin/iso/nope.iso`
- **AND** the provider registers nothing

### Requirement: Eject ISO
The method `eject_iso` with param `name` SHALL empty the DVD drive of the machine and release the ISO in the provider. It SHALL work for a running and for a stopped machine. It SHALL return `null`. It SHALL do nothing when the drive is empty or the machine has no DVD drive. An unknown `name` SHALL answer with error code `-32602` and a message that contains the name.

#### Scenario: Running machine
- **GIVEN** the machine `build` runs and its DVD drive holds an ISO
- **WHEN** a client calls `eject_iso` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the machine keeps running with an empty DVD drive
- **AND** its next boot starts from the disks

#### Scenario: Empty drive
- **GIVEN** the DVD drive of `build` is empty
- **WHEN** a client calls `eject_iso` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider sends no command that changes the machine

#### Scenario: Unknown machine
- **WHEN** a client calls `eject_iso` with `{"name": "nope"}`
- **THEN** the daemon answers with error code `-32602` and a message that contains `nope`
