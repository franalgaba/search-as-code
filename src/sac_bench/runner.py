from __future__ import annotations

import json
import tempfile
from pathlib import Path

from sac_bench.datasets import load_tasks
from sac_bench.models import BenchmarkResult, BenchmarkTask
from sac_bench.openai_client import OpenAIClient
from sac_bench.planner import Planner
from sac_bench.planner import make_planner, write_planned_pipeline
from sac_bench.scoring import score_prediction, synthesize_answer
from search_as_code.runner import CodeRunner, RunnerError


class BenchmarkRunner:
    def __init__(
        self,
        suite: str,
        provider: str,
        data_path: str | Path | None = None,
        limit: int | None = None,
        output_path: str | Path | None = None,
        model: str | None = None,
        planner_name: str = "model",
        planner_prompt_path: str | Path | None = None,
        use_openai: bool = False,
        use_judge: bool = False,
        save_code: bool = False,
        max_plan_attempts: int = 2,
        continue_on_error: bool = True,
    ) -> None:
        self._suite = suite
        self._provider = provider
        self._data_path = data_path
        self._limit = limit
        self._output_path = Path(output_path) if output_path else None
        self._model = model
        self._planner_name = planner_name
        self._planner_prompt_path = planner_prompt_path
        self._use_openai = use_openai
        self._use_judge = use_judge
        self._save_code = save_code
        self._max_plan_attempts = max_plan_attempts
        self._continue_on_error = continue_on_error

    def run(self) -> list[BenchmarkResult]:
        tasks = load_tasks(self._suite, self._data_path, self._limit)
        openai_client = self._openai_client()
        planner = self._planner(openai_client)
        code_runner = CodeRunner(provider_name=self._provider, timeout_seconds=120)
        results: list[BenchmarkResult] = []

        with tempfile.TemporaryDirectory(prefix="sac-bench-") as temp_dir:
            work_dir = Path(temp_dir)
            for index, task in enumerate(tasks, start=1):
                print(f"[{index}/{len(tasks)}] {task.id}", flush=True)
                result = self._run_task(task, planner, code_runner, openai_client, work_dir)
                results.append(result)
                self._append_result(result)

        return results

    def _openai_client(self) -> OpenAIClient | None:
        if not self._needs_openai():
            return None
        purpose = _openai_purpose(self._planner_name, self._use_openai, self._use_judge)
        return OpenAIClient(model=self._model, purpose=purpose)

    def _needs_openai(self) -> bool:
        return self._planner_name == "model" or self._use_openai or self._use_judge

    def _planner(self, openai_client: OpenAIClient | None) -> Planner:
        return make_planner(
            self._planner_name,
            openai_client,
            prompt_path=self._planner_prompt_path,
        )

    def _run_task(
        self,
        task: BenchmarkTask,
        planner: Planner,
        code_runner: CodeRunner,
        openai_client: OpenAIClient | None,
        work_dir: Path,
    ) -> BenchmarkResult:
        code, evidence_payload, error = self._run_pipeline_with_repairs(
            task,
            planner,
            code_runner,
            work_dir,
        )
        if evidence_payload is None:
            if not self._continue_on_error:
                raise RuntimeError(error or "Pipeline failed")
            return self._error_result(task, planner, openai_client, code, error)
        return self._scored_result(task, planner, openai_client, code, evidence_payload)

    def _run_pipeline_with_repairs(
        self,
        task: BenchmarkTask,
        planner: Planner,
        code_runner: CodeRunner,
        work_dir: Path,
    ) -> tuple[str, dict[str, object] | None, str | None]:
        code = planner.plan(task, self._suite)
        last_error = None
        for attempt in range(1, self._max_plan_attempts + 1):
            pipeline_path = write_planned_pipeline(code, task, work_dir)
            try:
                payload = code_runner.run_file(pipeline_path).json()
                return code, payload if isinstance(payload, dict) else {}, None
            except RunnerError as exc:
                last_error = str(exc)
                if attempt < self._max_plan_attempts:
                    code = planner.repair(task, self._suite, code, last_error)
        return code, None, last_error

    def _error_result(
        self,
        task: BenchmarkTask,
        planner: Planner,
        openai_client: OpenAIClient | None,
        code: str,
        error: str | None,
    ) -> BenchmarkResult:
        return BenchmarkResult(
            id=task.id,
            question=task.question,
            prediction="",
            answer=task.answer,
            score=0.0,
            evidence="",
            metadata=self._metadata(planner, openai_client, code, error=error),
        )

    def _scored_result(
        self,
        task: BenchmarkTask,
        planner: Planner,
        openai_client: OpenAIClient | None,
        code: str,
        evidence_payload: dict[str, object],
    ) -> BenchmarkResult:
        evidence = str(evidence_payload.get("context") or "")
        prediction = self._prediction(task.question, evidence, evidence_payload, openai_client)
        score = score_prediction(
            task,
            prediction,
            suite=self._suite,
            judge=openai_client if self._use_judge else None,
        )
        return BenchmarkResult(
            id=task.id,
            question=task.question,
            prediction=prediction,
            answer=task.answer,
            score=score,
            evidence=evidence,
            metadata=self._metadata(planner, openai_client, code),
        )

    def _metadata(
        self,
        planner: Planner,
        openai_client: OpenAIClient | None,
        code: str,
        error: str | None = None,
    ) -> dict[str, object]:
        metadata: dict[str, object] = {
            "provider": self._provider,
            "suite": self._suite,
            "planner": planner.name,
            "planner_model": openai_client.model if planner.name == "model" and openai_client else None,
            "generated_code": code if self._save_code else None,
        }
        if error:
            metadata["error"] = error
        return metadata

    def _prediction(
        self,
        question: str,
        evidence: str,
        evidence_payload: object,
        openai_client: OpenAIClient | None,
    ) -> str:
        if openai_client:
            return synthesize_answer(question, evidence, openai_client)
        if isinstance(evidence_payload, dict):
            hits = evidence_payload.get("hits") or []
            if hits and isinstance(hits[0], dict):
                return str(hits[0].get("title") or hits[0].get("snippet") or "")
        return ""

    def _append_result(self, result: BenchmarkResult) -> None:
        if not self._output_path:
            return
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        with self._output_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(_result_dict(result), ensure_ascii=False) + "\n")


def summarize(results: list[BenchmarkResult]) -> dict[str, float | int]:
    if not results:
        return {"count": 0, "score": 0.0}
    return {
        "count": len(results),
        "score": sum(result.score for result in results) / len(results),
    }


def _result_dict(result: BenchmarkResult) -> dict[str, object]:
    return {
        "id": result.id,
        "question": result.question,
        "prediction": result.prediction,
        "answer": result.answer,
        "score": result.score,
        "evidence": result.evidence,
        "metadata": result.metadata,
    }


def _openai_purpose(planner_name: str, use_openai: bool, use_judge: bool) -> str:
    purposes = []
    if planner_name == "model":
        purposes.append("model-generated per-sample retrieval code")
    if use_openai:
        purposes.append("answer synthesis")
    if use_judge:
        purposes.append("judging")
    return ", ".join(purposes) or "OpenAI calls"
