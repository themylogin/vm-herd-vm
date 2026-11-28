from collections.abc import Callable
import shlex

import pytest

from vm_herd_vm.vms import TemplateJson, VmJson, VmSettings

Answer = str | Exception | Callable[[list[str]], str]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class FakeRun:
    def __init__(self, answers: dict[str, Answer]) -> None:
        self.answers = answers
        self.commands: list[list[str]] = []
        self.unlogged_stdout: list[list[str]] = []

    async def __call__(self, command: list[str], log_stdout: bool = True) -> str:
        self.commands.append(command)
        if not log_stdout:
            self.unlogged_stdout.append(command)
        line = shlex.join(command)
        for prefix, answer in self.answers.items():
            if line.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                if isinstance(answer, str):
                    return answer
                return answer(command)
        return ""


class FakeVms:
    def __init__(self) -> None:
        self.templates: list[TemplateJson] = []
        self.vms: list[VmJson] = []
        self.directories: set[str] = set()
        self.calls: list[tuple[object, ...]] = []
        self.error: Exception | None = None

    def fail(self) -> None:
        if self.error is not None:
            raise self.error

    async def list_templates(self) -> list[TemplateJson]:
        return self.templates

    async def list_vms(self) -> list[VmJson]:
        return sorted(self.vms, key=lambda vm: vm["name"])

    async def create_vm(self, name: str, template: str | None, settings: VmSettings, mac: str) -> None:
        self.calls.append(("create_vm", name, template, settings.model_dump(), mac))
        self.vms.append({"name": name, "state": "poweroff", "mac": mac})
        self.fail()

    async def create_template(self, vm: str, name: str, template: object) -> None:
        self.calls.append(("create_template", vm, name, template))
        self.fail()
        self.templates.append({"name": name, "template": template})

    async def start_vm(self, name: str) -> None:
        self.calls.append(("start_vm", name))
        self.fail()

    async def stop_vm(self, name: str) -> None:
        self.calls.append(("stop_vm", name))
        self.fail()

    async def destroy_vm(self, name: str) -> bool:
        self.calls.append(("destroy_vm", name))
        self.fail()
        found = any(vm["name"] == name for vm in self.vms) or name in self.directories
        self.vms = [vm for vm in self.vms if vm["name"] != name]
        self.directories.discard(name)
        return found

    async def eject_iso(self, name: str) -> None:
        self.calls.append(("eject_iso", name))
        self.fail()


class FakeIps:
    def __init__(self) -> None:
        self.by_mac: dict[str, str] = {}
        self.error: Exception | None = None

    async def leases(self) -> dict[str, str]:
        if self.error is not None:
            raise self.error
        return self.by_mac
