import pytest

from tests.conftest import FakeRun
from vm_herd_vm.dhcpd import Dhcpd, parse_leases

LEASES = """\
# The format of this file is documented in the dhcpd.leases(5) manual page.
server-duid "\\000\\001\\000\\001";

lease 192.168.0.41 {
  starts 4 2026/11/26 09:00:00;
  ends 4 2026/11/26 21:00:00;
  binding state active;
  hardware ethernet 08:00:27:A1:B2:C3;
}
lease 192.168.0.43 {
  starts 4 2026/11/26 10:00:00;
  binding state active;
}
lease 192.168.0.42 {
  starts 4 2026/11/26 11:00:00;
  hardware ethernet 08:00:27:a1:b2:c3;
  client-hostname "build";
}
lease 192.168.0.44 {
  hardware ethernet 52:54:00:00:00:01;
}
"""


def test_later_block_wins_and_macs_compare_in_lower_case() -> None:
    assert parse_leases(LEASES) == {"08:00:27:a1:b2:c3": "192.168.0.42", "52:54:00:00:00:01": "192.168.0.44"}


def test_block_without_a_mac_does_not_count() -> None:
    assert "192.168.0.43" not in parse_leases(LEASES).values()


def test_one_line_blocks_parse() -> None:
    text = "lease 192.168.0.41 { hardware ethernet 08:00:27:A1:B2:C3; }\n"
    text += "lease 192.168.0.42 { hardware ethernet 08:00:27:a1:b2:c3; }\n"

    assert parse_leases(text) == {"08:00:27:a1:b2:c3": "192.168.0.42"}


@pytest.mark.anyio
async def test_leases_are_read_over_ssh() -> None:
    run = FakeRun({"ssh": LEASES})

    leases = await Dhcpd("themylogin@192.168.0.1", "/var/lib/dhcp/dhcpd.leases", run).leases()

    assert run.commands == [["ssh", "themylogin@192.168.0.1", "cat", "/var/lib/dhcp/dhcpd.leases"]]
    assert run.unlogged_stdout == run.commands
    assert leases["08:00:27:a1:b2:c3"] == "192.168.0.42"
