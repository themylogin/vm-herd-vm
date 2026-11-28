# vm-api Specification

## Purpose

Defines the JSON-RPC methods that list templates and list, create, start, stop and destroy VMs. The behavior holds for every VM provider.

## Requirements

### Requirement: VM item
A VM item SHALL have `name`, `state` and `mac`. `state` SHALL be the state word of the provider. `mac` SHALL be the MAC of the first network adapter in lower-case colon form, or `null` when the machine has none.

#### Scenario: Running VM
- **GIVEN** the provider knows the machine `build` with the state `running` and the MAC `08:00:27:a1:b2:c3`
- **WHEN** a client calls `list_vms`
- **THEN** the result contains `{"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"}`

### Requirement: List templates
The method `list_templates` SHALL take no params and SHALL return one item per directory in `vm.templates` that holds a file `template.yaml`, sorted by name. Each item SHALL have `name`, the directory name, and `template`, the parsed content of that file. A directory without `template.yaml` and a file in `vm.templates` SHALL not count. A missing `vm.templates` SHALL give an empty list.

#### Scenario: Two templates
- **GIVEN** `vm.templates` holds `Ubuntu-CLI` with `template.yaml` `cpus: 2`, `TrueNAS-25.10` with `template.yaml` `cpus: 4` and `disks: 6`, the directory `Blank` without `template.yaml`, and the file `README`
- **WHEN** a client calls `list_templates`
- **THEN** the result is `[{"name": "TrueNAS-25.10", "template": {"cpus": 4, "disks": 6}}, {"name": "Ubuntu-CLI", "template": {"cpus": 2}}]`

#### Scenario: Missing directory
- **GIVEN** `vm.templates` does not exist
- **WHEN** a client calls `list_templates`
- **THEN** the result is `[]`

#### Scenario: Broken template file
- **GIVEN** `TrueNAS-25.10/template.yaml` is not valid YAML
- **WHEN** a client calls `list_templates`
- **THEN** the daemon answers with error code `-32000` and a message that contains `TrueNAS-25.10/template.yaml`

### Requirement: List VMs
The method `list_vms` SHALL take no params and SHALL return one VM item for every machine the provider knows, sorted by name.

#### Scenario: Two machines
- **GIVEN** the provider knows `web` (`poweroff`) and `build` (`running`)
- **WHEN** a client calls `list_vms`
- **THEN** the result has the item of `build` first and the item of `web` second

#### Scenario: No machine
- **GIVEN** the provider knows no machine
- **WHEN** a client calls `list_vms`
- **THEN** the result is `[]`

### Requirement: Create VM params
The method `create_vm` SHALL take the params `name`, `os_type`, `bridge_adapter` (strings), `template` (string or `null`), `cpus`, `memory`, `disks`, `disk_size` (integers of at least 1), `efi` (boolean), and `iso` (string or `null`). `memory` is in MB and `disk_size` in GB. All params except `template` and `iso` SHALL be required. A missing `template` or `iso` SHALL equal `null`. A missing or wrong param SHALL answer with error code `-32602` and a message that names the param.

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

#### Scenario: Wrong template type
- **WHEN** a client calls `create_vm` with `"template": 5`
- **THEN** the daemon answers with error code `-32602` and a message that contains `template`

### Requirement: Create VM
`create_vm` SHALL register a machine named `name` with the given settings, pick a MAC for it, and give it `disks` disks that start as copies of the template disks. It SHALL not start the machine. On success it SHALL return the VM item of the new machine. A `template` that `list_templates` does not return SHALL answer with error code `-32602` before any machine work. With `template` `null`, every disk SHALL start blank, and the daemon SHALL not check the template list.

#### Scenario: Created
- **GIVEN** `vm.templates` holds `Ubuntu-CLI` with `template.yaml` and no machine is named `build`
- **WHEN** a client calls `create_vm` with name `build` and template `Ubuntu-CLI`
- **THEN** the result is the VM item of `build` with a `mac` that starts with `08:00:27:`
- **AND** the machine is not running
- **AND** a later `list_vms` contains that item

#### Scenario: Unknown template
- **WHEN** a client calls `create_vm` with template `Nope`
- **THEN** the daemon answers with error code `-32602` and a message that contains `Nope`
- **AND** the provider registers nothing

#### Scenario: No template
- **GIVEN** `list_templates` returns `[]`
- **WHEN** a client calls `create_vm` without `template`
- **THEN** the result is the VM item of the new machine
- **AND** every disk of the machine is blank

#### Scenario: Provider failure
- **GIVEN** the provider fails while it copies the disks
- **WHEN** a client calls `create_vm`
- **THEN** the daemon answers with error code `-32000` and the message of the failure
- **AND** the registered machine stays, so `destroy_vm` can remove it

### Requirement: MAC choice
The MAC of a new machine SHALL start with `08:00:27:` and end with three random bytes. It SHALL differ from the MAC of every machine the provider knows and from every MAC in the DHCP leases. When the lease read fails, `create_vm` SHALL answer with error code `-32000` before any machine work.

#### Scenario: Free MAC
- **GIVEN** the leases hold `08:00:27:00:00:01` and a machine has `08:00:27:00:00:02`
- **WHEN** a client calls `create_vm`
- **THEN** the new machine gets a MAC that is neither of those

#### Scenario: Leases unreadable
- **GIVEN** the lease read fails
- **WHEN** a client calls `create_vm`
- **THEN** the daemon answers with error code `-32000` and the message of the lease read
- **AND** the provider registers nothing

### Requirement: VM name rules
`create_vm` SHALL answer with error code `-32602` and create nothing when `name` is empty, contains `/` or a NUL byte, is `.` or `..`, or is the name of a machine the provider knows. The message of the duplicate case SHALL contain the name.

#### Scenario: Duplicate name
- **GIVEN** the provider knows the machine `build`
- **WHEN** a client calls `create_vm` with name `build`
- **THEN** the daemon answers with error code `-32602` and a message that contains `build`
- **AND** the provider registers nothing

#### Scenario: Name with a slash
- **WHEN** a client calls `create_vm` with name `a/b`
- **THEN** the daemon answers with error code `-32602`

#### Scenario: Empty name
- **WHEN** a client calls `create_vm` with name `""`
- **THEN** the daemon answers with error code `-32602`

### Requirement: Start VM
The method `start_vm` with param `name` SHALL start the machine when it is not running, and SHALL do nothing when it runs. It SHALL return `null`. An unknown `name` SHALL answer with error code `-32602` and a message that contains the name.

#### Scenario: Stopped machine
- **GIVEN** the machine `build` is stopped
- **WHEN** a client calls `start_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider starts `build`

#### Scenario: Running machine
- **GIVEN** the machine `build` runs
- **WHEN** a client calls `start_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider sends no start command

#### Scenario: Unknown machine
- **WHEN** a client calls `start_vm` with `{"name": "nope"}`
- **THEN** the daemon answers with error code `-32602` and a message that contains `nope`

### Requirement: Stop VM
The method `stop_vm` with param `name` SHALL power the machine off when it runs, and SHALL do nothing when it is stopped. It SHALL return `null`. An unknown `name` SHALL answer with error code `-32602`.

#### Scenario: Running machine
- **GIVEN** the machine `build` runs
- **WHEN** a client calls `stop_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider powers `build` off

#### Scenario: Stopped machine
- **GIVEN** the machine `build` is stopped
- **WHEN** a client calls `stop_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider sends no power-off command

### Requirement: Destroy VM
The method `destroy_vm` with param `name` SHALL stop the machine, remove it with its disks, and remove its directory. It SHALL return `null`. It SHALL also remove a leftover directory of a machine the provider no longer knows. When neither a machine nor a directory exists for `name`, it SHALL answer with error code `-32602`.

#### Scenario: Running machine
- **GIVEN** the machine `build` runs
- **WHEN** a client calls `destroy_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** a later `list_vms` has no item for `build`
- **AND** the directory of `build` does not exist

#### Scenario: Leftover directory
- **GIVEN** no machine is named `build` and the directory of `build` exists
- **WHEN** a client calls `destroy_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the directory of `build` does not exist

#### Scenario: Nothing to destroy
- **GIVEN** no machine and no directory is named `nope`
- **WHEN** a client calls `destroy_vm` with `{"name": "nope"}`
- **THEN** the daemon answers with error code `-32602`

### Requirement: Create template params
The method `create_template` SHALL take the params `vm` and `name` (strings) and `template` (any JSON value). All params SHALL be required. A missing or wrong param SHALL answer with error code `-32602` and a message that names the param.

#### Scenario: Full params
- **WHEN** a client calls `create_template` with `{"vm": "build", "name": "Ubuntu-CLI", "template": {"cpus": 2}}`
- **THEN** the daemon creates the template

#### Scenario: Missing param
- **WHEN** a client calls `create_template` without `template`
- **THEN** the daemon answers with error code `-32602` and a message that contains `template`

#### Scenario: Wrong type
- **WHEN** a client calls `create_template` with `"vm": 5`
- **THEN** the daemon answers with error code `-32602` and a message that contains `vm`

### Requirement: Create template
`create_template` SHALL make the template `name` in `vm.templates` from the disks of the machine `vm` and SHALL return `null`. A later `list_templates` SHALL contain `{"name": <name>, "template": <template>}` with the `template` value of the call.

#### Scenario: Created
- **GIVEN** the machine `build` is in state `poweroff` and `list_templates` has no item `Ubuntu-CLI`
- **WHEN** a client calls `create_template` with `{"vm": "build", "name": "Ubuntu-CLI", "template": {"cpus": 2}}`
- **THEN** the call returns `null`
- **AND** a later `list_templates` contains `{"name": "Ubuntu-CLI", "template": {"cpus": 2}}`

### Requirement: Create template checks
`create_template` SHALL answer with error code `-32602` before any template work when `vm` is not a machine the provider knows, when the state of `vm` is not `poweroff` or `aborted`, when `name` is empty, contains `/` or a NUL byte, or is `.` or `..`, or when `list_templates` returns an item named `name`. The message SHALL contain the machine name, the state or the template name.

#### Scenario: Unknown machine
- **WHEN** a client calls `create_template` with `vm` `nope`
- **THEN** the daemon answers with error code `-32602` and a message that contains `nope`

#### Scenario: Running machine
- **GIVEN** the machine `build` is in state `running`
- **WHEN** a client calls `create_template` with `vm` `build`
- **THEN** the daemon answers with error code `-32602` and a message that contains `running`
- **AND** the provider makes no template

#### Scenario: Aborted machine
- **GIVEN** the machine `build` is in state `aborted`
- **WHEN** a client calls `create_template` with `vm` `build`
- **THEN** the daemon creates the template

#### Scenario: Template exists
- **GIVEN** `list_templates` returns an item named `Ubuntu-CLI`
- **WHEN** a client calls `create_template` with name `Ubuntu-CLI`
- **THEN** the daemon answers with error code `-32602` and a message that contains `Ubuntu-CLI`
- **AND** the provider makes no template

#### Scenario: Name with a slash
- **WHEN** a client calls `create_template` with name `a/b`
- **THEN** the daemon answers with error code `-32602`
- **AND** the provider makes no template

### Requirement: Create template failure
When the provider fails during `create_template`, the daemon SHALL answer with error code `-32000` and the message of the failure. A later `list_templates` SHALL not contain `name`.

#### Scenario: Copy fails
- **GIVEN** the provider fails while it copies the disks
- **WHEN** a client calls `create_template` with name `Ubuntu-CLI`
- **THEN** the daemon answers with error code `-32000` and the message of the failure
- **AND** a later `list_templates` has no item `Ubuntu-CLI`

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
The method `eject_iso` with param `name` SHALL empty the DVD drive of the machine. The ISO SHALL stay known to the provider until `destroy_vm` removes the machine. It SHALL work for a running and for a stopped machine. It SHALL return `null`. It SHALL do nothing when the drive is empty or the machine has no DVD drive. An unknown `name` SHALL answer with error code `-32602` and a message that contains the name.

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

### Requirement: Destroy VM releases its ISOs
`destroy_vm` SHALL release in the provider every ISO that the machine used, after the machine is gone. An ISO that another machine still holds SHALL stay, and the call SHALL still succeed.

#### Scenario: Ejected ISO
- **GIVEN** `build` was created with an ISO and `eject_iso` emptied its drive
- **WHEN** a client calls `destroy_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the provider no longer lists the ISO

#### Scenario: Shared ISO
- **GIVEN** `build` and `web` were created with the same ISO
- **WHEN** a client calls `destroy_vm` with `{"name": "build"}`
- **THEN** the call returns `null`
- **AND** the ISO stays in the drive of `web`
