from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


class RunnerError(RuntimeError):
    pass


@dataclass(frozen=True)
class RunResult:
    stdout: str
    stderr: str
    returncode: int

    def json(self) -> object:
        return json.loads(self.stdout)


class CodeRunner:
    def __init__(
        self,
        provider_name: str = "duckduckgo",
        timeout_seconds: int = 60,
        python_executable: str = sys.executable,
    ) -> None:
        self._provider_name = provider_name
        self._timeout_seconds = timeout_seconds
        self._python_executable = python_executable

    def run_file(self, pipeline_path: str | Path) -> RunResult:
        path = Path(pipeline_path).resolve()
        if not path.exists():
            raise RunnerError(f"Pipeline file does not exist: {path}")

        with tempfile.TemporaryDirectory(prefix="sac-run-") as temp_dir:
            bootstrap_path = Path(temp_dir) / "_bootstrap.py"
            bootstrap_path.write_text(self._bootstrap_source(path), encoding="utf-8")
            completed = subprocess.run(
                [self._python_executable, str(bootstrap_path)],
                cwd=temp_dir,
                text=True,
                capture_output=True,
                timeout=self._timeout_seconds,
                check=False,
            )

        if completed.returncode != 0:
            raise RunnerError(completed.stderr.strip() or "Pipeline failed")
        return RunResult(
            stdout=completed.stdout.strip(),
            stderr=completed.stderr.strip(),
            returncode=completed.returncode,
        )

    def _bootstrap_source(self, pipeline_path: Path) -> str:
        source_root = Path(__file__).resolve().parents[1]
        return f"""
import json
import runpy
import sys

sys.path.insert(0, {str(source_root)!r})

from search_as_code import SearchSDK, make_provider
from search_as_code.serialization import to_jsonable

sdk = SearchSDK(make_provider({self._provider_name!r}))
globals_dict = runpy.run_path({str(pipeline_path)!r}, init_globals={{"sdk": sdk}})
value = globals_dict.get("result", globals_dict.get("output"))
print(json.dumps(to_jsonable(value), ensure_ascii=False))
""".strip()
