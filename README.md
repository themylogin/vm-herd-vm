# vm-herd-vm

A daemon on the workstation that manages the VMs of vm-herd over JSON-RPC. It lists, creates, starts, stops and destroys VirtualBox machines, and it reads the IP of a machine from the DHCP leases. Every call is synchronous: the response comes when the work is done or failed. The daemon keeps no state.

## Requirements

- `VBoxManage` on `PATH`. The daemon runs as the user who owns the machines. `start_vm` starts a machine headless, without a window.
- Key-based `ssh` to the DHCP host for the user who runs the daemon.
- [uv](https://docs.astral.sh/uv/).

## Configure

Write `<data-dir>/config.yaml`:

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

`vm.directory` holds one directory per machine. `vm.templates` holds one directory per template, with `template.yaml` and the disk files `disk1.vdi`, `disk2.vdi` and so on. All paths are absolute. The daemon checks the file on start and does not start when it is invalid.

## Run

```sh
uv sync
uv run vm-herd-vm --listen 127.0.0.1:8743 --data-dir /home/themylogin/.vm-herd-vm
```

The daemon writes its log to stderr. Each line has the form `<time> <LEVEL> <logger>: <message>`. The uvicorn lines use the same form. `--log-level` takes `debug`, `info`, `warning` or `error`. The default is `debug`. At `debug`, the log shows each request and response, each command with its exit code, time and output, and each step that runs no command. The log omits the output of `showvminfo` and of the lease read; one line per machine shows its state and MAC. `--log-level info` hides the debug lines and keeps the uvicorn lines.

The API has no authentication. Any process that reaches the address can create and destroy machines. Bind to `127.0.0.1`, or to an address that the firewall limits to the vm-herd host.

## API

The daemon accepts JSON-RPC 2.0 requests at `POST /api`.

### list_templates

```sh
curl -s http://127.0.0.1:8743/api -d '{"jsonrpc": "2.0", "id": 1, "method": "list_templates"}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": [{"name": "TrueNAS-25.10", "template": {"cpus": 4, "disks": 6}}, {"name": "Ubuntu-CLI", "template": {"cpus": 2}}]}
```

One item per directory in `vm.templates` that holds a `template.yaml`, sorted by name. `template` is the parsed content of that file; the daemon does not interpret it. A directory without `template.yaml` is skipped. A file that is not valid YAML fails the call with `-32000`.

### list_vms

```sh
curl -s http://127.0.0.1:8743/api -d '{"jsonrpc": "2.0", "id": 1, "method": "list_vms"}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": [{"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"}]}
```

Every machine VirtualBox knows, sorted by name. `state` is the VirtualBox `VMState`, for example `running`, `poweroff`, `saved`, `paused` or `aborted`. `mac` is the MAC of the first adapter, or `null`. When VirtualBox holds the lock of a machine, the daemon retries its read up to 15 times, 1 s apart.

### create_vm

```sh
curl -s http://127.0.0.1:8743/api -d '{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "create_vm",
  "params": {
    "name": "build",
    "template": "Ubuntu-CLI",
    "os_type": "Debian_64",
    "cpus": 4,
    "memory": 6144,
    "disks": 6,
    "disk_size": 16,
    "bridge_adapter": "enp3s0",
    "efi": true,
    "iso": "/home/themylogin/iso/TrueNAS-25.10.iso"
  }
}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": {"name": "build", "state": "poweroff", "mac": "08:00:27:5e:1a:9f"}}
```

All params except `template` and `iso` are required. `memory` is in MB, `disk_size` in GB. The machine gets `disks` SATA disks in `<vm.directory>/<name>`. `template` is a name that `list_templates` returns, or `null`, the default. Disk `n` starts as a copy of `<vm.templates>/<template>/disk<n>.vdi` when that file exists, and as a blank disk of `disk_size` GB otherwise. With `template` `null`, every disk starts blank. The MAC is a free `08:00:27:xx:xx:xx` address: no machine and no lease holds it. The call returns when the disks are copied. It does not start the machine. A failed call leaves what it made; `destroy_vm` removes it.

`iso` is an absolute path to an ISO file on the workstation, or `null`, the default. The ISO goes into a DVD drive on the SATA port after the last disk. The machine boots from the DVD while the drive holds a medium, and from the disks otherwise. A relative path or a path that is not a file fails the call with `-32602` before any machine work. Without `iso`, the machine has no DVD drive.

### create_template

```sh
curl -s http://127.0.0.1:8743/api -d '{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "create_template",
  "params": {"vm": "build", "name": "Ubuntu-CLI", "template": {"cpus": 2}}
}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": null}
```

All params are required. `vm` names a machine in state `poweroff` or `aborted`. `name` is the new template, and it follows the rules of a VM name. `template` is any JSON value. The daemon copies `disk1.vdi`, `disk2.vdi` and so on from `<vm.directory>/<vm>` to `<vm.templates>/<name>`, and stops at the first missing number. Then it writes `template` as YAML to `template.yaml`, so a later `list_templates` returns the same value. The call fails when `<vm.templates>/<name>` exists. A failed call removes the template directory that it made.

### start_vm, stop_vm, destroy_vm

```sh
curl -s http://127.0.0.1:8743/api -d '{"jsonrpc": "2.0", "id": 1, "method": "start_vm", "params": {"name": "build"}}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": null}
```

- `start_vm` starts a machine in state `poweroff`, `aborted` or `saved`, and does nothing for other states.
- `stop_vm` powers a machine off, and does nothing for `poweroff`, `aborted` and `saved`.
- `destroy_vm` powers the machine off, unregisters it with its disks, and removes `<vm.directory>/<name>`. Then it closes the DVD images of the machine in VirtualBox, and leaves an ISO that another machine holds. It also removes a leftover directory of a machine that VirtualBox no longer knows. It never removes `vm.templates` or a path outside `vm.directory`.

### eject_iso

```sh
curl -s http://127.0.0.1:8743/api -d '{"jsonrpc": "2.0", "id": 1, "method": "eject_iso", "params": {"name": "build"}}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": null}
```

The daemon empties the DVD drive. This works while the machine runs, so the next boot starts from the disks. vm-herd calls it right after the installer starts its reboot. When VirtualBox holds a lock, the daemon retries up to 15 times, 1 s apart. A machine with an empty drive or no drive gets no command. The ISO stays known to VirtualBox until `destroy_vm`: a machine holds a read lock on its DVD images for as long as it exists.

### vm_ip

```sh
curl -s http://127.0.0.1:8743/api -d '{"jsonrpc": "2.0", "id": 1, "method": "vm_ip", "params": {"name": "build"}}'
```

```json
{"jsonrpc": "2.0", "id": 1, "result": "192.168.0.42"}
```

The daemon runs `ssh <ip.host> cat <ip.path>` and returns the IP of the last lease that holds the MAC of the machine, or `null` when no lease holds it. Call it again until the machine has its address.

### Errors

| Error code | Cause |
|---|---|
| `-32700` | The body is not JSON. |
| `-32600` | The body is not a JSON-RPC 2.0 request. |
| `-32601` | The method is unknown. |
| `-32602` | A param is wrong, the name is unknown or taken, the template is unknown, the ISO file is missing, or the machine is not powered off. The message names it. |
| `-32000` | The call failed. The message holds the output of the failed `VBoxManage` or `ssh` command. |

## Check

Run ruff, mypy and the tests:

```sh
docker compose --profile check run --rm --build check
```
