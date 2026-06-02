# Harness Integration

The recommended harness integration is one tool:

```text
run_search_code(code: str, provider: str = "duckduckgo") -> JSON
```

The harness should write the generated code to a temporary file and run:

```bash
uv run sac --provider <provider> run <pipeline.py>
```

The pipeline receives `sdk` and must set `result` or `output`.

## Minimal Wrapper

```python
import json
import subprocess
import tempfile
from pathlib import Path


def run_search_code(code: str, provider: str = "duckduckgo") -> dict:
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "pipeline.py"
        path.write_text(code, encoding="utf-8")
        completed = subprocess.run(
            ["uv", "run", "sac", "--provider", provider, "run", str(path)],
            text=True,
            capture_output=True,
            check=False,
        )

    if completed.returncode != 0:
        return {"error": completed.stderr}
    return json.loads(completed.stdout)
```

## Agent Prompting

Use `skills/search-as-code/SKILL.md` as the agent-facing instruction block. It
teaches the model to fan out, deduplicate, fetch carefully, rank, and return
compact evidence.

## Security Boundary

This wrapper is not a sandbox. Put it behind a real sandbox before letting a
model or external user supply code.

Recommended production controls:

- no host filesystem write access except a temporary working directory
- network egress allowlist
- CPU and wall-clock time limits
- memory limit
- process count limit
- structured logs and artifacts
- explicit secret injection

## curl.md

Keep curl.md separate from search providers. A harness can expose a second tool:

```text
read_markdown_url(url: str) -> markdown
```

or generated pipelines can fetch `https://curl.md/<url>` when URL-to-markdown
normalization is useful. In Search as Code pipelines, prefer the core primitive:

```python
doc = sdk.markdown.url("https://example.com")
```
