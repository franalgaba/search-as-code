# Contributing

Thanks for considering a contribution.

## Development Setup

```bash
uv sync
uv run python -m unittest discover -s tests
```

## Project Principles

- Keep the SDK small and stable.
- Prefer provider-neutral primitives over provider-specific pipeline code.
- Keep generated-code execution explicit and inspectable.
- Do not treat the built-in runner as a sandbox.
- Add tests for provider parsing, dataset loading, and benchmark behavior.

## Pull Requests

Good PRs usually include:

- a focused change
- tests or a clear explanation of why tests are not applicable
- docs updates for user-visible behavior
- no unrelated formatting churn
- no committed secrets, downloaded benchmark datasets, or generated run outputs

## Adding Benchmarks

Add dataset loading in `src/sac_bench/datasets.py`, scoring in
`src/sac_bench/scoring.py` when needed, and a tiny smoke fixture under
`benchmarks/samples/`.

Full benchmark datasets should be downloaded into `benchmarks/data/`, which is
ignored by git.

## Adding Providers

Add a provider class in `src/search_as_code/providers.py`, register it in
`make_provider`, and add tests using mocked HTTP responses.

