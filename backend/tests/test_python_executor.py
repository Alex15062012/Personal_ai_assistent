"""Tests for the Python executor sandbox and its security policy."""

import asyncio
import json

import pytest

from app.config import settings as app_settings
from app.services.python_executor import (
    PythonExecutor,
    _RESULT_SENTINEL,
)


# --------------------------------------------------------------------------- #
#  Security policy: restricted exec must NOT silently replace Docker in prod
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_no_silent_fallback_in_production(monkeypatch):
    """DEBUG=False + no Docker => explicit error, NOT restricted exec."""
    monkeypatch.setattr(app_settings, "DEBUG", False)
    ex = PythonExecutor()
    ex._fallback_enabled = True  # even if enabled, prod must refuse
    # Simulate Docker unavailable.
    async def _no_docker():
        ex._docker_checked = True
        ex._docker_available = False
        return False
    monkeypatch.setattr(ex, "check_docker_available", _no_docker)

    result = await ex.execute("print('should not run')")
    assert result.engine == ""
    assert result.error is not None
    assert "Docker" in result.error
    assert "should not run" not in (result.stdout or "")


@pytest.mark.asyncio
async def test_fallback_allowed_only_in_debug(monkeypatch):
    ex = PythonExecutor()
    ex._fallback_enabled = True
    monkeypatch.setattr(app_settings, "DEBUG", False)
    assert ex._fallback_allowed() is False
    monkeypatch.setattr(app_settings, "DEBUG", True)
    assert ex._fallback_allowed() is True
    ex._fallback_enabled = False
    assert ex._fallback_allowed() is False


# --------------------------------------------------------------------------- #
#  Restricted exec fallback (development only)
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_restricted_fallback_runs_in_debug(monkeypatch):
    monkeypatch.setattr(app_settings, "DEBUG", True)
    ex = PythonExecutor()
    ex._fallback_enabled = True

    async def _no_docker():
        ex._docker_checked = True
        ex._docker_available = False
        return False
    monkeypatch.setattr(ex, "check_docker_available", _no_docker)

    result = await ex.execute("print('hello'); _result = 2 + 2")
    assert result.engine == "restricted"
    assert result.error is None
    assert "hello" in result.stdout
    assert result.result == "4"


@pytest.mark.asyncio
async def test_restricted_fallback_multiline(monkeypatch):
    """Multi-line code used to break the old fallback (indentation bug)."""
    monkeypatch.setattr(app_settings, "DEBUG", True)
    ex = PythonExecutor()
    ex._fallback_enabled = True
    ex._docker_checked = True
    ex._docker_available = False

    code = "total = 0\nfor i in range(5):\n    total += i\nprint(total)\n_result = total"
    result = await ex.execute(code)
    assert result.error is None
    assert "10" in result.stdout
    assert result.result == "10"


@pytest.mark.asyncio
async def test_restricted_fallback_captures_exceptions(monkeypatch):
    monkeypatch.setattr(app_settings, "DEBUG", True)
    ex = PythonExecutor()
    ex._fallback_enabled = True
    ex._docker_checked = True
    ex._docker_available = False

    result = await ex.execute("raise ValueError('boom')")
    assert result.error is not None
    assert "ValueError" in result.error


# --------------------------------------------------------------------------- #
#  Runner script generation must be valid Python
# --------------------------------------------------------------------------- #

def test_runner_script_compiles():
    ex = PythonExecutor()
    script = ex._build_runner_script(imports=["pandas", "numpy"])
    # Must compile without SyntaxError (the old implementation did not).
    compile(script, "<runner>", "exec")
    assert "/data/user_code.py" in script
    assert "/data/input.json" in script
    assert _RESULT_SENTINEL in script


def test_parse_output_sentinel():
    ex = PythonExecutor()
    payload = {"result": "42", "stdout": "x\n", "stderr": "", "error": None}
    out = "noise line\n" + _RESULT_SENTINEL + json.dumps(payload) + "\nmore"
    parsed = ex._parse_output(out)
    assert parsed["result"] == "42"
    assert parsed["stdout"] == "x\n"


# --------------------------------------------------------------------------- #
#  Docker command hardening flags (captured without a real daemon)
# --------------------------------------------------------------------------- #

@pytest.mark.asyncio
async def test_docker_command_is_hardened(monkeypatch):
    ex = PythonExecutor()
    ex._docker_checked = True
    ex._docker_available = True

    captured = {}

    class _FakeProc:
        returncode = 0

        async def communicate(self):
            payload = {"result": "7", "stdout": "ok\n", "stderr": "", "error": None}
            return (
                (_RESULT_SENTINEL + json.dumps(payload)).encode("utf-8"),
                b"",
            )

    async def _fake_exec(*args, **kwargs):
        captured["argv"] = list(args)
        return _FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec)

    result = await ex.execute("_result = 7", inputs={"x": 1})
    assert result.engine == "docker"
    assert result.result == "7"
    assert "ok" in result.stdout

    argv = captured["argv"]
    joined = " ".join(argv)
    # Hardening expectations
    assert "--cap-drop" in argv and "ALL" in argv
    assert "no-new-privileges:true" in argv
    assert "--network" in argv and "none" in argv
    assert "--read-only" in argv
    assert "--pids-limit" in argv
    assert "--user" in argv and "1000:1000" in argv
    assert "--memory" in argv
    assert "--memory-swap" in argv
    assert "--tmpfs" in argv
    # No Docker socket must ever be mounted into the sandbox.
    assert "docker.sock" not in joined
    assert "/var/run/docker.sock" not in joined
    # Rootfs is not writable; only read-only data mount + tmpfs allowed.
    assert ":ro" in joined


@pytest.mark.asyncio
async def test_docker_timeout_force_removes_container(monkeypatch):
    ex = PythonExecutor()
    ex._docker_checked = True
    ex._docker_available = True
    ex.timeout = 1

    removed = {"called": False, "argv": None}

    class _HangProc:
        returncode = None

        async def communicate(self):
            await asyncio.sleep(5)  # longer than timeout
            return (b"", b"")

        def kill(self):
            pass

        async def wait(self):
            return 0

    class _RmProc:
        async def communicate(self):
            return (b"", b"")

    async def _fake_exec(*args, **kwargs):
        if args and args[1] == "rm":
            removed["called"] = True
            removed["argv"] = list(args)
            return _RmProc()
        return _HangProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec)

    result = await ex.execute("while True: pass")
    assert result.error is not None
    assert "timed out" in result.error.lower()
    assert removed["called"] is True
    assert "-f" in removed["argv"]
