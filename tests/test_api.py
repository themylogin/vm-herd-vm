import logging
from pathlib import Path
import random
import re
from typing import Any

import pytest
from starlette.testclient import TestClient

from tests.conftest import FakeIps, FakeVms
from vm_herd_vm.api import Context
from vm_herd_vm.app import create_app
from vm_herd_vm.commands import CommandError

CREATE = {
    "name": "build",
    "template": "Ubuntu-CLI",
    "os_type": "Debian_64",
    "cpus": 4,
    "memory": 6144,
    "disks": 6,
    "disk_size": 16,
    "bridge_adapter": "enp3s0",
    "efi": True,
}


def client(vms: FakeVms, ips: FakeIps) -> TestClient:
    return TestClient(create_app(Context(vms, ips)))


def call(test_client: TestClient, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "id": 1}
    if params is not None:
        body["params"] = params
    response: dict[str, Any] = test_client.post("/api", json=body).json()
    return response


def error(response: dict[str, Any]) -> tuple[int, str]:
    return response["error"]["code"], response["error"]["message"]


def vms_with_build() -> FakeVms:
    vms = FakeVms()
    vms.templates = [
        {"name": "TrueNAS-25.10", "template": {"cpus": 4}},
        {"name": "Ubuntu-CLI", "template": {"cpus": 2}},
    ]
    vms.vms = [{"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"}]
    return vms


def test_unknown_method() -> None:
    response = call(client(FakeVms(), FakeIps()), "nope")

    assert error(response)[0] == -32601


def test_body_that_is_not_json() -> None:
    response = client(FakeVms(), FakeIps()).post("/api", content="hello").json()

    assert error(response)[0] == -32700


def test_notification_gets_no_body() -> None:
    response = client(FakeVms(), FakeIps()).post("/api", json={"jsonrpc": "2.0", "method": "list_vms"})

    assert response.status_code == 204


def app_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == "vm_herd_vm.app"]


def test_request_and_response_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    response = client(vms_with_build(), FakeIps()).post(
        "/api", content='{"jsonrpc": "2.0", "id": 1, "method": "list_vms"}'
    )

    request_line, response_line = app_lines(caplog)
    assert request_line == 'request: {"jsonrpc": "2.0", "id": 1, "method": "list_vms"}'
    logged = re.fullmatch(r"response in \d+\.\d\d s: (.*)", response_line)
    assert logged is not None
    assert logged[1] == response.text


def test_failed_call_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    vms = vms_with_build()
    vms.error = RuntimeError("VBoxManage: error: The machine is already locked")

    call(client(vms, FakeIps()), "start_vm", {"name": "build"})

    response_line = app_lines(caplog)[1]
    assert "-32000" in response_line
    assert "already locked" in response_line


def test_notification_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    client(FakeVms(), FakeIps()).post("/api", content='{"jsonrpc": "2.0", "method": "list_vms"}')

    assert re.fullmatch(r"no response in \d+\.\d\d s", app_lines(caplog)[1])


def test_list_templates() -> None:
    response = call(client(vms_with_build(), FakeIps()), "list_templates")

    assert response == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": [{"name": "TrueNAS-25.10", "template": {"cpus": 4}}, {"name": "Ubuntu-CLI", "template": {"cpus": 2}}],
    }


def test_list_vms() -> None:
    vms = vms_with_build()
    vms.vms.append({"name": "web", "state": "poweroff", "mac": None})

    response = call(client(vms, FakeIps()), "list_vms")

    assert response["result"] == [
        {"name": "build", "state": "running", "mac": "08:00:27:a1:b2:c3"},
        {"name": "web", "state": "poweroff", "mac": None},
    ]


def test_wrong_param_type_names_the_param() -> None:
    response = call(client(vms_with_build(), FakeIps()), "start_vm", {"name": 5})

    code, message = error(response)
    assert code == -32602
    assert "name" in message


def test_start_vm_of_an_unknown_machine() -> None:
    response = call(client(vms_with_build(), FakeIps()), "start_vm", {"name": "nope"})

    code, message = error(response)
    assert code == -32602
    assert "nope" in message


def test_start_vm_calls_the_provider() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "start_vm", {"name": "build"})

    assert response == {"jsonrpc": "2.0", "id": 1, "result": None}
    assert vms.calls == [("start_vm", "build")]


def test_provider_failure_becomes_a_server_error() -> None:
    vms = vms_with_build()
    vms.error = CommandError(
        ["VBoxManage", "startvm", "build"], 1, "", "VBoxManage: error: The machine is already locked"
    )

    response = call(client(vms, FakeIps()), "start_vm", {"name": "build"})

    code, message = error(response)
    assert code == -32000
    assert "VBoxManage startvm build" in message
    assert "already locked" in message


def test_stop_vm_calls_the_provider() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "stop_vm", {"name": "build"})

    assert response["result"] is None
    assert vms.calls == [("stop_vm", "build")]


def test_destroy_vm_removes_the_machine() -> None:
    vms = vms_with_build()
    test_client = client(vms, FakeIps())

    response = call(test_client, "destroy_vm", {"name": "build"})

    assert response["result"] is None
    assert call(test_client, "list_vms")["result"] == []


def test_destroy_vm_removes_a_leftover_directory() -> None:
    vms = FakeVms()
    vms.directories.add("build")

    response = call(client(vms, FakeIps()), "destroy_vm", {"name": "build"})

    assert response["result"] is None
    assert vms.directories == set()


def test_destroy_vm_with_nothing_to_destroy() -> None:
    response = call(client(FakeVms(), FakeIps()), "destroy_vm", {"name": "nope"})

    code, message = error(response)
    assert code == -32602
    assert "nope" in message


def test_destroy_vm_failure_becomes_a_server_error() -> None:
    vms = vms_with_build()
    vms.error = RuntimeError("Refusing to remove the templates directory /vms/Templates")

    response = call(client(vms, FakeIps()), "destroy_vm", {"name": "Templates"})

    assert error(response) == (-32000, "Refusing to remove the templates directory /vms/Templates")


def test_vm_ip_returns_the_lease() -> None:
    ips = FakeIps()
    ips.by_mac = {"08:00:27:a1:b2:c3": "192.168.0.42"}

    response = call(client(vms_with_build(), ips), "vm_ip", {"name": "build"})

    assert response["result"] == "192.168.0.42"


def test_vm_ip_without_a_lease_is_null() -> None:
    response = call(client(vms_with_build(), FakeIps()), "vm_ip", {"name": "build"})

    assert response == {"jsonrpc": "2.0", "id": 1, "result": None}


def test_vm_ip_reads_the_leases_on_each_call() -> None:
    ips = FakeIps()
    test_client = client(vms_with_build(), ips)
    assert call(test_client, "vm_ip", {"name": "build"})["result"] is None

    ips.by_mac["08:00:27:a1:b2:c3"] = "192.168.0.42"

    assert call(test_client, "vm_ip", {"name": "build"})["result"] == "192.168.0.42"


def test_vm_ip_of_a_machine_without_mac_is_null() -> None:
    vms = FakeVms()
    vms.vms = [{"name": "web", "state": "poweroff", "mac": None}]
    ips = FakeIps()
    ips.error = RuntimeError("must not be read")

    response = call(client(vms, ips), "vm_ip", {"name": "web"})

    assert response["result"] is None


def test_vm_ip_of_an_unknown_machine() -> None:
    response = call(client(vms_with_build(), FakeIps()), "vm_ip", {"name": "nope"})

    code, message = error(response)
    assert code == -32602
    assert "nope" in message


def test_vm_ip_lease_read_failure() -> None:
    ips = FakeIps()
    ips.error = CommandError(["ssh", "themylogin@192.168.0.1"], 255, "", "ssh: connect to host: Connection refused")

    response = call(client(vms_with_build(), ips), "vm_ip", {"name": "build"})

    code, message = error(response)
    assert code == -32000
    assert "Connection refused" in message


def test_create_vm_creates_and_returns_the_machine() -> None:
    vms = vms_with_build()
    test_client = client(vms, FakeIps())

    response = call(test_client, "create_vm", {**CREATE, "name": "web"})

    item = response["result"]
    assert item["name"] == "web"
    assert item["state"] == "poweroff"
    assert item["mac"].startswith("08:00:27:")
    assert vms.calls == [
        (
            "create_vm",
            "web",
            "Ubuntu-CLI",
            {
                "os_type": "Debian_64",
                "cpus": 4,
                "memory": 6144,
                "disks": 6,
                "disk_size": 16,
                "bridge_adapter": "enp3s0",
                "efi": True,
                "iso": None,
                "name": "web",
                "template": "Ubuntu-CLI",
            },
            item["mac"],
        )
    ]
    assert item in call(test_client, "list_vms")["result"]


def test_create_vm_picks_a_free_mac(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")
    draws = iter([0, 0, 1, 0, 0, 2, 0, 0, 3])
    monkeypatch.setattr(random, "randrange", lambda stop: next(draws))
    vms = FakeVms()
    vms.templates = [{"name": "Ubuntu-CLI", "template": {"cpus": 2}}]
    vms.vms = [{"name": "web", "state": "poweroff", "mac": "08:00:27:00:00:02"}]
    ips = FakeIps()
    ips.by_mac = {"08:00:27:00:00:01": "192.168.0.41"}

    response = call(client(vms, ips), "create_vm", CREATE)

    assert response["result"]["mac"] == "08:00:27:00:00:03"
    api_lines = [record.getMessage() for record in caplog.records if record.name == "vm_herd_vm.api"]
    assert api_lines == ["MAC 08:00:27:00:00:03 for build; 2 MACs in use"]


def test_create_vm_without_a_param() -> None:
    params = {key: value for key, value in CREATE.items() if key != "bridge_adapter"}

    response = call(client(vms_with_build(), FakeIps()), "create_vm", params)

    code, message = error(response)
    assert code == -32602
    assert "bridge_adapter" in message


def test_create_vm_with_a_wrong_type() -> None:
    response = call(client(vms_with_build(), FakeIps()), "create_vm", {**CREATE, "cpus": "four"})

    code, message = error(response)
    assert code == -32602
    assert "cpus" in message


@pytest.mark.parametrize("name", ["a/b", "", ".", "..", "a\0b"])
def test_create_vm_with_a_bad_name(name: str) -> None:
    vms = FakeVms()
    vms.templates = [{"name": "Ubuntu-CLI", "template": {"cpus": 2}}]

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": name})

    assert error(response)[0] == -32602
    assert vms.calls == []


def test_create_vm_with_a_duplicate_name() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", CREATE)

    code, message = error(response)
    assert code == -32602
    assert "build" in message
    assert vms.calls == []


def test_create_vm_with_an_unknown_template() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "template": "Nope"})

    code, message = error(response)
    assert code == -32602
    assert "Nope" in message
    assert vms.calls == []


def test_create_vm_provider_failure_keeps_the_machine() -> None:
    vms = vms_with_build()
    vms.error = RuntimeError("copy of disk1.vdi failed")
    test_client = client(vms, FakeIps())

    response = call(test_client, "create_vm", {**CREATE, "name": "web"})

    assert error(response) == (-32000, "copy of disk1.vdi failed")
    assert [vm["name"] for vm in call(test_client, "list_vms")["result"]] == ["build", "web"]


def test_create_vm_when_the_leases_cannot_be_read() -> None:
    vms = vms_with_build()
    ips = FakeIps()
    ips.error = CommandError(["ssh", "themylogin@192.168.0.1"], 255, "", "Connection refused")

    response = call(client(vms, ips), "create_vm", {**CREATE, "name": "web"})

    code, message = error(response)
    assert code == -32000
    assert "Connection refused" in message
    assert vms.calls == []


def test_create_vm_without_a_template_makes_blank_disks() -> None:
    vms = FakeVms()
    params = {key: value for key, value in CREATE.items() if key != "template"}

    response = call(client(vms, FakeIps()), "create_vm", params)

    assert response["result"]["name"] == "build"
    assert vms.calls == [
        (
            "create_vm",
            "build",
            None,
            {
                "os_type": "Debian_64",
                "cpus": 4,
                "memory": 6144,
                "disks": 6,
                "disk_size": 16,
                "bridge_adapter": "enp3s0",
                "efi": True,
                "iso": None,
                "name": "build",
                "template": None,
            },
            response["result"]["mac"],
        )
    ]


def test_create_vm_with_a_wrong_template_type() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "template": 5})

    code, message = error(response)
    assert code == -32602
    assert "template" in message
    assert vms.calls == []


def test_create_vm_passes_the_iso_to_the_provider(tmp_path: Path) -> None:
    iso = tmp_path / "TrueNAS-25.10.iso"
    iso.write_bytes(b"iso")
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "iso": str(iso)})

    assert vms.calls == [
        (
            "create_vm",
            "web",
            "Ubuntu-CLI",
            {
                "os_type": "Debian_64",
                "cpus": 4,
                "memory": 6144,
                "disks": 6,
                "disk_size": 16,
                "bridge_adapter": "enp3s0",
                "efi": True,
                "iso": iso,
                "name": "web",
                "template": "Ubuntu-CLI",
            },
            response["result"]["mac"],
        )
    ]


def test_create_vm_with_a_relative_iso() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "iso": "TrueNAS-25.10.iso"})

    assert error(response) == (-32602, "ISO path TrueNAS-25.10.iso is not absolute")
    assert vms.calls == []


def test_create_vm_with_a_missing_iso(tmp_path: Path) -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "iso": f"{tmp_path}/nope.iso"})

    assert error(response) == (-32602, f"No ISO file {tmp_path}/nope.iso")
    assert vms.calls == []


def test_create_vm_with_a_wrong_iso_type() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_vm", {**CREATE, "name": "web", "iso": 5})

    code, message = error(response)
    assert code == -32602
    assert "iso" in message
    assert vms.calls == []


def test_eject_iso_calls_the_provider() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "eject_iso", {"name": "build"})

    assert response["result"] is None
    assert vms.calls == [("eject_iso", "build")]


def test_eject_iso_of_an_unknown_machine() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "eject_iso", {"name": "nope"})

    code, message = error(response)
    assert code == -32602
    assert "nope" in message
    assert vms.calls == []


def test_eject_iso_failure_becomes_a_server_error() -> None:
    vms = vms_with_build()
    vms.error = CommandError(["VBoxManage"], 1, "", "VBoxManage: error: Could not mount the media")

    response = call(client(vms, FakeIps()), "eject_iso", {"name": "build"})

    code, message = error(response)
    assert code == -32000
    assert "Could not mount the media" in message


@pytest.mark.parametrize("state", ["poweroff", "aborted"])
def test_create_template_from_a_stopped_machine(state: str) -> None:
    vms = vms_with_build()
    vms.vms[0]["state"] = state
    test_client = client(vms, FakeIps())

    response = call(test_client, "create_template", {"vm": "build", "name": "Debian", "template": {"cpus": 2}})

    assert response == {"jsonrpc": "2.0", "id": 1, "result": None}
    assert vms.calls == [("create_template", "build", "Debian", {"cpus": 2})]
    assert {"name": "Debian", "template": {"cpus": 2}} in call(test_client, "list_templates")["result"]


def test_create_template_without_a_param() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_template", {"vm": "build", "name": "Debian"})

    code, message = error(response)
    assert code == -32602
    assert "template" in message
    assert vms.calls == []


def test_create_template_with_a_wrong_type() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_template", {"vm": 5, "name": "Debian", "template": {}})

    code, message = error(response)
    assert code == -32602
    assert "vm" in message
    assert vms.calls == []


def test_create_template_of_an_unknown_machine() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_template", {"vm": "nope", "name": "Debian", "template": {}})

    assert error(response) == (-32602, "No VM named 'nope'")
    assert vms.calls == []


def test_create_template_of_a_running_machine() -> None:
    vms = vms_with_build()

    response = call(client(vms, FakeIps()), "create_template", {"vm": "build", "name": "Debian", "template": {}})

    assert error(response) == (-32602, "VM 'build' is running; power it off first")
    assert vms.calls == []


def test_create_template_with_a_listed_name() -> None:
    vms = vms_with_build()
    vms.vms[0]["state"] = "poweroff"

    response = call(client(vms, FakeIps()), "create_template", {"vm": "build", "name": "Ubuntu-CLI", "template": {}})

    assert error(response) == (-32602, "Template 'Ubuntu-CLI' exists")
    assert vms.calls == []


def test_create_template_with_a_slash_in_the_name() -> None:
    vms = vms_with_build()
    vms.vms[0]["state"] = "poweroff"

    response = call(client(vms, FakeIps()), "create_template", {"vm": "build", "name": "a/b", "template": {}})

    assert error(response) == (-32602, "Invalid template name 'a/b'")
    assert vms.calls == []


def test_create_template_provider_failure_lists_no_template() -> None:
    vms = vms_with_build()
    vms.vms[0]["state"] = "poweroff"
    vms.error = RuntimeError("copy of disk2.vdi failed")
    test_client = client(vms, FakeIps())

    response = call(test_client, "create_template", {"vm": "build", "name": "Debian", "template": {}})

    assert error(response) == (-32000, "copy of disk2.vdi failed")
    assert "Debian" not in [template["name"] for template in call(test_client, "list_templates")["result"]]
