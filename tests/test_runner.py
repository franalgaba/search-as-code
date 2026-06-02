import tempfile
import unittest
from pathlib import Path

from search_as_code.runner import CodeRunner


class CodeRunnerTest(unittest.TestCase):
    def test_runner_injects_sdk_and_serializes_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pipeline = Path(temp_dir) / "pipeline.py"
            pipeline.write_text(
                """
hits = sdk.search.web("Python TaskGroup", limit=1)
result = {"url": hits[0].url, "count": len(hits)}
""".strip(),
                encoding="utf-8",
            )

            output = CodeRunner(provider_name="memory").run_file(pipeline).json()

        self.assertEqual(output, {"url": "memory://python-taskgroup", "count": 1})


if __name__ == "__main__":
    unittest.main()

