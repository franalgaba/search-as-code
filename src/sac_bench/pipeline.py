from __future__ import annotations

import json
from pathlib import Path

from sac_bench.models import BenchmarkTask


def write_pipeline(task: BenchmarkTask, directory: Path, max_results: int = 8) -> Path:
    pipeline_path = directory / f"{_safe_id(task.id)}.py"
    pipeline_path.write_text(template_pipeline_source(task, max_results=max_results), encoding="utf-8")
    return pipeline_path


def template_pipeline_source(task: BenchmarkTask, max_results: int) -> str:
    question = json.dumps(task.question)
    return f"""
question = {question}
queries = [
    question,
    f"official source {{question}}",
    f"reference answer {{question}}",
]

groups = sdk.search.web_many(queries, limit_per_query={max_results}, concurrency=3)
hits = [hit for group in groups for hit in group]
hits = sdk.filter.unique_urls(hits)
ranked = sdk.rank.lexical(question, hits)

fetch_urls = [hit.url for hit in ranked[: min(5, len(ranked))]]
documents = []
for url in fetch_urls:
    try:
        documents.append(sdk.fetch.url(url))
    except Exception:
        pass

result = {{
    "question": question,
    "hit_count": len(ranked),
    "hits": ranked[:{max_results}],
    "documents": documents,
    "context": sdk.render.markdown(documents or ranked[:{max_results}], max_chars=12000),
}}
""".strip()


def _safe_id(value: str) -> str:
    return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)[:80]
