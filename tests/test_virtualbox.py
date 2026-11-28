import asyncio
import logging
from pathlib import Path
import re
import shutil

import pytest

from tests.conftest import Answer, FakeRun
from vm_herd_vm.commands import CommandError
from vm_herd_vm.virtualbox import VirtualBox
from vm_herd_vm.vms import VmSettings

SETTINGS = VmSettings(
    os_type="Debian_64", cpus=4, memory=6144, disks=3, disk_size=16, bridge_adapter="enp3s0", efi=True
)
BUILD_RUNNING = 'name="build"\nVMState="running"\nmacaddress1="080027A1B2C3"\n'


def box(tmp_path: Path, answers: dict[str, Answer]) -> tuple[VirtualBox, FakeRun]:
    directory = tmp_path / "vms"
    templates = directory / "Templates"
    templates.mkdir(parents=True)
    run = FakeRun(answers)
    return VirtualBox(directory, templates, run), run


def mkdir(path: Path) -> Answer:
    def answer(command: list[str]) -> str:
        path.mkdir()
        return ""

    return answer


def locked() -> CommandError:
    return CommandError(["VBoxManage"], 1, "", "VBoxManage: error: VBOX_E_INVALID_OBJECT_STATE (0x80bb0007)")


VBOX_WITHOUT_DVD = (
    '<VirtualBox xmlns="http://www.virtualbox.org/" version="1.19-linux">'
    '<Machine name="build"><MediaRegistry><HardDisks/></MediaRegistry></Machine></VirtualBox>'
)
VBOX_WITH_ISO = (
    '<VirtualBox xmlns="http://www.virtualbox.org/" version="1.19-linux"><Machine name="build"><MediaRegistry>'
    '<HardDisks/><DVDImages><Image uuid="{3f2a-iso}" location="/home/themylogin/iso/TrueNAS-25.10.iso"/>'
    "</DVDImages></MediaRegistry></Machine></VirtualBox>"
)


def with_state(state: str) -> str:
    return f'VMState="{state}"\nmacaddress1="080027000001"\n'


def expected_create(directory: Path, mac: str, firmware: str, disks: list[list[str]]) -> list[list[str]]:
    return [
        f"VBoxManage createvm --name build --ostype Debian_64 --register --basefolder {directory}".split(),
        (
            "VBoxManage modifyvm build --cpus 4 --memory 6144 --nic1 bridged --bridgeadapter1 enp3s0"
            f" --macaddress1 {mac} --cableconnected1 on --boot1 dvd --boot2 disk --boot3 none --boot4 none"
            f" --audio-enabled off --firmware {firmware}"
        ).split(),
        "VBoxManage storagectl build --name SATA --add sata --controller IntelAhci --portcount 4 --bootable on".split(),
        *disks,
    ]


def blank_disk(directory: Path, index: int) -> list[list[str]]:
    vdi = directory / "build" / f"disk{index}.vdi"
    return [
        f"VBoxManage createmedium disk --filename {vdi} --size 16384".split(),
        f"VBoxManage storageattach build --storagectl SATA --port {index} --device 0 --type hdd --medium {vdi}".split(),
    ]


def assert_timed(message: str, head: str) -> None:
    assert re.fullmatch(re.escape(head) + r" in \d+\.\d\d s", message)


def template(virtualbox: VirtualBox, name: str, text: str) -> None:
    (virtualbox.templates / name).mkdir()
    (virtualbox.templates / name / "template.yaml").write_text(text)


@pytest.mark.anyio
async def test_list_templates_returns_the_parsed_template_files_sorted_by_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, _ = box(tmp_path, {})
    template(virtualbox, "Ubuntu-CLI", "cpus: 2\n")
    template(virtualbox, "TrueNAS-25.10", "cpus: 4\ndisks: 6\n")
    (virtualbox.templates / "Blank").mkdir()
    (virtualbox.templates / "README").write_text("")

    assert await virtualbox.list_templates() == [
        {"name": "TrueNAS-25.10", "template": {"cpus": 4, "disks": 6}},
        {"name": "Ubuntu-CLI", "template": {"cpus": 2}},
    ]
    assert caplog.messages == [
        f"read {virtualbox.templates}/TrueNAS-25.10/template.yaml",
        f"read {virtualbox.templates}/Ubuntu-CLI/template.yaml",
    ]


@pytest.mark.anyio
async def test_list_templates_fails_on_a_broken_template_file(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})
    template(virtualbox, "TrueNAS-25.10", "cpus: [\n")

    with pytest.raises(RuntimeError, match="TrueNAS-25.10/template.yaml is not valid YAML"):
        await virtualbox.list_templates()


@pytest.mark.anyio
async def test_list_templates_of_a_missing_directory_is_empty(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})
    virtualbox.templates.rmdir()

    assert await virtualbox.list_templates() == []


@pytest.mark.anyio
async def test_list_vms_reads_state_and_mac_of_each_machine_sorted_by_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"web" {u1}\n"build" {u2}\n',
            "VBoxManage showvminfo web": with_state("poweroff"),
            "VBoxManage showvminfo build": BUILD_RUNNING,
        },
    )

    assert await virtualbox.list_vms() == [
        {"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"},
        {"name": "web", "state": "poweroff", "mac": "08:00:27:00:00:01"},
    ]
    assert run.commands == [
        ["VBoxManage", "list", "vms"],
        ["VBoxManage", "showvminfo", "web", "--machinereadable"],
        ["VBoxManage", "showvminfo", "build", "--machinereadable"],
    ]
    assert run.unlogged_stdout == run.commands[1:]
    assert caplog.messages == [
        "web: state poweroff, mac 08:00:27:00:00:01",
        "build: state running, mac 08:00:27:a1:b2:c3",
    ]


@pytest.mark.anyio
async def test_machine_without_macaddress1_has_no_mac(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, _ = box(
        tmp_path, {"VBoxManage list vms": '"build" {u}\n', "VBoxManage showvminfo": 'VMState="poweroff"\n'}
    )

    assert await virtualbox.list_vms() == [{"name": "build", "state": "poweroff", "mac": None}]
    assert caplog.messages == ["build: state poweroff, mac None"]


@pytest.mark.anyio
async def test_machine_without_state_fails(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {"VBoxManage list vms": '"build" {u}\n', "VBoxManage showvminfo": 'name="build"\n'})

    with pytest.raises(RuntimeError, match="no state for the machine 'build'"):
        await virtualbox.list_vms()


@pytest.mark.anyio
async def test_list_vms_waits_out_the_lock_of_a_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    sleeps: list[float] = []

    async def sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    attempts: list[list[str]] = []

    def read_build(command: list[str]) -> str:
        attempts.append(command)
        if len(attempts) == 1:
            raise locked()
        return BUILD_RUNNING

    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"web" {u1}\n"build" {u2}\n',
            "VBoxManage showvminfo web": with_state("poweroff"),
            "VBoxManage showvminfo build": read_build,
        },
    )

    assert await virtualbox.list_vms() == [
        {"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"},
        {"name": "web", "state": "poweroff", "mac": "08:00:27:00:00:01"},
    ]
    assert run.commands == [
        ["VBoxManage", "list", "vms"],
        ["VBoxManage", "showvminfo", "web", "--machinereadable"],
        ["VBoxManage", "showvminfo", "build", "--machinereadable"],
        ["VBoxManage", "showvminfo", "build", "--machinereadable"],
    ]
    assert run.unlogged_stdout == run.commands[1:]
    assert sleeps == [1]
    assert caplog.messages == [
        "web: state poweroff, mac 08:00:27:00:00:01",
        "build is locked; attempt 2 of 15 in 1 s",
        "build: state running, mac 08:00:27:a1:b2:c3",
    ]


@pytest.mark.anyio
async def test_list_vms_fails_when_the_lock_outlasts_15_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def sleep(delay: float) -> None:
        pass

    monkeypatch.setattr(asyncio, "sleep", sleep)
    virtualbox, run = box(tmp_path, {"VBoxManage list vms": '"build" {u}\n', "VBoxManage showvminfo": locked()})

    with pytest.raises(CommandError, match="VBOX_E_INVALID_OBJECT_STATE"):
        await virtualbox.list_vms()

    assert run.commands[1:] == [["VBoxManage", "showvminfo", "build", "--machinereadable"]] * 15


@pytest.mark.anyio
async def test_list_vms_fails_at_once_on_another_read_error(tmp_path: Path) -> None:
    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": CommandError(
                ["VBoxManage"], 1, "", "VBoxManage: error: Details: code VBOX_E_OBJECT_NOT_FOUND (0x80bb0001)"
            ),
        },
    )

    with pytest.raises(CommandError, match="VBOX_E_OBJECT_NOT_FOUND"):
        await virtualbox.list_vms()

    assert run.commands[1:] == [["VBoxManage", "showvminfo", "build", "--machinereadable"]]


@pytest.mark.anyio
async def test_start_vm_waits_out_the_lock_of_the_state_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def sleep(delay: float) -> None:
        pass

    monkeypatch.setattr(asyncio, "sleep", sleep)
    attempts: list[list[str]] = []

    def read_build(command: list[str]) -> str:
        attempts.append(command)
        if len(attempts) == 1:
            raise CommandError(["VBoxManage"], 1, "", "VBoxManage: error: The machine 'build' is locked")
        return with_state("poweroff")

    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": read_build})

    await virtualbox.start_vm("build")

    assert run.commands == [
        ["VBoxManage", "showvminfo", "build", "--machinereadable"],
        ["VBoxManage", "showvminfo", "build", "--machinereadable"],
        ["VBoxManage", "startvm", "build", "--type", "headless"],
    ]


@pytest.mark.anyio
async def test_create_vm_runs_the_efi_sequence_with_blank_disks(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {})
    run.answers["VBoxManage createvm"] = mkdir(virtualbox.directory / "build")
    (virtualbox.templates / "Blank").mkdir()

    await virtualbox.create_vm("build", "Blank", SETTINGS, "08:00:27:a1:b2:c3")

    disks = [command for index in (1, 2, 3) for command in blank_disk(virtualbox.directory, index)]
    assert run.commands == expected_create(virtualbox.directory, "080027a1b2c3", "efi64", disks)


@pytest.mark.anyio
async def test_create_vm_with_efi_off_uses_bios_firmware(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {})
    run.answers["VBoxManage createvm"] = mkdir(virtualbox.directory / "build")
    (virtualbox.templates / "Blank").mkdir()

    await virtualbox.create_vm("build", "Blank", SETTINGS.model_copy(update={"efi": False}), "08:00:27:a1:b2:c3")

    assert run.commands[1][-2:] == ["--firmware", "bios"]


@pytest.mark.anyio
async def test_create_vm_copies_the_template_disk_with_a_new_uuid(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(tmp_path, {})
    run.answers["VBoxManage createvm"] = mkdir(virtualbox.directory / "build")
    template = virtualbox.templates / "Ubuntu-CLI"
    template.mkdir()
    (template / "disk1.vdi").write_bytes(b"template disk")

    await virtualbox.create_vm("build", "Ubuntu-CLI", SETTINGS.model_copy(update={"disks": 2}), "08:00:27:a1:b2:c3")

    vdi1 = virtualbox.directory / "build" / "disk1.vdi"
    disk1 = [
        f"VBoxManage createmedium disk --filename {vdi1} --size 16384".split(),
        f"VBoxManage closemedium disk {vdi1}".split(),
        f"VBoxManage internalcommands sethduuid {vdi1}".split(),
        f"VBoxManage storageattach build --storagectl SATA --port 1 --device 0 --type hdd --medium {vdi1}".split(),
    ]
    assert run.commands[3:] == disk1 + blank_disk(virtualbox.directory, 2)
    assert run.commands[2][-4:-2] == ["--portcount", "3"]
    assert (virtualbox.directory / "build" / "disk1.vdi").read_bytes() == b"template disk"
    assert not (virtualbox.directory / "build" / "disk2.vdi").exists()
    vdi2 = virtualbox.directory / "build" / "disk2.vdi"
    copy, copied, blank = caplog.messages
    assert copy == f"copy {template}/disk1.vdi to {vdi1}"
    assert_timed(copied, f"copied {template}/disk1.vdi to {vdi1}")
    assert blank == f"no {template}/disk2.vdi; {vdi2} stays blank"


@pytest.mark.anyio
async def test_create_vm_without_a_template_makes_blank_disks(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    virtualbox, run = box(tmp_path, {})
    run.answers["VBoxManage createvm"] = mkdir(virtualbox.directory / "build")

    await virtualbox.create_vm("build", None, SETTINGS, "08:00:27:a1:b2:c3")

    disks = [command for index in (1, 2, 3) for command in blank_disk(virtualbox.directory, index)]
    assert run.commands == expected_create(virtualbox.directory, "080027a1b2c3", "efi64", disks)
    assert caplog.messages == [
        f"no template; {virtualbox.directory}/build/disk1.vdi stays blank",
        f"no template; {virtualbox.directory}/build/disk2.vdi stays blank",
        f"no template; {virtualbox.directory}/build/disk3.vdi stays blank",
    ]


@pytest.mark.anyio
async def test_create_vm_attaches_the_iso_after_the_disks(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {})
    run.answers["VBoxManage createvm"] = mkdir(virtualbox.directory / "build")
    (virtualbox.templates / "Blank").mkdir()
    settings = SETTINGS.model_copy(update={"iso": Path("/home/themylogin/iso/TrueNAS-25.10.iso")})

    await virtualbox.create_vm("build", "Blank", settings, "08:00:27:a1:b2:c3")

    disks = [command for index in (1, 2, 3) for command in blank_disk(virtualbox.directory, index)]
    dvd = (
        "VBoxManage storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive"
        " --medium /home/themylogin/iso/TrueNAS-25.10.iso"
    ).split()
    assert run.commands == expected_create(virtualbox.directory, "080027a1b2c3", "efi64", [*disks, dvd])


@pytest.mark.anyio
async def test_create_vm_refuses_an_existing_directory(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {})
    (virtualbox.directory / "build").mkdir()

    with pytest.raises(RuntimeError, match=f"Directory {virtualbox.directory}/build exists"):
        await virtualbox.create_vm("build", "Blank", SETTINGS, "08:00:27:a1:b2:c3")

    assert run.commands == []


@pytest.mark.anyio
async def test_create_template_copies_the_disks_and_writes_the_template_file_last(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(tmp_path, {})
    build = virtualbox.directory / "build"
    build.mkdir()
    (build / "disk1.vdi").write_bytes(b"disk one")
    (build / "disk2.vdi").write_bytes(b"disk two")
    (build / "disk4.vdi").write_bytes(b"disk four")

    await virtualbox.create_template("build", "Ubuntu-CLI", {"cpus": 2, "disks": 6})

    target = virtualbox.templates / "Ubuntu-CLI"
    assert (target / "disk1.vdi").read_bytes() == b"disk one"
    assert (target / "disk2.vdi").read_bytes() == b"disk two"
    assert not (target / "disk4.vdi").exists()
    assert run.commands == []
    assert await virtualbox.list_templates() == [{"name": "Ubuntu-CLI", "template": {"cpus": 2, "disks": 6}}]
    copy1, copied1, copy2, copied2, stop, write, read = caplog.messages
    assert copy1 == f"copy {build}/disk1.vdi to {target}/disk1.vdi"
    assert_timed(copied1, f"copied {build}/disk1.vdi to {target}/disk1.vdi")
    assert copy2 == f"copy {build}/disk2.vdi to {target}/disk2.vdi"
    assert_timed(copied2, f"copied {build}/disk2.vdi to {target}/disk2.vdi")
    assert stop == f"no {build}/disk3.vdi; 2 disks copied"
    assert write == f"write {target}/template.yaml"
    assert read == f"read {target}/template.yaml"


@pytest.mark.anyio
async def test_create_template_refuses_an_existing_directory(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})
    (virtualbox.templates / "Blank").mkdir()
    (virtualbox.templates / "Blank" / "disk1.vdi").write_bytes(b"blank disk")

    with pytest.raises(RuntimeError, match=f"Directory {virtualbox.templates}/Blank exists"):
        await virtualbox.create_template("build", "Blank", {"cpus": 2})

    assert [path.name for path in (virtualbox.templates / "Blank").iterdir()] == ["disk1.vdi"]
    assert (virtualbox.templates / "Blank" / "disk1.vdi").read_bytes() == b"blank disk"


@pytest.mark.anyio
async def test_create_template_creates_a_missing_templates_directory(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})
    virtualbox.templates.rmdir()

    await virtualbox.create_template("build", "Ubuntu-CLI", {"cpus": 2})

    assert await virtualbox.list_templates() == [{"name": "Ubuntu-CLI", "template": {"cpus": 2}}]


@pytest.mark.anyio
async def test_create_template_removes_the_directory_when_a_copy_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, _ = box(tmp_path, {})
    build = virtualbox.directory / "build"
    build.mkdir()
    (build / "disk1.vdi").write_bytes(b"disk one")
    (build / "disk2.vdi").write_bytes(b"disk two")
    copyfile = shutil.copyfile

    def failing_copyfile(source: Path, target: Path) -> object:
        if source.name == "disk2.vdi":
            raise OSError("No space left on device")
        return copyfile(source, target)

    monkeypatch.setattr(shutil, "copyfile", failing_copyfile)

    with pytest.raises(OSError, match="No space left on device"):
        await virtualbox.create_template("build", "Ubuntu-CLI", {"cpus": 2})

    assert not (virtualbox.templates / "Ubuntu-CLI").exists()
    assert caplog.messages[-1] == f"remove {virtualbox.templates}/Ubuntu-CLI"


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["poweroff", "aborted", "saved"])
async def test_start_vm_starts_a_stopped_machine(tmp_path: Path, state: str) -> None:
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": with_state(state)})

    await virtualbox.start_vm("build")

    assert run.commands[-1] == ["VBoxManage", "startvm", "build", "--type", "headless"]


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["running", "paused"])
async def test_start_vm_leaves_other_states_alone(tmp_path: Path, state: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": with_state(state)})

    await virtualbox.start_vm("build")

    assert run.commands == [["VBoxManage", "showvminfo", "build", "--machinereadable"]]
    assert caplog.messages[-1] == f"build is {state}; no start"


@pytest.mark.anyio
async def test_stop_vm_powers_off_a_running_machine(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": BUILD_RUNNING})

    await virtualbox.stop_vm("build")

    assert run.commands[-1] == ["VBoxManage", "controlvm", "build", "poweroff"]


@pytest.mark.anyio
async def test_stop_vm_leaves_a_stopped_machine_alone(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": with_state("poweroff")})

    await virtualbox.stop_vm("build")

    assert run.commands == [["VBoxManage", "showvminfo", "build", "--machinereadable"]]
    assert caplog.messages[-1] == "build is poweroff; no power off"


@pytest.mark.anyio
async def test_destroy_vm_waits_out_the_lock_and_removes_the_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    sleeps: list[float] = []

    async def sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    attempts: list[list[str]] = []

    def unregister(command: list[str]) -> str:
        attempts.append(command)
        if len(attempts) == 1:
            raise locked()
        return ""

    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'{BUILD_RUNNING}CfgFile="{tmp_path}/vms/build/build.vbox"\n',
            "VBoxManage unregistervm": unregister,
        },
    )
    (virtualbox.directory / "build").mkdir()
    (virtualbox.directory / "build" / "build.vbox").write_text(VBOX_WITHOUT_DVD)

    assert await virtualbox.destroy_vm("build") is True

    assert run.commands[3:] == [
        ["VBoxManage", "controlvm", "build", "poweroff"],
        ["VBoxManage", "unregistervm", "build", "--delete"],
        ["VBoxManage", "unregistervm", "build", "--delete"],
    ]
    assert sleeps == [1]
    assert caplog.messages.count("build is locked; attempt 2 of 15 in 1 s") == 1
    assert not (virtualbox.directory / "build").exists()


@pytest.mark.anyio
async def test_destroy_vm_fails_at_once_on_another_error(tmp_path: Path) -> None:
    error = CommandError(["VBoxManage"], 1, "", "VBoxManage: error: VBOX_E_FILE_ERROR")
    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'{with_state("poweroff")}CfgFile="{tmp_path}/build.vbox"\n',
            "VBoxManage unregistervm": error,
        },
    )
    (tmp_path / "build.vbox").write_text(VBOX_WITHOUT_DVD)

    with pytest.raises(CommandError, match="VBOX_E_FILE_ERROR"):
        await virtualbox.destroy_vm("build")

    assert len([command for command in run.commands if command[1] == "unregistervm"]) == 1


@pytest.mark.anyio
async def test_destroy_vm_removes_a_leftover_directory(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, run = box(tmp_path, {})
    (virtualbox.directory / "build").mkdir()

    assert await virtualbox.destroy_vm("build") is True

    assert run.commands == [["VBoxManage", "list", "vms"]]
    assert not (virtualbox.directory / "build").exists()
    remove, removed = caplog.messages
    assert remove == f"remove {virtualbox.directory}/build"
    assert_timed(removed, f"removed {virtualbox.directory}/build")


@pytest.mark.anyio
async def test_destroy_vm_logs_a_missing_directory(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    virtualbox, _ = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'{with_state("poweroff")}CfgFile="{tmp_path}/build.vbox"\n',
        },
    )
    (tmp_path / "build.vbox").write_text(VBOX_WITHOUT_DVD)

    assert await virtualbox.destroy_vm("build") is True

    assert caplog.messages[-1] == f"no directory {virtualbox.directory}/build"


@pytest.mark.anyio
async def test_destroy_vm_reports_nothing_to_destroy(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})

    assert await virtualbox.destroy_vm("nope") is False


@pytest.mark.anyio
async def test_destroy_vm_refuses_the_templates_directory(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})

    with pytest.raises(RuntimeError, match="templates directory .*Templates"):
        await virtualbox.destroy_vm("Templates")

    assert virtualbox.templates.is_dir()


@pytest.mark.anyio
async def test_destroy_vm_refuses_a_symlink_out_of_the_directory(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {})
    home = tmp_path / "home"
    home.mkdir()
    (home / "keep").write_text("")
    (virtualbox.directory / "build").symlink_to(home)

    with pytest.raises(RuntimeError, match=f"Refusing to remove {home} outside"):
        await virtualbox.destroy_vm("build")

    assert (home / "keep").exists()


@pytest.mark.anyio
async def test_dvd_images_reads_the_media_registry_of_the_config_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    (tmp_path / "build.vbox").write_text(VBOX_WITH_ISO)
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": f'VMState="poweroff"\nCfgFile="{tmp_path}/build.vbox"\n'})

    assert await virtualbox.dvd_images("build") == ["{3f2a-iso}"]

    assert run.unlogged_stdout == ["VBoxManage showvminfo build --machinereadable".split()]
    assert caplog.messages == ["build: DVD images ['{3f2a-iso}']"]


@pytest.mark.anyio
async def test_dvd_images_of_a_machine_without_dvd(tmp_path: Path) -> None:
    (tmp_path / "build.vbox").write_text(VBOX_WITHOUT_DVD)
    virtualbox, _ = box(tmp_path, {"VBoxManage showvminfo": f'VMState="poweroff"\nCfgFile="{tmp_path}/build.vbox"\n'})

    assert await virtualbox.dvd_images("build") == []


@pytest.mark.anyio
async def test_dvd_images_without_a_config_file_fails(tmp_path: Path) -> None:
    virtualbox, _ = box(tmp_path, {"VBoxManage showvminfo": 'VMState="poweroff"\n'})

    with pytest.raises(RuntimeError, match="VirtualBox reports no config file for the machine 'build'"):
        await virtualbox.dvd_images("build")


@pytest.mark.anyio
async def test_destroy_vm_closes_the_iso_after_the_unregister(tmp_path: Path) -> None:
    virtualbox, run = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'VMState="poweroff"\nCfgFile="{tmp_path}/vms/build/build.vbox"\n',
        },
    )
    (virtualbox.directory / "build").mkdir()
    (virtualbox.directory / "build" / "build.vbox").write_text(VBOX_WITH_ISO)

    assert await virtualbox.destroy_vm("build") is True

    assert run.commands[-2:] == [
        "VBoxManage unregistervm build --delete".split(),
        "VBoxManage closemedium dvd {3f2a-iso}".split(),
    ]
    assert not (virtualbox.directory / "build").exists()


@pytest.mark.anyio
async def test_destroy_vm_leaves_an_iso_that_another_machine_holds(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    locked_for_reading = CommandError(
        ["VBoxManage"], 1, "", "VBoxManage: error: Medium '{3f2a-iso}' is locked for reading by another task"
    )
    virtualbox, _ = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'VMState="poweroff"\nCfgFile="{tmp_path}/vms/build/build.vbox"\n',
            "VBoxManage closemedium": locked_for_reading,
        },
    )
    (virtualbox.directory / "build").mkdir()
    (virtualbox.directory / "build" / "build.vbox").write_text(VBOX_WITH_ISO)

    assert await virtualbox.destroy_vm("build") is True

    assert not (virtualbox.directory / "build").exists()
    assert caplog.messages[-1] == "{3f2a-iso} is in use; not closed"


@pytest.mark.anyio
async def test_destroy_vm_fails_when_the_close_fails(tmp_path: Path) -> None:
    virtualbox, _ = box(
        tmp_path,
        {
            "VBoxManage list vms": '"build" {u}\n',
            "VBoxManage showvminfo": f'VMState="poweroff"\nCfgFile="{tmp_path}/vms/build/build.vbox"\n',
            "VBoxManage closemedium": CommandError(["VBoxManage"], 1, "", "VBoxManage: error: VBOX_E_FILE_ERROR"),
        },
    )
    (virtualbox.directory / "build").mkdir()
    (virtualbox.directory / "build" / "build.vbox").write_text(VBOX_WITH_ISO)

    with pytest.raises(CommandError, match="VBOX_E_FILE_ERROR"):
        await virtualbox.destroy_vm("build")

    assert not (virtualbox.directory / "build").exists()


DVD_WITH_ISO = (
    'VMState="running"\n"SATA-1-0"="/vms/build/disk1.vdi"\n'
    '"SATA-4-0"="/home/themylogin/iso/TrueNAS-25.10.iso"\n"SATA-IsEjected-4-0"="off"\n'
)
EJECT = (
    "VBoxManage storageattach build --storagectl SATA --port 4 --device 0 --type dvddrive"
    " --medium emptydrive --forceunmount"
)


@pytest.mark.anyio
async def test_eject_iso_empties_the_drive_and_keeps_the_iso_open(tmp_path: Path) -> None:
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": DVD_WITH_ISO})

    await virtualbox.eject_iso("build")

    assert run.commands == ["VBoxManage showvminfo build --machinereadable".split(), EJECT.split()]
    assert run.unlogged_stdout == [run.commands[0]]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("info", "message"),
    [
        (
            'VMState="running"\n"SATA-4-0"="emptydrive"\n"SATA-IsEjected-4-0"="off"\n',
            "build has an empty DVD drive; no eject",
        ),
        ('VMState="running"\n"SATA-1-0"="/vms/build/disk1.vdi"\n', "build has no DVD drive; no eject"),
    ],
)
async def test_eject_iso_without_an_iso_runs_no_command(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, info: str, message: str
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": info})

    await virtualbox.eject_iso("build")

    assert run.commands == ["VBoxManage showvminfo build --machinereadable".split()]
    assert caplog.messages == [message]


@pytest.mark.anyio
async def test_eject_iso_waits_out_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm.virtualbox")
    sleeps: list[float] = []

    async def sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    attempts: list[list[str]] = []

    def eject(command: list[str]) -> str:
        attempts.append(command)
        if len(attempts) == 1:
            raise locked()
        return ""

    virtualbox, run = box(tmp_path, {"VBoxManage showvminfo": DVD_WITH_ISO, "VBoxManage storageattach": eject})

    await virtualbox.eject_iso("build")

    assert run.commands[1:] == [EJECT.split(), EJECT.split()]
    assert sleeps == [1]
    assert caplog.messages == ["build is locked; attempt 2 of 15 in 1 s"]
