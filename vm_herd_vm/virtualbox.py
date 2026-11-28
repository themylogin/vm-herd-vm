import asyncio
import logging
from pathlib import Path
import re
import shutil
import time
from xml.etree import ElementTree

import yaml

from vm_herd_vm.commands import CommandError, Run
from vm_herd_vm.config import UniqueKeyLoader
from vm_herd_vm.vms import TemplateJson, VmJson, VmSettings

log = logging.getLogger(__name__)


def format_mac(raw: str | None) -> str | None:
    if raw is None:
        return None
    mac = raw.lower()
    return ":".join(mac[index : index + 2] for index in range(0, 12, 2))


class VirtualBox:
    def __init__(self, directory: Path, templates: Path, run: Run) -> None:
        self.directory = directory
        self.templates = templates
        self.run = run

    async def vboxmanage(self, *args: str) -> str:
        return await self.run(["VBoxManage", *args])

    async def list_templates(self) -> list[TemplateJson]:
        templates: list[TemplateJson] = []
        for path in sorted(self.templates.glob("*/template.yaml")):
            log.debug("read %s", path)
            try:
                template = yaml.load(await asyncio.to_thread(path.read_text), UniqueKeyLoader)
            except yaml.YAMLError as error:
                raise RuntimeError(f"{path} is not valid YAML: {error}") from error
            templates.append({"name": path.parent.name, "template": template})
        return templates

    async def names(self) -> list[str]:
        names: list[str] = re.findall(r'^"(.*)"', await self.vboxmanage("list", "vms"), re.MULTILINE)
        return names

    async def vm(self, name: str) -> VmJson:
        text = await self.retry_locked(name, "showvminfo", name, "--machinereadable", log_stdout=False)
        info: dict[str, str] = dict(re.findall(r'^(\w+)="(.*)"$', text, re.MULTILINE))
        if "VMState" not in info:
            raise RuntimeError(f"VirtualBox reports no state for the machine {name!r}")
        vm: VmJson = {"name": name, "state": info["VMState"], "mac": format_mac(info.get("macaddress1"))}
        log.debug("%s: state %s, mac %s", name, vm["state"], vm["mac"])
        return vm

    async def list_vms(self) -> list[VmJson]:
        vms = [await self.vm(name) for name in await self.names()]
        return sorted(vms, key=lambda vm: vm["name"])

    async def create_vm(self, name: str, template: str | None, settings: VmSettings, mac: str) -> None:
        vm_dir = self.directory / name
        if vm_dir.exists():
            raise RuntimeError(f"Directory {vm_dir} exists")
        firmware = "bios"
        if settings.efi:
            firmware = "efi64"
        await self.vboxmanage(
            "createvm", "--name", name, "--ostype", settings.os_type, "--register", "--basefolder", str(self.directory)
        )
        await self.vboxmanage(
            "modifyvm", name,
            "--cpus", str(settings.cpus),
            "--memory", str(settings.memory),
            "--nic1", "bridged",
            "--bridgeadapter1", settings.bridge_adapter,
            "--macaddress1", mac.replace(":", ""),
            "--cableconnected1", "on",
            "--boot1", "dvd",
            "--boot2", "disk",
            "--boot3", "none",
            "--boot4", "none",
            "--audio-enabled", "off",
            "--firmware", firmware,
        )  # fmt: skip
        await self.vboxmanage(
            "storagectl", name,
            "--name", "SATA",
            "--add", "sata",
            "--controller", "IntelAhci",
            "--portcount", str(settings.disks + 1),
            "--bootable", "on",
        )  # fmt: skip
        for index in range(1, settings.disks + 1):
            vdi = vm_dir / f"disk{index}.vdi"
            await self.vboxmanage(
                "createmedium", "disk", "--filename", str(vdi), "--size", str(settings.disk_size * 1024)
            )
            if template is None:
                log.debug("no template; %s stays blank", vdi)
            elif (source := self.templates / template / f"disk{index}.vdi").is_file():
                # createmedium registered the blank disk under its own UUID. Drop that registration
                # before the copy, then stamp a fresh UUID so two machines from one template do not
                # collide on the UUID stored inside the template disk.
                await self.vboxmanage("closemedium", "disk", str(vdi))
                log.debug("copy %s to %s", source, vdi)
                started = time.monotonic()
                await asyncio.to_thread(shutil.copyfile, source, vdi)
                log.debug("copied %s to %s in %.2f s", source, vdi, time.monotonic() - started)
                await self.vboxmanage("internalcommands", "sethduuid", str(vdi))
            else:
                log.debug("no %s; %s stays blank", source, vdi)
            await self.vboxmanage(
                "storageattach", name,
                "--storagectl", "SATA",
                "--port", str(index),
                "--device", "0",
                "--type", "hdd",
                "--medium", str(vdi),
            )  # fmt: skip
        if settings.iso is not None:
            await self.vboxmanage(
                "storageattach", name,
                "--storagectl", "SATA",
                "--port", str(settings.disks + 1),
                "--device", "0",
                "--type", "dvddrive",
                "--medium", str(settings.iso),
            )  # fmt: skip

    async def create_template(self, vm: str, name: str, template: object) -> None:
        target = self.templates / name
        if target.exists():
            raise RuntimeError(f"Directory {target} exists")
        target.mkdir(parents=True)
        try:
            index = 1
            while (source := self.directory / vm / f"disk{index}.vdi").is_file():
                copy = target / f"disk{index}.vdi"
                log.debug("copy %s to %s", source, copy)
                started = time.monotonic()
                await asyncio.to_thread(shutil.copyfile, source, copy)
                log.debug("copied %s to %s in %.2f s", source, copy, time.monotonic() - started)
                index += 1
            log.debug("no %s; %d disks copied", source, index - 1)
            path = target / "template.yaml"
            log.debug("write %s", path)
            await asyncio.to_thread(path.write_text, yaml.safe_dump(template))
        except BaseException:
            log.debug("remove %s", target)
            await asyncio.to_thread(shutil.rmtree, target)
            raise

    async def start_vm(self, name: str) -> None:
        state = (await self.vm(name))["state"]
        if state in {"poweroff", "aborted", "saved"}:
            await self.vboxmanage("startvm", name, "--type", "headless")
        else:
            log.debug("%s is %s; no start", name, state)

    async def stop_vm(self, name: str) -> None:
        state = (await self.vm(name))["state"]
        if state in {"poweroff", "aborted", "saved"}:
            log.debug("%s is %s; no power off", name, state)
        else:
            await self.vboxmanage("controlvm", name, "poweroff")

    async def destroy_vm(self, name: str) -> bool:
        registered = name in await self.names()
        images: list[str] = []
        if registered:
            images = await self.dvd_images(name)
            await self.stop_vm(name)
            await self.unregister(name)
        target = self.removable_dir(name)
        removed = target.is_dir()
        if removed:
            log.debug("remove %s", target)
            started = time.monotonic()
            await asyncio.to_thread(shutil.rmtree, target)
            log.debug("removed %s in %.2f s", target, time.monotonic() - started)
        else:
            log.debug("no directory %s", target)
        for uuid in images:
            try:
                await self.vboxmanage("closemedium", "dvd", uuid)
            except CommandError as error:
                if "VBOX_E_OBJECT_IN_USE" not in str(error) and "is locked for reading" not in str(error):
                    raise
                log.debug("%s is in use; not closed", uuid)
        return registered or removed

    async def dvd_images(self, name: str) -> list[str]:
        text = await self.run(["VBoxManage", "showvminfo", name, "--machinereadable"], log_stdout=False)
        match = re.search(r'^CfgFile="(.*)"$', text, re.MULTILINE)
        if match is None:
            raise RuntimeError(f"VirtualBox reports no config file for the machine {name!r}")
        # The machine keeps an ejected ISO in the media registry of its config file, and holds a read
        # lock on it until it is unregistered. So the ISO can only be closed after unregistervm, which
        # deletes this file: read it first.
        tree = await asyncio.to_thread(ElementTree.parse, match[1])
        images = [
            image.attrib["uuid"]
            for image in tree.getroot().findall("./{*}Machine/{*}MediaRegistry/{*}DVDImages/{*}Image")
        ]
        log.debug("%s: DVD images %s", name, images)
        return images

    async def unregister(self, name: str) -> None:
        await self.retry_locked(name, "unregistervm", name, "--delete")

    async def retry_locked(self, name: str, *args: str, log_stdout: bool = True) -> str:
        # VirtualBox holds the machine lock for a short time after a power off or a guest reboot,
        # and a command in that window fails with VBOX_E_INVALID_OBJECT_STATE. Wait the lock out:
        # 15 attempts, 1 s apart.
        for attempt in range(14):
            try:
                return await self.run(["VBoxManage", *args], log_stdout=log_stdout)
            except CommandError as error:
                if "is locked" not in str(error) and "VBOX_E_INVALID_OBJECT_STATE" not in str(error):
                    raise
            log.debug("%s is locked; attempt %d of 15 in 1 s", name, attempt + 2)
            await asyncio.sleep(1)
        return await self.run(["VBoxManage", *args], log_stdout=log_stdout)

    async def eject_iso(self, name: str) -> None:
        text = await self.run(["VBoxManage", "showvminfo", name, "--machinereadable"], log_stdout=False)
        drive = re.search(r'^"SATA-IsEjected-(\d+)-0"=', text, re.MULTILINE)
        if drive is None:
            log.debug("%s has no DVD drive; no eject", name)
            return
        port = drive[1]
        match = re.search(rf'^"SATA-{port}-0"="(.*)"$', text, re.MULTILINE)
        if match is None or match[1] == "emptydrive":
            log.debug("%s has an empty DVD drive; no eject", name)
            return
        await self.retry_locked(
            name,
            "storageattach", name,
            "--storagectl", "SATA",
            "--port", port,
            "--device", "0",
            "--type", "dvddrive",
            "--medium", "emptydrive",
            "--forceunmount",
        )  # fmt: skip

    def removable_dir(self, name: str) -> Path:
        target = (self.directory / name).resolve()
        if target == self.templates.resolve():
            raise RuntimeError(f"Refusing to remove the templates directory {target}")
        if target.parent != self.directory.resolve():
            raise RuntimeError(f"Refusing to remove {target} outside {self.directory}")
        return target
