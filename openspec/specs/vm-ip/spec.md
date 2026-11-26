# vm-ip Specification

## Purpose

Defines how a caller gets the IP of a VM from the DHCP leases, and how the dhcpd provider reads and matches the lease file.

## Requirements

### Requirement: VM IP method
The method `vm_ip` with param `name` SHALL return the IP of the lease that holds the MAC of that machine, or `null` when no lease holds it. A machine without a MAC SHALL give `null`. An unknown `name` SHALL answer with error code `-32602` and a message that contains the name.

#### Scenario: Lease found
- **GIVEN** the machine `build` has the MAC `08:00:27:a1:b2:c3` and a lease maps it to `192.168.0.42`
- **WHEN** a client calls `vm_ip` with `{"name": "build"}`
- **THEN** the result is `"192.168.0.42"`

#### Scenario: No lease yet
- **GIVEN** no lease holds the MAC of `build`
- **WHEN** a client calls `vm_ip` with `{"name": "build"}`
- **THEN** the result is `null`

#### Scenario: Unknown machine
- **WHEN** a client calls `vm_ip` with `{"name": "nope"}`
- **THEN** the daemon answers with error code `-32602` and a message that contains `nope`

### Requirement: Fresh read
Each `vm_ip` call SHALL read the leases again. The daemon SHALL keep no lease cache.

#### Scenario: Lease appears
- **GIVEN** a `vm_ip` call returned `null` for `build`
- **WHEN** a lease for the MAC of `build` appears and a client calls `vm_ip` again
- **THEN** the result is the IP of that lease

### Requirement: dhcpd lease source
The dhcpd provider SHALL read the leases with `ssh <ip.host> cat <ip.path>`. When the command fails, `vm_ip` SHALL answer with error code `-32000` and a message that holds the error output of the command.

#### Scenario: Read
- **GIVEN** `ip.host` is `themylogin@192.168.0.1` and `ip.path` is `/var/lib/dhcp/dhcpd.leases`
- **WHEN** a client calls `vm_ip`
- **THEN** the daemon runs `ssh themylogin@192.168.0.1 cat /var/lib/dhcp/dhcpd.leases`

#### Scenario: Host unreachable
- **GIVEN** `ssh` exits with a non-zero code and prints `Connection refused` to stderr
- **WHEN** a client calls `vm_ip`
- **THEN** the daemon answers with error code `-32000` and a message that contains `Connection refused`

### Requirement: Lease parsing
The dhcpd provider SHALL read each block `lease <ip> { ... }` and take the MAC from its `hardware ethernet <mac>;` line. MACs SHALL compare in lower case. When several blocks hold the same MAC, the last block SHALL win. A block without a `hardware ethernet` line SHALL not count.

#### Scenario: Later block wins
- **GIVEN** the file has `lease 192.168.0.41 { hardware ethernet 08:00:27:A1:B2:C3; }` and then `lease 192.168.0.42 { hardware ethernet 08:00:27:a1:b2:c3; }`
- **WHEN** the provider parses the file
- **THEN** `08:00:27:a1:b2:c3` maps to `192.168.0.42`

#### Scenario: Block without MAC
- **GIVEN** the file has `lease 192.168.0.43 { starts 4 2026/11/26 10:00:00; }`
- **WHEN** the provider parses the file
- **THEN** the result has no entry for `192.168.0.43`
