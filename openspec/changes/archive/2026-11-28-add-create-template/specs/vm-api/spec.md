# Spec Delta

## ADDED Requirements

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
