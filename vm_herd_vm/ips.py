from typing import Protocol


class IpProvider(Protocol):
    async def leases(self) -> dict[str, str]: ...
