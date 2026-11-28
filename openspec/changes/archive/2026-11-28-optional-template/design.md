# Design

## Context

See proposal.md - Why.

- `CreateVmParams` extends `VmSettings` and adds `name: str` and `template: str`. `api.create_vm` checks `template` against `list_templates` before the MAC choice.
- `VirtualBox.create_vm` builds `source = <vm.templates>/<template>/disk<index>.vdi` for each disk. It copies the file when it exists and logs `no <source>; <vdi> stays blank` otherwise.
- The change `add-iso` is not archived yet. Its delta also modifies `Create VM params`.

## Goals / Non-Goals

**Non-Goals:**
- A change to the vm-herd client in `vm_herd/vm_herd_vm.py`. It sends a string and keeps working.

## Decisions

**Field type.** `CreateVmParams.template: str | None = None`. pydantic gives the same `-32602` message that names `template` for a wrong type. `null` and a missing key give the same request.

**Template check.** `api.create_vm` runs the `list_templates` check only when `request.template` is not `None`. The check order stays the same otherwise.

**Provider argument.** `VmProvider.create_vm` and `FakeVms.create_vm` take `template: str | None`. `template` stays an argument and does not move into `VmSettings`, because `create_template` and `list_templates` also use template names, and `VmSettings` holds machine settings only.

**Disk loop.** For `template is None`, the loop skips the source lookup and logs `no template; <vdi> stays blank`. The log line names the reason, so a debug log of a blank disk does not show a path under `vm.templates/None`.

**Archive order.** The `Create VM params` block in this delta holds the `iso` text of `add-iso`. Archive `add-iso` first, then this change. In the other order, the `iso` param drops out of the main spec until `add-iso` archives and puts it back without the `template` change.

## Risks / Trade-offs

- [A client that misspells the `template` key gets blank disks and no error] → `CreateVmParams` forbids extra keys, so a misspelled key gives `-32602`.
