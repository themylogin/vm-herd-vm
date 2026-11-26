import pytest

from vm_herd_vm.commands import CommandError, run


@pytest.mark.anyio
async def test_output_of_a_successful_command_is_returned() -> None:
    assert await run(["echo", "hi"]) == "hi\n"


@pytest.mark.anyio
async def test_failed_command_raises_with_command_exit_code_and_output() -> None:
    with pytest.raises(CommandError) as info:
        await run(["sh", "-c", "echo out; echo err >&2; exit 3"])

    message = str(info.value)
    assert "sh -c" in message
    assert "exited with code 3" in message
    assert "out" in message
    assert "err" in message
    assert info.value.exit_code == 3
    assert info.value.stderr == "err\n"
