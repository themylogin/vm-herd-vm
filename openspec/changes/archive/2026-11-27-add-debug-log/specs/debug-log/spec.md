# Spec Delta

## Purpose

Defines the log of the vm-herd-vm daemon: the level switch, the line format, and the lines for requests, external commands and the actions that run no command.

## ADDED Requirements

### Requirement: Log level
The daemon SHALL write every line of its own log at level `DEBUG`. The level from `--log-level` SHALL apply to the daemon log and to the uvicorn log. At level `info` and above, the daemon SHALL write no line of its own log.

#### Scenario: Default level
- **GIVEN** the daemon starts without `--log-level`
- **WHEN** a client calls `list_vms`
- **THEN** the log has the request line, the command lines and the response line

#### Scenario: Info level
- **GIVEN** the daemon starts with `--log-level info`
- **WHEN** a client calls `list_vms`
- **THEN** the log has no request line, no command line and no response line
- **AND** the log has the uvicorn access line of the call

### Requirement: Log format
The daemon SHALL write the log to stderr. Each line SHALL have the time, the level, the logger name and the message, in the form `<time> <LEVEL> <logger>: <message>`. The uvicorn lines SHALL use the same form.

#### Scenario: Command line in the log
- **WHEN** the daemon runs `VBoxManage list vms`
- **THEN** stderr has a line that matches `<time> DEBUG vm_herd_vm.commands: run: VBoxManage list vms`

#### Scenario: Uvicorn line in the log
- **WHEN** the daemon starts
- **THEN** stderr has the uvicorn line `Uvicorn running on http://127.0.0.1:8743` in the same form

### Requirement: Config line
On start, after a valid config load, the daemon SHALL log the config path and the full config content.

#### Scenario: Example file
- **GIVEN** the example `config.yaml` of the `daemon` spec in `/home/themylogin/.vm-herd-vm`
- **WHEN** the daemon starts
- **THEN** the log has the line `config /home/themylogin/.vm-herd-vm/config.yaml: ` followed by the config as compact JSON, with `"host":"themylogin@192.168.0.1"`

### Requirement: Request log
For every POST to `/api`, the daemon SHALL log `request: <body>` before the dispatch. After the dispatch, it SHALL log `response in <seconds> s: <response body>`. For a notification, it SHALL log `no response in <seconds> s`. `<seconds>` SHALL have two decimals.

#### Scenario: Successful call
- **WHEN** a client posts `{"jsonrpc": "2.0", "id": 1, "method": "list_vms"}`
- **THEN** the log has `request: {"jsonrpc": "2.0", "id": 1, "method": "list_vms"}`
- **AND** then a line that starts with `response in ` and ends with the response body

#### Scenario: Failed call
- **GIVEN** the provider start command fails with the text `already locked`
- **WHEN** a client calls `start_vm`
- **THEN** the response line holds the error code `-32000` and `already locked`

### Requirement: Command log
Before the daemon starts an external command, it SHALL log `run: <command>`, with the command in shell quoting. When the command exits, it SHALL log `<command> exited with code <code> in <seconds> s`, followed by `stdout:`, the full standard output, `stderr:` and the full standard error. This SHALL hold for a zero and a non-zero exit code.

#### Scenario: Successful command
- **WHEN** the daemon runs `sh -c 'echo out; echo err >&2'`
- **THEN** the log has `run: sh -c 'echo out; echo err >&2'`
- **AND** then a line that starts with `sh -c 'echo out; echo err >&2' exited with code 0 in ` and holds `stdout:\nout\n` and `stderr:\nerr\n`

#### Scenario: Failed command
- **WHEN** the daemon runs a command that exits with code 3
- **THEN** the log has the line with `exited with code 3`, the stdout and the stderr
- **AND** the call fails as before

#### Scenario: Path with a space
- **WHEN** the daemon runs `VBoxManage createvm --name build --ostype Debian_64 --register --basefolder "/home/themylogin/VirtualBox VMs"`
- **THEN** the run line has `--basefolder '/home/themylogin/VirtualBox VMs'`

### Requirement: Lease read log
For the lease read `ssh <ip.host> cat <ip.path>`, the exit line SHALL omit `stdout:` and the standard output. It SHALL keep the exit code, the time, `stderr:` and the standard error. This SHALL hold for a zero and a non-zero exit code.

#### Scenario: Lease read
- **GIVEN** the lease file holds `lease 192.168.0.42 { hardware ethernet 08:00:27:a1:b2:c3; }`
- **WHEN** a client calls `vm_ip`
- **THEN** the log has `run: ssh themylogin@192.168.0.1 cat /var/lib/dhcp/dhcpd.leases`
- **AND** an exit line for that command without `stdout:` and without `192.168.0.42`

### Requirement: Machine info log
For `VBoxManage showvminfo <name> --machinereadable`, the exit line SHALL omit `stdout:` and the standard output, for a zero and a non-zero exit code. After a successful read, the daemon SHALL log `<name>: state <state>, mac <mac>`, with the values of the VM item. A machine without a MAC SHALL show `mac None`.

#### Scenario: Running machine
- **GIVEN** `showvminfo build --machinereadable` prints `VMState="running"` and `macaddress1="080027A1B2C3"`
- **WHEN** a client calls `list_vms`
- **THEN** the exit line of that command has no `stdout:` and no `VMState`
- **AND** the log has `build: state running, mac 08:00:27:a1:b2:c3`

#### Scenario: Machine without a MAC
- **GIVEN** `showvminfo build --machinereadable` prints `VMState="poweroff"` and no `macaddress1`
- **WHEN** a client calls `list_vms`
- **THEN** the log has `build: state poweroff, mac None`

### Requirement: Template read log
Before `list_templates` reads a `template.yaml` file, the daemon SHALL log `read <path>`.

#### Scenario: Two templates
- **GIVEN** `vm.templates` holds `TrueNAS-25.10/template.yaml` and `Ubuntu-CLI/template.yaml`
- **WHEN** a client calls `list_templates`
- **THEN** the log has `read <vm.templates>/TrueNAS-25.10/template.yaml` and `read <vm.templates>/Ubuntu-CLI/template.yaml`

### Requirement: MAC choice log
After `create_vm` picks a MAC, the daemon SHALL log `MAC <mac> for <name>; <count> MACs in use`. `<count>` SHALL be the number of MACs of known machines and leases together.

#### Scenario: Free MAC
- **GIVEN** the leases hold `08:00:27:00:00:01` and a machine has `08:00:27:00:00:02`
- **WHEN** a client calls `create_vm` with name `build`
- **THEN** the log has a line that starts with `MAC 08:00:27:` and ends with ` for build; 2 MACs in use`

### Requirement: Disk copy log
For each disk of a new machine, the daemon SHALL log one of two cases. When the template disk exists, it SHALL log `copy <source> to <vdi>` before the copy and `copied <source> to <vdi> in <seconds> s` after it. When the template disk does not exist, it SHALL log `no <source>; <vdi> stays blank`.

#### Scenario: Template with one disk
- **GIVEN** `Ubuntu-CLI` holds `disk1.vdi` only
- **WHEN** a client creates `build` from `Ubuntu-CLI` with `disks` 2
- **THEN** the log has `copy <vm.templates>/Ubuntu-CLI/disk1.vdi to <vm.directory>/build/disk1.vdi`
- **AND** a line that starts with `copied <vm.templates>/Ubuntu-CLI/disk1.vdi to <vm.directory>/build/disk1.vdi in `
- **AND** `no <vm.templates>/Ubuntu-CLI/disk2.vdi; <vm.directory>/build/disk2.vdi stays blank`

### Requirement: Skipped start and stop log
When `start_vm` or `stop_vm` runs no command because of the machine state, the daemon SHALL log the state and the skipped step: `<name> is <state>; no start` or `<name> is <state>; no power off`.

#### Scenario: Paused machine
- **GIVEN** the state of `build` is `paused`
- **WHEN** a client calls `start_vm` for `build`
- **THEN** the log has `build is paused; no start`

#### Scenario: Stopped machine
- **GIVEN** the state of `build` is `poweroff`
- **WHEN** a client calls `stop_vm` for `build`
- **THEN** the log has `build is poweroff; no power off`

### Requirement: Unregister retry log
When `unregistervm` fails because the machine is locked, the daemon SHALL log `<name> is locked; attempt <next> of 15 in 1 s` before the wait. `<next>` SHALL be the number of the next attempt.

#### Scenario: Lock after power off
- **GIVEN** the first `unregistervm` for `build` fails with `VBOX_E_INVALID_OBJECT_STATE` and the second succeeds
- **WHEN** a client calls `destroy_vm` for `build`
- **THEN** the log has `build is locked; attempt 2 of 15 in 1 s` one time

### Requirement: Directory removal log
In `destroy_vm`, the daemon SHALL log `remove <dir>` before it removes the machine directory, and `removed <dir> in <seconds> s` after it. When the directory does not exist, it SHALL log `no directory <dir>`.

#### Scenario: Leftover directory
- **GIVEN** no machine is named `build` and `<vm.directory>/build` exists
- **WHEN** a client calls `destroy_vm` for `build`
- **THEN** the log has `remove <vm.directory>/build`
- **AND** then a line that starts with `removed <vm.directory>/build in `

#### Scenario: No directory
- **GIVEN** VirtualBox knows `build` and removes `<vm.directory>/build` with `unregistervm --delete`
- **WHEN** a client calls `destroy_vm` for `build`
- **THEN** the log has `no directory <vm.directory>/build`
