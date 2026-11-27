import re

from vm_herd_vm.commands import Run


def parse_leases(text: str) -> dict[str, str]:
    leases: dict[str, str] = {}
    for ip, body in re.findall(r"^lease\s+(\S+)\s*\{(.*?)\}", text, re.MULTILINE | re.DOTALL):
        mac = re.search(r"\bhardware\s+ethernet\s+([0-9a-fA-F:]+)\s*;", body)
        if mac is not None:
            leases[mac.group(1).lower()] = ip
    return leases


class Dhcpd:
    def __init__(self, host: str, path: str, run: Run) -> None:
        self.host = host
        self.path = path
        self.run = run

    async def leases(self) -> dict[str, str]:
        return parse_leases(await self.run(["ssh", self.host, "cat", self.path], log_stdout=False))
