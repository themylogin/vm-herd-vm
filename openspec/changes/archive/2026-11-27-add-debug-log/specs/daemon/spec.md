# Spec Delta

## MODIFIED Requirements

### Requirement: Command line
The daemon SHALL take the options `--listen <host:port>` and `--data-dir <path>`. Both SHALL be required. The daemon SHALL serve HTTP at the listen address. The daemon SHALL take the optional option `--log-level <level>` with the values `debug`, `info`, `warning` and `error`. The default SHALL be `debug`.

#### Scenario: Start
- **WHEN** the user runs `vm-herd-vm --listen 127.0.0.1:8743 --data-dir /home/themylogin/.vm-herd-vm`
- **THEN** the daemon serves `POST /api` at `127.0.0.1:8743`
- **AND** the log level is `debug`

#### Scenario: Missing option
- **WHEN** the user runs `vm-herd-vm --listen 127.0.0.1:8743` without `--data-dir`
- **THEN** the daemon exits with a non-zero code and an error that names `--data-dir`

#### Scenario: Log level option
- **WHEN** the user runs `vm-herd-vm --listen 127.0.0.1:8743 --data-dir /home/themylogin/.vm-herd-vm --log-level info`
- **THEN** the log level is `info`

#### Scenario: Unknown log level
- **WHEN** the user runs the daemon with `--log-level trace`
- **THEN** the daemon exits with a non-zero code and an error that names `--log-level`
