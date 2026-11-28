from pathlib import Path
from typing import Protocol, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class VmJson(TypedDict):
    name: str
    state: str
    mac: str | None


class TemplateJson(TypedDict):
    name: str
    template: object


class VmSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    os_type: str
    cpus: int = Field(ge=1)
    memory: int = Field(ge=1)
    disks: int = Field(ge=1)
    disk_size: int = Field(ge=1)
    bridge_adapter: str
    efi: bool
    iso: Path | None = None


class VmProvider(Protocol):
    async def list_templates(self) -> list[TemplateJson]: ...

    async def list_vms(self) -> list[VmJson]: ...

    async def create_vm(self, name: str, template: str | None, settings: VmSettings, mac: str) -> None: ...

    async def create_template(self, vm: str, name: str, template: object) -> None: ...

    async def start_vm(self, name: str) -> None: ...

    async def stop_vm(self, name: str) -> None: ...

    async def destroy_vm(self, name: str) -> bool: ...

    async def eject_iso(self, name: str) -> None: ...
