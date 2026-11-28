# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
