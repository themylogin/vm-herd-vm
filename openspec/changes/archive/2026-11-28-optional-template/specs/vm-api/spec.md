# Spec Delta

## MODIFIED Requirements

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
