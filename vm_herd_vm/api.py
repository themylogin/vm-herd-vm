from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import logging
import random

from jsonrpcserver import Error, Result, Success
from pydantic import BaseModel, ConfigDict, ValidationError

from vm_herd_vm.ips import IpProvider
from vm_herd_vm.vms import VmJson, VmProvider, VmSettings

log = logging.getLogger(__name__)


class NameParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


class CreateVmParams(VmSettings):
    name: str
    template: str | None = None


class CreateTemplateParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vm: str
    name: str
    template: object


@dataclass
class Context:
    vms: VmProvider
    ips: IpProvider


def invalid(error: ValidationError) -> Result:
    problems = [f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()]
    return Error(-32602, "; ".join(problems))


def invalid_name(name: str) -> bool:
    return not name or "/" in name or "\0" in name or name in (".", "..")


def generate_mac(used: set[str]) -> str:
    while True:
        mac = "08:00:27:" + ":".join(f"{random.randrange(256):02x}" for _ in range(3))
        if mac not in used:
            return mac


async def find_vm(context: Context, name: str) -> VmJson | None:
    for vm in await context.vms.list_vms():
        if vm["name"] == name:
            return vm
    return None


async def vm_action(
    context: Context, params: dict[str, object], action: Callable[[VmJson], Awaitable[object]]
) -> Result:
    try:
        name = NameParams.model_validate(params).name
    except ValidationError as error:
        return invalid(error)
    try:
        vm = await find_vm(context, name)
        if vm is None:
            return Error(-32602, f"No VM named {name!r}")
        return Success(await action(vm))
    except (RuntimeError, OSError) as error:
        return Error(-32000, str(error))


async def list_templates(context: Context) -> Result:
    return Success(await context.vms.list_templates())


async def list_vms(context: Context) -> Result:
    return Success(await context.vms.list_vms())


async def create_vm(context: Context, **params: object) -> Result:
    try:
        request = CreateVmParams.model_validate(params)
    except ValidationError as error:
        return invalid(error)
    name = request.name
    if invalid_name(name):
        return Error(-32602, f"Invalid VM name {name!r}")
    iso = request.iso
    if iso is not None and not iso.is_absolute():
        return Error(-32602, f"ISO path {iso} is not absolute")
    if iso is not None and not iso.is_file():
        return Error(-32602, f"No ISO file {iso}")
    try:
        if request.template is not None and request.template not in [
            template["name"] for template in await context.vms.list_templates()
        ]:
            return Error(-32602, f"No template named {request.template!r}")
        vms = await context.vms.list_vms()
        if any(vm["name"] == name for vm in vms):
            return Error(-32602, f"VM {name!r} exists")
        used = {vm["mac"] for vm in vms if vm["mac"] is not None} | set(await context.ips.leases())
        mac = generate_mac(used)
        log.debug("MAC %s for %s; %d MACs in use", mac, name, len(used))
        await context.vms.create_vm(name, request.template, request, mac)
        return Success(await find_vm(context, name))
    except (RuntimeError, OSError) as error:
        return Error(-32000, str(error))


async def create_template(context: Context, **params: object) -> Result:
    try:
        request = CreateTemplateParams.model_validate(params)
    except ValidationError as error:
        return invalid(error)
    if invalid_name(request.name):
        return Error(-32602, f"Invalid template name {request.name!r}")
    try:
        if request.name in [template["name"] for template in await context.vms.list_templates()]:
            return Error(-32602, f"Template {request.name!r} exists")
        vm = await find_vm(context, request.vm)
        if vm is None:
            return Error(-32602, f"No VM named {request.vm!r}")
        if vm["state"] not in {"poweroff", "aborted"}:
            return Error(-32602, f"VM {request.vm!r} is {vm['state']}; power it off first")
        await context.vms.create_template(request.vm, request.name, request.template)
        return Success(None)
    except (RuntimeError, OSError) as error:
        return Error(-32000, str(error))


async def start_vm(context: Context, **params: object) -> Result:
    async def start(vm: VmJson) -> None:
        await context.vms.start_vm(vm["name"])

    return await vm_action(context, params, start)


async def stop_vm(context: Context, **params: object) -> Result:
    async def stop(vm: VmJson) -> None:
        await context.vms.stop_vm(vm["name"])

    return await vm_action(context, params, stop)


async def destroy_vm(context: Context, **params: object) -> Result:
    try:
        name = NameParams.model_validate(params).name
    except ValidationError as error:
        return invalid(error)
    try:
        destroyed = await context.vms.destroy_vm(name)
    except (RuntimeError, OSError) as error:
        return Error(-32000, str(error))
    if not destroyed:
        return Error(-32602, f"No VM named {name!r}")
    return Success(None)


async def eject_iso(context: Context, **params: object) -> Result:
    async def eject(vm: VmJson) -> None:
        await context.vms.eject_iso(vm["name"])

    return await vm_action(context, params, eject)


async def vm_ip(context: Context, **params: object) -> Result:
    async def lookup(vm: VmJson) -> str | None:
        if vm["mac"] is None:
            return None
        return (await context.ips.leases()).get(vm["mac"])

    return await vm_action(context, params, lookup)
