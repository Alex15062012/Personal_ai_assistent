"""Python executor — runs Python code in an isolated Docker container.

Proper sandboxing via Docker containers with:
- No host filesystem access (read-only mount, read-only rootfs)
- No Docker socket exposure
- CPU and RAM limits (and swap disabled)
- Process count limit (anti fork-bomb / runaway processes)
- Network isolation
- Non-root user, all Linux capabilities dropped, no-new-privileges
- Automatic container cleanup (--rm + forced removal on timeout)
- Timeout enforcement

Security policy:
- In production (DEBUG=False) the restricted ``exec()`` fallback is
  **never** used silently. If Docker is unavailable the executor returns an
  explicit error. The restricted fallback is only allowed when
  ``PYTHON_EXECUTOR_FALLBACK_ENABLED`` is True *and* the app runs with
  ``DEBUG=True`` (development/trusted environments).
"""

import asyncio
import json
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from app.config import settings as app_settings

logger = logging.getLogger(__name__)

# Sentinel used to reliably locate the JSON result emitted by the runner.
_RESULT_SENTINEL = "__AI_EXEC_RESULT__"


@dataclass
class ExecutionResult:
    """Result of Python code execution."""

    result: Any = None
    stdout: str = ""
    stderr: str = ""
    error: Optional[str] = None
    execution_time: float = 0.0
    exit_code: int = -1
    container_id: str = ""
    engine: str = ""  # "docker" | "restricted" | ""


class PythonExecutorError(Exception):
    """Error during Python code execution."""

    def __init__(self, message: str, output: str = "", exit_code: int = -1):
        self.message = message
        self.output = output
        self.exit_code = exit_code
        super().__init__(message)


class PythonExecutor:
    """Execute Python code in an isolated Docker container sandbox."""

    def __init__(
        self,
        image: Optional[str] = None,
        timeout: Optional[int] = None,
        memory_limit: Optional[str] = None,
        cpu_limit: Optional[float] = None,
    ):
        self.image = image or app_settings.PYTHON_EXECUTOR_IMAGE
        self.timeout = timeout or app_settings.PYTHON_EXECUTOR_TIMEOUT
        self.memory_limit = memory_limit or app_settings.PYTHON_EXECUTOR_MEMORY_LIMIT
        self.cpu_limit = cpu_limit or app_settings.PYTHON_EXECUTOR_CPU_LIMIT
        self.pids_limit = 128
        self._docker_available = False
        self._docker_checked = False
        # Wire the fallback flag from configuration.
        self._fallback_enabled = app_settings.PYTHON_EXECUTOR_FALLBACK_ENABLED

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    async def execute(
        self,
        code: str,
        inputs: Optional[dict[str, Any]] = None,
        imports: Optional[list[str]] = None,
    ) -> ExecutionResult:
        """Execute Python code in an isolated Docker container.

        Docker is the only secure execution path. The restricted ``exec()``
        fallback is permitted solely in development (see module docstring).
        """
        start_time = asyncio.get_event_loop().time()

        # Lazily probe Docker once.
        if not self._docker_checked:
            await self.check_docker_available()

        if self._docker_available:
            try:
                return await self._execute_in_docker(code, inputs, imports)
            except PythonExecutorError as e:
                logger.warning(f"Docker execution failed: {e}")
                if not self._fallback_allowed():
                    return ExecutionResult(
                        error=f"Docker execution failed and fallback is disabled: {e.message}",
                        execution_time=asyncio.get_event_loop().time() - start_time,
                    )
                logger.warning("Falling back to restricted exec() (DEBUG mode)")
                return await self._execute_in_sandbox(code, inputs)

        # Docker unavailable.
        if not self._fallback_allowed():
            return ExecutionResult(
                error=(
                    "Secure execution unavailable: Docker is not running and the "
                    "insecure restricted-exec fallback is disabled in production. "
                    "Start the Docker daemon and build the sandbox image."
                ),
                execution_time=asyncio.get_event_loop().time() - start_time,
                engine="",
            )

        logger.warning(
            "Docker unavailable — using restricted exec() fallback (DEBUG mode only)"
        )
        return await self._execute_in_sandbox(code, inputs)

    def _fallback_allowed(self) -> bool:
        """Restricted exec is only allowed in DEBUG mode with fallback enabled."""
        return bool(self._fallback_enabled and app_settings.DEBUG)

    # ------------------------------------------------------------------ #
    #  Docker execution
    # ------------------------------------------------------------------ #

    async def _execute_in_docker(
        self,
        code: str,
        inputs: Optional[dict[str, Any]],
        imports: Optional[list[str]],
    ) -> ExecutionResult:
        """Execute code inside a hardened Docker container."""
        start_time = asyncio.get_event_loop().time()
        container_id = f"ai-py-{uuid4().hex[:12]}"
        temp_dir: Optional[Path] = None

        try:
            # Prepare the exchange directory (mounted read-only into container).
            temp_dir = Path(tempfile.mkdtemp(prefix="ai_executor_"))
            (temp_dir / "input.json").write_text(
                json.dumps(inputs or {}), encoding="utf-8"
            )
            (temp_dir / "user_code.py").write_text(code, encoding="utf-8")
            (temp_dir / "run.py").write_text(
                self._build_runner_script(imports), encoding="utf-8"
            )

            cmd = [
                "docker", "run",
                "--rm",                                   # auto-remove
                "--name", container_id,
                "--memory", self.memory_limit,            # RAM limit
                "--memory-swap", self.memory_limit,       # disable swap growth
                "--cpus", str(self.cpu_limit),            # CPU limit
                "--pids-limit", str(self.pids_limit),     # anti fork-bomb
                "--network", "none",                      # no network
                "--user", "1000:1000",                    # non-root
                "--read-only",                            # read-only rootfs
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
                "-v", f"{temp_dir}:/data:ro",             # read-only data mount
                "--security-opt", "no-new-privileges:true",
                "--cap-drop", "ALL",                      # drop all capabilities
                "--workdir", "/tmp",
                self.image,
                "python", "/data/run.py",
            ]

            logger.info(f"Executing code in Docker container: {container_id}")

            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            except FileNotFoundError:
                raise PythonExecutorError("Docker is not installed or not in PATH")

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.timeout,
                )
            except asyncio.TimeoutError:
                # Terminate the docker client and force-remove the container so
                # a hung process cannot keep running after the timeout.
                await self._force_remove_container(process, container_id)
                return ExecutionResult(
                    error=f"Execution timed out after {self.timeout}s",
                    execution_time=asyncio.get_event_loop().time() - start_time,
                    exit_code=-1,
                    container_id=container_id,
                    engine="docker",
                )

            output_text = stdout.decode("utf-8", errors="replace")
            error_text = stderr.decode("utf-8", errors="replace").strip()
            result_data = self._parse_output(output_text)

            return ExecutionResult(
                result=result_data.get("result"),
                stdout=result_data.get("stdout", ""),
                stderr=result_data.get("stderr") or error_text,
                error=result_data.get("error"),
                execution_time=asyncio.get_event_loop().time() - start_time,
                exit_code=process.returncode if process.returncode is not None else -1,
                container_id=container_id,
                engine="docker",
            )

        finally:
            if temp_dir and temp_dir.exists():
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)

    async def _force_remove_container(self, process, container_id: str) -> None:
        """Kill the docker client and force-remove the named container."""
        try:
            process.kill()
            await process.wait()
        except Exception:
            pass
        try:
            rm = await asyncio.create_subprocess_exec(
                "docker", "rm", "-f", container_id,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(rm.communicate(), timeout=10)
        except Exception as e:  # pragma: no cover - best effort cleanup
            logger.warning(f"Failed to force-remove container {container_id}: {e}")

    def _build_runner_script(self, imports: Optional[list[str]]) -> str:
        """Build the fixed runner executed inside the container.

        The user's code lives in a separate file (``/data/user_code.py``) so we
        never have to escape or re-indent it — this avoids syntax errors that
        plagued the previous string-embedding approach.
        """
        preamble_imports = ""
        if imports:
            safe = [i for i in imports if i.isidentifier()]
            if safe:
                lines = []
                for mod in safe:
                    lines.append(f"try:\n    import {mod}\nexcept Exception:\n    pass")
                preamble_imports = "\n".join(lines)

        return f'''"""AI Assistant sandbox runner."""
import json
import sys
import traceback
from io import StringIO

{preamble_imports}

_payload = {{"result": None, "stdout": "", "stderr": "", "error": None}}

# Load injected inputs.
try:
    with open("/data/input.json", "r", encoding="utf-8") as _f:
        _inputs = json.load(_f)
except Exception:
    _inputs = {{}}

_ns = {{"__name__": "__sandbox__"}}
_ns.update(_inputs)

with open("/data/user_code.py", "r", encoding="utf-8") as _f:
    _source = _f.read()

_old_stdout = sys.stdout
sys.stdout = _buf = StringIO()
try:
    exec(compile(_source, "<user_code>", "exec"), _ns)
    _result = _ns.get("_result")
    _payload["result"] = None if _result is None else str(_result)
except Exception:
    _payload["error"] = traceback.format_exc()
finally:
    sys.stdout = _old_stdout
    _payload["stdout"] = _buf.getvalue()

print("{_RESULT_SENTINEL}" + json.dumps(_payload))
'''

    def _parse_output(self, output: str) -> dict[str, Any]:
        """Extract the JSON payload emitted by the runner."""
        for line in output.splitlines():
            if line.startswith(_RESULT_SENTINEL):
                raw = line[len(_RESULT_SENTINEL):]
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    continue
        # No sentinel — treat whole output as stdout (e.g. container crash).
        return {"result": None, "stdout": output.strip(), "stderr": "", "error": None}

    # ------------------------------------------------------------------ #
    #  Restricted exec fallback (development only — NOT a security boundary)
    # ------------------------------------------------------------------ #

    async def _execute_in_sandbox(
        self,
        code: str,
        inputs: Optional[dict[str, Any]],
    ) -> ExecutionResult:
        """Fallback execution using restricted exec().

        WARNING: This is NOT a security boundary. It only runs when DEBUG=True.
        """
        import io
        import json as _json
        import math
        import statistics
        import sys

        restricted_globals: dict[str, Any] = {
            "__builtins__": {
                "print": print, "len": len, "str": str, "int": int,
                "float": float, "list": list, "dict": dict, "tuple": tuple,
                "set": set, "range": range, "enumerate": enumerate, "zip": zip,
                "map": map, "filter": filter, "sorted": sorted, "min": min,
                "max": max, "sum": sum, "abs": abs, "round": round, "any": any,
                "all": all, "isinstance": isinstance, "True": True,
                "False": False, "None": None, "Exception": Exception,
            },
            "__name__": "__sandbox__",
            "json": _json, "math": math, "statistics": statistics,
        }

        if inputs:
            restricted_globals.update(inputs)

        old_stdout = sys.stdout
        sys.stdout = captured = io.StringIO()
        try:
            exec(code, restricted_globals)  # noqa: S102
            result = restricted_globals.get("_result")
            return ExecutionResult(
                result=None if result is None else str(result),
                stdout=captured.getvalue(),
                exit_code=0,
                engine="restricted",
            )
        except Exception:
            import traceback
            return ExecutionResult(
                error=traceback.format_exc(),
                stdout=captured.getvalue(),
                exit_code=-1,
                engine="restricted",
            )
        finally:
            sys.stdout = old_stdout

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    async def execute_with_pandas(
        self,
        code: str,
        inputs: Optional[dict[str, Any]] = None,
    ) -> ExecutionResult:
        """Execute code with data science libraries available in the sandbox."""
        return await self.execute(
            code,
            inputs,
            imports=["pandas", "numpy", "matplotlib", "scipy", "sklearn"],
        )

    async def check_docker_available(self) -> bool:
        """Check whether the Docker daemon is reachable."""
        self._docker_checked = True
        try:
            result = await asyncio.create_subprocess_exec(
                "docker", "info",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await result.communicate()
            self._docker_available = result.returncode == 0
        except FileNotFoundError:
            self._docker_available = False
        return self._docker_available

    def enable_fallback(self, enabled: bool) -> None:
        """Enable or disable the restricted exec fallback."""
        self._fallback_enabled = enabled


# Singleton instance
python_executor = PythonExecutor()
