import tempfile
import unittest
from pathlib import Path

from sac_bench.datasets import load_tasks
from sac_bench.datasets import _decrypt_browsecomp
from sac_bench.planner import ModelPlanner
from sac_bench.runner import BenchmarkRunner
from sac_bench.scoring import list_f1, score_prediction


class BenchmarkTest(unittest.TestCase):
    def test_loads_builtin_browsecomp_sample(self) -> None:
        tasks = load_tasks("browsecomp", limit=1)

        self.assertEqual(tasks[0].id, "browsecomp_smoke_1")
        self.assertIn("structured concurrency", tasks[0].question)
        self.assertEqual(tasks[0].answer, "TaskGroup")

    def test_decrypts_browsecomp_ciphertext(self) -> None:
        password = "canary"
        ciphertext = "iWWXom8="

        self.assertEqual(_decrypt_browsecomp(ciphertext, password), "hello")

    def test_scores_exact_alias_match(self) -> None:
        task = load_tasks("browsecomp", limit=1)[0]

        score = score_prediction(task, "Python asyncio TaskGroup", "browsecomp")

        self.assertEqual(score, 1.0)

    def test_scores_widesearch_list_f1(self) -> None:
        score = list_f1("alpha; beta; gamma", ["alpha|gamma|delta"])

        self.assertAlmostEqual(score, 0.6666666666666666)

    def test_runner_writes_jsonl_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "run.jsonl"
            runner = BenchmarkRunner(
                suite="browsecomp",
                provider="memory",
                limit=1,
                output_path=output,
                planner_name="template",
            )

            results = runner.run()

            self.assertEqual(len(results), 1)
            self.assertTrue(output.read_text(encoding="utf-8").strip())

    def test_model_planner_writes_code_per_sample(self) -> None:
        class FakeClient:
            model = "fake-model"

            def complete(self, prompt: str, max_output_tokens: int = 800) -> str:
                self.prompt = prompt
                return """
```python
question = "x"
result = {"question": question, "context": "evidence"}
```
"""

        task = load_tasks("browsecomp", limit=1)[0]
        client = FakeClient()
        code = ModelPlanner(client).plan(task, "browsecomp")  # type: ignore[arg-type]

        self.assertIn("result =", code)
        self.assertIn(task.question, client.prompt)
        self.assertNotIn('"answer"', client.prompt)
        self.assertNotIn('"aliases"', client.prompt)


if __name__ == "__main__":
    unittest.main()
