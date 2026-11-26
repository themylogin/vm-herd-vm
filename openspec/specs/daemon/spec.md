# daemon Specification

## Purpose

Defines how the vm-herd-vm daemon starts, which config file it reads, how it validates it, and how clients reach it over JSON-RPC.

## Requirements

### Requirement: Command line
The daemon SHALL take the options `--listen <host:port>` and `--data-dir <path>`. Both SHALL be required. The daemon SHALL serve HTTP at the listen address.

#### Scenario: Start
- **WHEN** the user runs `vm-herd-vm --listen 127.0.0.1:8743 --data-dir /home/themylogin/.vm-herd-vm`
- **THEN** the daemon serves `POST /api` at `127.0.0.1:8743`

#### Scenario: Missing option
- **WHEN** the user runs `vm-herd-vm --listen 127.0.0.1:8743` without `--data-dir`
- **THEN** the daemon exits with a non-zero code and an error that names `--data-dir`

### Requirement: Config file
On start, the daemon SHALL read `<data-dir>/config.yaml`. The file SHALL have the keys `vm` and `ip`. `vm` SHALL have `provider`, `directory` and `templates`. `ip` SHALL have `provider`, `host` and `path`. When the file is missing, the daemon SHALL not start, and the error SHALL name the path.

#### Scenario: Example file
- **GIVEN** `config.yaml` is
  ```yaml
  vm:
    provider: virtualbox
    directory: "/home/themylogin/VirtualBox VMs"
    templates: "/home/themylogin/VirtualBox VMs/Templates"
  ip:
    provider: dhcpd
    host: themylogin@192.168.0.1
    path: /var/lib/dhcp/dhcpd.leases
  ```
- **WHEN** the daemon starts
- **THEN** the daemon accepts the file

#### Scenario: File missing
- **WHEN** `<data-dir>/config.yaml` does not exist
- **THEN** the daemon does not start, and the error names `<data-dir>/config.yaml`

### Requirement: Config validation
The daemon SHALL not start when `config.yaml` is invalid. The error SHALL name the problem. A file is invalid when it has an unknown key, a missing key, a duplicate key, an unknown `provider`, or a relative path in `directory`, `templates` or `path`. `host` SHALL be a non-empty string. The daemon SHALL not check that `directory`, `templates` or `path` exist.

#### Scenario: Unknown provider
- **WHEN** `config.yaml` has `vm.provider: libvirt`
- **THEN** the daemon does not start, and the error names `provider`

#### Scenario: Unknown key
- **WHEN** `config.yaml` has the key `vm.memory`
- **THEN** the daemon does not start, and the error names `memory`

#### Scenario: Relative directory
- **WHEN** `config.yaml` has `vm.directory: VirtualBox VMs`
- **THEN** the daemon does not start, and the error names `directory`

#### Scenario: Duplicate key
- **WHEN** `config.yaml` has the key `ip` two times
- **THEN** the daemon does not start

#### Scenario: Missing templates directory
- **GIVEN** `vm.templates` names a directory that does not exist
- **WHEN** the daemon starts
- **THEN** the daemon serves requests

### Requirement: Transport
The daemon SHALL accept JSON-RPC 2.0 requests at `POST /api`. Each body SHALL hold one request. Error codes SHALL be: `-32700` for a body that is not JSON, `-32600` for a body that is not a JSON-RPC 2.0 request, `-32601` for an unknown method, `-32602` for a wrong param, and `-32000` for a call that failed. The message of `-32602` SHALL name the param.

#### Scenario: Unknown method
- **WHEN** a client posts `{"jsonrpc": "2.0", "method": "nope", "id": 1}`
- **THEN** the daemon answers with error code `-32601`

#### Scenario: Not JSON
- **WHEN** a client posts the body `hello`
- **THEN** the daemon answers with error code `-32700`

#### Scenario: Wrong param
- **WHEN** a client posts `start_vm` with params `{"name": 5}`
- **THEN** the daemon answers with error code `-32602` and a message that contains `name`

### Requirement: Synchronous calls
Every method SHALL answer when its work is done or has failed. The daemon SHALL keep no job state and no database, so a restart loses nothing.

#### Scenario: Create answers at the end
- **WHEN** a client calls `create_vm`
- **THEN** the response arrives after the machine is registered and its disks are copied

#### Scenario: Restart
- **WHEN** the daemon restarts
- **THEN** `list_vms` returns the same machines as before the restart

### Requirement: Provider selection
`vm.provider` SHALL select the implementation of the VM methods, and `ip.provider` SHALL select the implementation of the lease read. The accepted values SHALL be `virtualbox` for `vm` and `dhcpd` for `ip`.

#### Scenario: VirtualBox and dhcpd
- **GIVEN** `vm.provider` is `virtualbox` and `ip.provider` is `dhcpd`
- **WHEN** a client calls `list_vms` and `vm_ip`
- **THEN** `list_vms` runs `VBoxManage` and `vm_ip` reads the leases over `ssh`
