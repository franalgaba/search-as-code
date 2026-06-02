from __future__ import annotations

import base64
import csv
import hashlib
import json
import urllib.error
import urllib.request
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sac_bench.models import BenchmarkTask


SUPPORTED_SUITES = {"browsecomp", "hle", "dsqa", "widesearch", "jsonl"}

PUBLIC_DATA_URLS = {
    "browsecomp": "https://openaipublic.blob.core.windows.net/simple-evals/browse_comp_test_set.csv",
}


class DatasetError(RuntimeError):
    pass


def load_tasks(
    suite: str,
    data_path: str | Path | None = None,
    limit: int | None = None,
) -> list[BenchmarkTask]:
    suite_name = suite.lower()
    if suite_name not in SUPPORTED_SUITES:
        supported = ", ".join(sorted(SUPPORTED_SUITES))
        raise DatasetError(f"Unknown suite '{suite}'. Supported suites: {supported}")

    if data_path is None:
        tasks = _sample_tasks(suite_name)
    else:
        tasks = _load_from_path(suite_name, Path(data_path))

    return tasks[:limit] if limit else tasks


def fetch_public_dataset(suite: str, output_path: str | Path) -> Path:
    suite_name = suite.lower()
    if suite_name not in PUBLIC_DATA_URLS:
        available = ", ".join(sorted(PUBLIC_DATA_URLS))
        raise DatasetError(
            f"No direct public download URL configured for '{suite}'. "
            f"Available fetch suites: {available}. Pass --data for local files."
        )
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(PUBLIC_DATA_URLS[suite_name])
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            output.write_bytes(response.read())
    except urllib.error.URLError as exc:
        raise DatasetError(str(exc)) from exc
    return output


def _load_from_path(suite: str, path: Path) -> list[BenchmarkTask]:
    if not path.exists():
        raise DatasetError(f"Dataset file does not exist: {path}")
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8") as file:
            rows = csv.DictReader(file)
            return _rows_to_tasks(suite, rows)
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        rows = _jsonl_rows(path)
        return _rows_to_tasks(suite, rows)
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else payload.get("data", [])
        return _rows_to_tasks(suite, rows)
    raise DatasetError(f"Unsupported dataset extension: {path.suffix}")


def _rows_to_tasks(suite: str, rows: Iterable[dict[str, Any]]) -> list[BenchmarkTask]:
    return [_row_to_task(suite, row, index) for index, row in enumerate(rows, start=1)]


def _jsonl_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _row_to_task(suite: str, row: dict[str, Any], index: int) -> BenchmarkTask:
    if suite == "browsecomp":
        return _browsecomp_task(row, index)
    if suite == "hle":
        task = _generic_task(
            row,
            index,
            question_keys=("question", "prompt"),
            answer_keys=("answer", "target"),
        )
        choices = _choices(row)
        return BenchmarkTask(
            id=task.id,
            question=task.question,
            answer=task.answer,
            aliases=task.aliases,
            choices=choices,
            metadata=task.metadata,
        )
    if suite == "dsqa":
        return _generic_task(
            row,
            index,
            question_keys=("question", "prompt", "query"),
            answer_keys=("answer", "answers", "gold_answers", "target"),
        )
    if suite == "widesearch":
        return _generic_task(
            row,
            index,
            question_keys=("question", "prompt", "query", "task"),
            answer_keys=("answer", "answers", "gold", "target_items"),
        )
    return _generic_task(row, index, question_keys=("question", "prompt", "query"), answer_keys=("answer", "target"))


def _browsecomp_task(row: dict[str, Any], index: int) -> BenchmarkTask:
    canary = str(row.get("canary") or "")
    problem = str(row.get("problem") or row.get("question") or row.get("prompt") or "")
    answer = str(row.get("answer") or "")
    if canary and problem and answer:
        problem = _decrypt_browsecomp(problem, canary)
        answer = _decrypt_browsecomp(answer, canary)
    answer_text, aliases = _answer_and_aliases(answer)
    task_id = str(row.get("id") or f"browsecomp_{index}")
    return BenchmarkTask(
        id=task_id,
        question=problem,
        answer=answer_text,
        aliases=aliases,
        metadata={
            "problem_topic": row.get("problem_topic"),
            "canary": canary,
            "encrypted": bool(canary),
        },
    )


def _generic_task(
    row: dict[str, Any],
    index: int,
    question_keys: Iterable[str],
    answer_keys: Iterable[str],
) -> BenchmarkTask:
    question = _first_text(row, question_keys)
    answer_value = _first_value(row, answer_keys)
    answer, aliases = _answer_and_aliases(answer_value)
    task_id = str(row.get("id") or row.get("task_id") or row.get("question_id") or index)
    return BenchmarkTask(
        id=task_id,
        question=question,
        answer=answer,
        aliases=aliases,
        metadata={
            key: value
            for key, value in row.items()
            if key not in {"question", "prompt", "query", "answer", "target"}
        },
    )


def _first_text(row: dict[str, Any], keys: Iterable[str]) -> str:
    value = _first_value(row, keys)
    if value is None:
        raise DatasetError(f"Dataset row is missing a question field: {row}")
    return str(value)


def _first_value(row: dict[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    return None


def _answer_and_aliases(value: Any) -> tuple[str | None, list[str]]:
    if value is None:
        return None, []
    if isinstance(value, list):
        texts = [str(item) for item in value]
        return (texts[0], texts[1:]) if texts else (None, [])
    if isinstance(value, dict):
        for key in ("answer", "value", "text"):
            if key in value:
                return str(value[key]), []
        return json.dumps(value, ensure_ascii=False), []
    text = str(value)
    if "|" in text:
        values = [item.strip() for item in text.split("|") if item.strip()]
        return (values[0], values[1:]) if values else (None, [])
    return text, []


def _choices(row: dict[str, Any]) -> list[str]:
    value = row.get("choices") or row.get("options")
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except json.JSONDecodeError:
            return [item.strip() for item in value.split("|") if item.strip()]
    return []


def _decrypt_browsecomp(ciphertext_b64: str, password: str) -> str:
    encrypted = base64.b64decode(ciphertext_b64)
    key = _derive_key(password, len(encrypted))
    decrypted = bytes(a ^ b for a, b in zip(encrypted, key))
    return decrypted.decode()


def _derive_key(password: str, length: int) -> bytes:
    digest = hashlib.sha256(password.encode()).digest()
    return digest * (length // len(digest)) + digest[: length % len(digest)]


def _sample_tasks(suite: str) -> list[BenchmarkTask]:
    sample_path = Path("benchmarks") / "samples" / f"{suite}.jsonl"
    if sample_path.exists():
        return _load_from_path(suite, sample_path)
    return [
        BenchmarkTask(
            id=f"{suite}_smoke_1",
            question="What Python feature provides structured concurrency for asyncio tasks?",
            answer="TaskGroup",
            aliases=["asyncio TaskGroup", "Python asyncio TaskGroup"],
            metadata={"sample": True},
        )
    ]
