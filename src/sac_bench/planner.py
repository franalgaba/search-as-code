from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol

from sac_bench.models import BenchmarkTask
from sac_bench.openai_client import OpenAIClient
from sac_bench.pipeline import template_pipeline_source


class Planner(Protocol):
    name: str

    def plan(self, task: BenchmarkTask, suite: str) -> str:
        ...

    def repair(self, task: BenchmarkTask, suite: str, code: str, error: str) -> str:
        ...


class TemplatePlanner:
    name = "template"

    def __init__(self, max_results: int = 8) -> None:
        self._max_results = max_results

    def plan(self, task: BenchmarkTask, suite: str) -> str:
        return template_pipeline_source(task, max_results=self._max_results)

    def repair(self, task: BenchmarkTask, suite: str, code: str, error: str) -> str:
        return code


class ModelPlanner:
    name = "model"

    def __init__(
        self,
        client: OpenAIClient,
        max_results: int = 8,
        prompt_path: str | Path | None = None,
    ) -> None:
        self._client = client
        self._max_results = max_results
        self._prompt_path = Path(prompt_path) if prompt_path else None

    def plan(self, task: BenchmarkTask, suite: str) -> str:
        prompt = self._prompt(task, suite)
        response = self._client.complete(prompt, max_output_tokens=2500)
        return _extract_python(response)

    def repair(self, task: BenchmarkTask, suite: str, code: str, error: str) -> str:
        prompt = f"""
The previous Search as Code pipeline failed. Return corrected Python code only.

Remember:
- sdk.search.web_many(...) returns list[list[SearchResult]], so flatten it before filtering/ranking.
- sdk.filter.unique_urls expects SearchResult objects, not lists.
- Fetch pages one URL at a time inside try/except. Avoid sdk.fetch.urls in benchmark pipelines because one timed-out URL can abort the sample.
- Use sdk.markdown.url(url) when the pipeline needs curl.md markdown conversion.
- SearchResult and Document are dataclass-like objects. Use fields such as `hit.url`, `hit.title`, `doc.url`, `doc.title`, and `doc.text`.
- The final code must set `result` to a JSON-serializable dict.

Suite: {suite}
Task:
{json.dumps(_planner_task_view(task), ensure_ascii=False, indent=2)}

Failing code:
```python
{code}
```

Traceback:
{error}
""".strip()
        return _extract_python(self._client.complete(prompt, max_output_tokens=2500))

    def _prompt(self, task: BenchmarkTask, suite: str) -> str:
        custom_instructions = ""
        if self._prompt_path:
            custom_instructions = self._prompt_path.read_text(encoding="utf-8").strip()
        return f"""
You are writing a Search as Code benchmark retrieval pipeline for one benchmark sample.

Write Python code only. Do not include Markdown fences or explanations.

The runner injects an `sdk` variable with:
- sdk.search.web(query, limit=10)
- sdk.search.web_many(queries, limit_per_query=10, concurrency=8)
- sdk.fetch.url(url)
- sdk.fetch.urls(urls, concurrency=8)
- sdk.markdown.url(url)
- sdk.markdown.urls(urls, concurrency=8)
- sdk.filter.unique_urls(results)
- sdk.filter.domains(results, include=[...], exclude=[...])
- sdk.rank.lexical(query, results)
- sdk.render.markdown(results, max_chars=8000)

Object types:
- `sdk.search.web(...)` returns list[SearchResult].
- `sdk.search.web_many(...)` returns list[list[SearchResult]].
- `sdk.fetch.url(...)` returns a Document.
- `sdk.markdown.url(...)` returns a Document converted through curl.md.
- SearchResult fields: `.title`, `.url`, `.snippet`, `.score`, `.source`, `.metadata`.
- Document fields: `.url`, `.text`, `.title`, `.status_code`, `.content_type`, `.metadata`.
- Prefer attribute access like `doc.url` and `hit.title`.

Your code must set `result` to a JSON-serializable dict containing:
- question
- hit_count
- context
- optional hits/documents/notes

Use the retrieval strategy that best fits this exact sample. You may write loops,
branch on the question, construct multiple targeted queries, filter domains,
fetch pages, parse text, and aggregate evidence. Keep output compact.

Fetch pages one URL at a time inside try/except blocks. Use `sdk.markdown.url()`
when compact markdown is better than provider extraction. Avoid bulk
`sdk.fetch.urls()` / `sdk.markdown.urls()` in benchmark pipelines because one
failed or slow URL can abort the sample. Prefer 3-5 fetched pages unless the task
clearly needs more.

Suite: {suite}
Max search results per query: {self._max_results}
Task:
{json.dumps(_planner_task_view(task), ensure_ascii=False, indent=2)}

Additional instructions:
{custom_instructions}
""".strip()


def write_planned_pipeline(code: str, task: BenchmarkTask, directory: Path) -> Path:
    pipeline_path = directory / f"{_safe_id(task.id)}.py"
    pipeline_path.write_text(code, encoding="utf-8")
    return pipeline_path


def make_planner(
    name: str,
    client: OpenAIClient | None,
    max_results: int = 8,
    prompt_path: str | Path | None = None,
) -> Planner:
    planner_name = name.lower()
    if planner_name == "template":
        return TemplatePlanner(max_results=max_results)
    if planner_name == "model":
        if not client:
            raise RuntimeError(
                "The model planner requires OPENAI_ACCESS_TOKEN or OPENAI_API_KEY, plus OPENAI_MODEL"
            )
        return ModelPlanner(client, max_results=max_results, prompt_path=prompt_path)
    raise RuntimeError(f"Unknown planner: {name}")


def _extract_python(response: str) -> str:
    match = re.search(r"```(?:python)?\s*(.*?)```", response, re.DOTALL)
    code = match.group(1) if match else response
    code = code.strip()
    if not code:
        raise RuntimeError("Model planner returned empty code")
    if "result" not in code:
        raise RuntimeError("Model planner code must set `result`")
    return code


def _planner_task_view(task: BenchmarkTask) -> dict[str, object]:
    metadata = {
        key: value
        for key, value in task.metadata.items()
        if key not in {"canary", "encrypted"}
    }
    return {
        "id": task.id,
        "question": task.question,
        "choices": task.choices,
        "metadata": metadata,
    }


def _safe_id(value: str) -> str:
    return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)[:80]
