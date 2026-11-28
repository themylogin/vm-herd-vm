# Design

## Context

See proposal.md - Why.

- `VirtualBox.eject_iso` reads the drive from `showvminfo`, runs the eject through `retry_locked`, and then runs `closemedium dvd <path>` with a `VBOX_E_OBJECT_IN_USE` rule. On the workstation, the close fails with `Medium ... is locked for reading by another task`.
- After the eject, `showvminfo` prints `"SATA-<port>-0"="emptydrive"`. It no longer names the ISO. The daemon keeps no state, so `destroy_vm` cannot learn the ISO from `showvminfo`.
- VirtualBox stores each medium that a machine attaches in the `MediaRegistry` of that machine's config file (`CfgFile` in `showvminfo --machinereadable`). The entry stays after the eject: that entry is the reason the read lock stays. `unregistervm --delete` removes the config file, so the provider must read it first.
- `destroy_vm` runs `stop_vm`, `unregister`, then removes `<vm.directory>/<name>` and returns from inside that branch.

## Goals / Non-Goals

**Goals:**
- `create_vm` with `iso`, `eject_iso`, and `destroy_vm` work on the workstation without an error, and the destroy leaves no open ISO that only this machine used.

**Non-Goals:**
- A close in `create_template`. It keeps the machine, so the read lock stays and the close fails the same way.
- A close of ISOs that another machine's registry holds. See Risks.

## Decisions

**Eject without a close.** `eject_iso` keeps the drive lookup and the `retry_locked` eject, and drops the `closemedium` step and its `VBOX_E_OBJECT_IN_USE` rule.
- Alternative: keep the close and ignore `locked for reading`. Rejected: the close always fails while the machine exists, so the step does nothing.

**Image read from the config file.** A new method `dvd_images(name) -> list[str]` runs `showvminfo <name> --machinereadable` with `log_stdout=False` and takes `CfgFile` with `^CfgFile="(.*)"$`. A missing `CfgFile` raises `RuntimeError(f"VirtualBox reports no config file for the machine {name!r}")`, the same as the missing `VMState` case. It parses the file with `xml.etree.ElementTree` in `asyncio.to_thread` and returns `image.get("uuid")` for each `./{*}Machine/{*}MediaRegistry/{*}DVDImages/{*}Image`. The `{*}` wildcard matches the `http://www.virtualbox.org/` namespace. It logs `<name>: DVD images <uuids>`.
- Alternative: `VBoxManage list dvds` after the unregister, and close each image that no machine uses. Rejected: it also closes ISOs that a person registered by hand.
- Alternative: close by `location`. Rejected: the UUID names the medium with no path rules, and `closemedium` takes it as is.

**Destroy order.** `destroy_vm` becomes:
1. `registered = name in await self.names()`.
2. For a registered machine: `images = await self.dvd_images(name)`, then `stop_vm`, then `unregister`.
3. Remove the directory as today, but keep the result in a variable instead of a return.
4. For each image, run `closemedium dvd <uuid>`. A `CommandError` with `VBOX_E_OBJECT_IN_USE` or `is locked for reading` logs `<uuid> is in use; not closed` and goes on. Other errors raise.
5. Return the same bool as today.

The close runs last, so a failed close leaves no machine and no directory. A second `destroy_vm` then answers `-32602`, because nothing is left to destroy.

**Tests.** The existing destroy tests answer `showvminfo` without `CfgFile`. They get `CfgFile="<tmp_path>/vms/build/build.vbox"` and a config file with no `DVDImages`, so their command lists gain one `showvminfo` line and no close.

## Risks / Trade-offs

- [The claim that the `MediaRegistry` entry stays after the eject comes from the lock behavior, not from a read of a real file] → Task 4.1 asks the user to read the config file of a machine after `eject_iso`. If the entry is gone, the design must change before the archive.
- [VirtualBox puts a shared ISO only in the registry of the first machine that attached it. Destroy of a later machine then closes nothing, and the ISO stays in `VBoxManage list dvds` until VBoxSVC restarts] → The ISO file stays untouched, and a later `create_vm` with the same path reuses the entry. The daemon logs the images it read, so the log shows the case.
- [A close that hits `is locked for reading` for a reason other than another machine is also skipped] → The machine is unregistered at that point, so its own lock is gone. The debug line names the UUID.
