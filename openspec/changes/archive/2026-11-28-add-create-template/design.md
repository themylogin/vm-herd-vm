# Design

## Context

See proposal.md - Why.

- `list_templates` parses each `template.yaml` with `UniqueKeyLoader` and returns the value as is. `create_vm` only checks that the template name is in that list. It reads no value from the file.
- `create_vm` takes disk `n` from `<vm.templates>/<template>/disk<n>.vdi` and runs `internalcommands sethduuid` on its copy. So a template disk may keep the UUID of the source disk.
- `create_vm` makes the disks as `<vm.directory>/<name>/disk<n>.vdi` for `n` from 1 to `disks`. The daemon makes no snapshots.
- `api.create_vm` holds the VM name check inline. `VirtualBox.removable_dir` refuses to remove `vm.templates`.

## Goals / Non-Goals

**Goals:**
- `create_template` is the inverse of the disk part of `create_vm`: the disk files that `create_vm` reads are the files that `create_template` writes.

**Non-Goals:**
- A method that removes a template.
- Support for machines with snapshots. A snapshot moves the current disk state into a differencing image, and the copy of `disk<n>.vdi` misses it.
- A check that the YAML of `template` has a given shape.

## Decisions

**Params mirror the list item.** The params are `vm`, `name` and `template`. `name` and `template` match the keys of a `list_templates` item, so a client sends the item it later reads.
- Alternative: `name` for the machine and `template` for the template name, as in `create_vm`. Rejected: then the YAML value needs a third name, and the call reads unlike the list item.

**Param model.** `CreateTemplateParams(BaseModel)` with `extra="forbid"`, `vm: str`, `name: str` and `template: object`. pydantic treats a field typed `object` with no default as required and accepts any JSON value, `null` included.

**Checks in `api.create_template`.** The order is: param model, name rule, template list, machine lookup, state. The name rule is the one of `create_vm`, so it moves to `invalid_name(name: str) -> bool` in `api.py` with two callers. The template list check gives `-32602` for a name with `template.yaml`. The machine lookup uses `find_vm`. The state check accepts `{"poweroff", "aborted"}`. `saved` is out, because the disk of a saved machine belongs to its saved memory state.
- Alternative: power the machine off first. Rejected by the user: a silent power-off loses work in the guest.

**Provider method.** `VmProvider` gets `async def create_template(self, vm: str, name: str, template: object) -> None`. `VirtualBox.create_template`:
1. Refuse with `RuntimeError(f"Directory {target} exists")` when `<vm.templates>/<name>` exists. This also catches a directory without `template.yaml`, which the API check does not see. It gives `-32000`, as the same check in `create_vm` does.
2. `target.mkdir(parents=True)`, so a missing `vm.templates` works.
3. In a `try`, copy `disk1.vdi`, `disk2.vdi` and so on with `asyncio.to_thread(shutil.copyfile, ...)` until a source file is missing. Then write `yaml.safe_dump(template)` with `asyncio.to_thread(target_file.write_text, ...)`.
4. On `BaseException`, remove `target` with `asyncio.to_thread(shutil.rmtree, target)` and re-raise. `BaseException` also covers a cancelled request, which leaves a half-copied directory too.

The log lines follow `create_vm` and `destroy_vm`: `copy <source> to <target>`, `copied <source> to <target> in <seconds:.2f> s`, `no <source>; <count> disks copied`, `write <path>`, and `remove <target>` on cleanup.
- Alternative: `VBoxManage clonemedium`. Rejected: it registers the new medium in VirtualBox, so the call then needs `closemedium`. It also gives no gain without snapshot support.
- Alternative: copy into a hidden temp directory and rename at the end. Rejected: `template.yaml` as the last step already hides a partial template from `list_templates`, and the cleanup removes it.
- Alternative: leave a failed template in place, as `create_vm` does. Rejected: no method removes a template, so the next call with that name fails with `Directory exists`.

**YAML writer.** `yaml.safe_dump` with default flow style. `UniqueKeyLoader` reads it back, and JSON values have no duplicate keys. Key order follows `sort_keys=True`, the PyYAML default; `list_templates` returns a dict, so the order has no effect on the result.

**Fake provider.** `FakeVms.create_template` appends `("create_template", vm, name, template)` to `calls`, calls `fail()` and on success appends `{"name": name, "template": template}` to `templates`. This lets the API tests check the later `list_templates` and the failure case.

## Risks / Trade-offs

- [A machine that a client starts during the copy gets a corrupt template disk] → The state check runs once before the copy. The daemon holds no lock. The vm-herd host is the only client, and it does not start a machine that it is making a template from.
- [A machine with snapshots gives a template with stale disks] → Out of scope; the daemon makes no snapshots. A person who adds one by hand must merge it first.
- [The copy of large disks takes minutes, and the call blocks for that time] → Same as `create_vm`. Every call in this daemon is synchronous.
