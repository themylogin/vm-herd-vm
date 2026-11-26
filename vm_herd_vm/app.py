from jsonrpcserver import async_dispatch
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from vm_herd_vm import api


def create_app(context: api.Context) -> Starlette:
    async def rpc(request: Request) -> Response:
        response = await async_dispatch(
            (await request.body()).decode(),
            methods={
                "list_templates": api.list_templates,
                "list_vms": api.list_vms,
                "create_vm": api.create_vm,
                "start_vm": api.start_vm,
                "stop_vm": api.stop_vm,
                "destroy_vm": api.destroy_vm,
                "vm_ip": api.vm_ip,
            },
            context=context,
        )
        if not response:
            return Response(status_code=204)
        return Response(response, media_type="application/json")

    return Starlette(routes=[Route("/api", rpc, methods=["POST"])])
