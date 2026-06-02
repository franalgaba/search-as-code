from __future__ import annotations

import json
import re

from sac_bench.models import BenchmarkTask
from sac_bench.openai_client import OpenAIClient


def score_prediction(
    task: BenchmarkTask,
    prediction: str,
    suite: str,
    judge: OpenAIClient | None = None,
) -> float:
    if task.answer is None:
        return 0.0
    if suite == "widesearch":
        return list_f1(prediction, [task.answer, *task.aliases])
    exact_values = [task.answer, *task.aliases]
    if any(_normalize(prediction) == _normalize(value) for value in exact_values):
        return 1.0
    if any(_normalize(value) in _normalize(prediction) for value in exact_values):
        return 1.0
    if judge:
        return judge_score(task.question, prediction, exact_values, judge)
    return 0.0


def synthesize_answer(question: str, context: str, client: OpenAIClient) -> str:
    prompt = f"""
Answer the question using only the evidence below. Return the shortest exact answer possible.

Question:
{question}

Evidence:
{context}
""".strip()
    return client.complete(prompt, max_output_tokens=500).strip()


def judge_score(
    question: str,
    prediction: str,
    answers: list[str],
    client: OpenAIClient,
) -> float:
    prompt = f"""
Grade whether the prediction answers the question equivalently to any reference answer.
Return JSON only: {{"score": 0 or 1}}.

Question: {question}
Reference answers: {json.dumps(answers, ensure_ascii=False)}
Prediction: {prediction}
""".strip()
    try:
        payload = json.loads(client.complete(prompt, max_output_tokens=100))
    except (json.JSONDecodeError, ValueError):
        return 0.0
    return 1.0 if payload.get("score") == 1 else 0.0


def list_f1(prediction: str, references: list[str]) -> float:
    predicted = set(_items(prediction))
    expected = set()
    for reference in references:
        expected.update(_items(reference))
    if not predicted or not expected:
        return 0.0
    overlap = len(predicted & expected)
    precision = overlap / len(predicted)
    recall = overlap / len(expected)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _items(value: str) -> list[str]:
    parts = re.split(r"[\n;,|]+", value)
    return [_normalize(part) for part in parts if _normalize(part)]


def _normalize(value: str) -> str:
    text = value.strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"^[\"'`]+|[\"'`]+$", "", text)
    return text

