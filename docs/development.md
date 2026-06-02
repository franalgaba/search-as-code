# Development

## Requirements

- Python 3.10+
- uv

## Setup

```bash
uv sync
```

The project uses a tiny in-repo PEP 517 build backend so `uv run sac` works
without downloading a build backend.

## Tests

```bash
uv run python -m unittest discover -s tests
```

Compile check:

```bash
PYTHONPYCACHEPREFIX=.pycache uv run python -m compileall -q src tests
```

## Useful Commands

```bash
uv run sac --provider memory search "Python TaskGroup" --limit 1
uv run sac-bench list
uv run sac-bench run --suite browsecomp --provider memory --planner template --limit 1
uv run sac-openai-oauth status
```

## Generated Files

Do not commit:

- `.venv/`
- `.uv-cache/`
- `runs/`
- `benchmarks/data/`
- `__pycache__/`
- `.pycache/`

## Release Checklist

1. Run tests.
2. Run compile check.
3. Run memory provider CLI smoke tests.
4. Check docs links.
5. Ensure no credentials or downloaded datasets are staged.

