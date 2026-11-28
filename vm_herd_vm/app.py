import logging
import time

from jsonrpcserver import async_dispatch
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from vm_herd_vm import api

log = logging.getLogger(__name__)


def create_app(context: api.Context) -> Starlette:
    async def rpc(request: Request) -> Response:
        body = (await request.body()).decode()
        log.debug("request: %s", body)
        started = time.monotonic()
        response = await async_dispatch(
            body,
            methods={
                "list_templates": api.list_templates,
                "list_vms": api.list_vms,
                "create_vm": api.create_vm,
                "create_template": api.create_template,
                "start_vm": api.start_vm,
                "stop_vm": api.stop_vm,
                "destroy_vm": api.destroy_vm,
                "eject_iso": api.eject_iso,
                "vm_ip": api.vm_ip,
            },
            context=context,
        )
        seconds = time.monotonic() - started
        if not response:
            log.debug("no response in %.2f s", seconds)
            return Response(status_code=204)
        log.debug("response in %.2f s: %s", seconds, response)
        return Response(response, media_type="application/json")

    return Starlette(routes=[Route("/api", rpc, methods=["POST"])])
