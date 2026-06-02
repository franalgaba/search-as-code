# Search as Code

Search as Code is an experimental open-source runtime for **code-generated
search**. Instead of giving an agent a single opaque `search(query)` tool, the
agent writes a small Python retrieval program against a stable SDK:

```python
groups = sdk.search.web_many(queries, limit_per_query=8)
hits = [hit for group in groups for hit in group]
hits = sdk.filter.unique_urls(hits)
docs = []
for hit in sdk.rank.lexical(question, hits)[:5]:
    try:
        docs.append(sdk.fetch.url(hit.url))
    except Exception:
        pass

result = {
    "question": question,
    "context": sdk.render.markdown(docs, max_chars=8000),
}
```

This repository is inspired by Perplexity Research's
["Rethinking Search as Code Generation"](https://research.perplexity.ai/articles/rethinking-search-as-code-generation).
It does **not** reproduce Perplexity's private infrastructure, ranking stack,
sandboxing, models, or benchmark setup. It provides an open, hackable interface
for experimenting with the architecture.

## Status

This is an early prototype. The SDK and CLI are usable, but the runner is not a
security sandbox and benchmark scores should be treated as research output, not
claims of parity with commercial systems.

## What Is Included

- `search_as_code`: Python SDK and `sac` CLI for running generated pipelines.
- `sac_bench`: benchmark harness that asks a model to write per-sample retrieval
  code, executes it through `sac`, then scores outputs.
- `skills/search-as-code/SKILL.md`: an agent-facing skill prompt for harnesses
  that support skill files.
- Built-in providers:
  - `memory`: deterministic local provider for tests and examples.
  - `duckduckgo` / `ddg`: no-key HTML search fallback.
  - `brave`: Brave Search API via `BRAVE_SEARCH_API_KEY`.
  - `parallel`: Parallel Search and Extract APIs via `PARALLEL_API_KEY`.
- OpenAI OAuth helper for local Codex/ChatGPT auth files.

## Install

This repo uses `uv` and keeps uv's cache inside the workspace through
`pyproject.toml`.

```bash
uv sync
```

Run tests:

```bash
uv run python -m unittest discover -s tests
```

The same common commands are available through `make`:

```bash
make test
make search-example
make pipeline-example
make bench-example
```

## Quick Start

Run a single search:

```bash
uv run sac --provider memory search "Python TaskGroup" --limit 1
```

Run a generated pipeline:

```bash
uv run sac --provider duckduckgo run examples/vendor_advisory_pipeline.py
```

Use Parallel:

```bash
PARALLEL_API_KEY=... \
uv run sac --provider parallel search "latest AI search API benchmarks" --limit 5
```

## Writing Pipelines

`sac run` injects an initialized `sdk` variable into a Python file. The file must
set `result` or `output` to a JSON-serializable value.

```python
queries = [
    "site:mozilla.org/en-US/security/advisories high CVE fixed",
    "site:chromereleases.googleblog.com high CVE stable channel updated",
]

groups = sdk.search.web_many(queries, limit_per_query=5, concurrency=4)
hits = [hit for group in groups for hit in group]
hits = sdk.filter.unique_urls(hits)
hits = sdk.filter.domains(hits, include=["mozilla.org", "googleblog.com"])
hits = sdk.rank.lexical("CVE high severity fixed version", hits)

result = sdk.render.markdown(hits[:10], max_chars=6000)
```

Available SDK primitives:

```python
sdk.search.web(query, limit=10)
sdk.search.web_many(queries, limit_per_query=10, concurrency=8)
sdk.fetch.url(url)
sdk.fetch.urls(urls, concurrency=8)
sdk.markdown.url(url)
sdk.markdown.urls(urls, concurrency=8)
sdk.filter.unique_urls(results)
sdk.filter.domains(results, include=[...], exclude=[...])
sdk.rank.lexical(query, results)
sdk.render.markdown(results, max_chars=8000)
```

Objects returned by the SDK are dataclasses:

- `SearchResult`: `.title`, `.url`, `.snippet`, `.score`, `.source`,
  `.metadata`
- `Document`: `.url`, `.text`, `.title`, `.status_code`, `.content_type`,
  `.metadata`

They also support `.get(key, default)` for generated-code tolerance.

## Harness Integration

The intended harness boundary is one tool:

```text
run_search_code(code: str, provider: str) -> JSON
```

That tool should:

1. Write `code` to a temporary Python file.
2. Run `uv run sac --provider <provider> run <file>`.
3. Return the JSON result plus logs/artifacts.
4. Execute in a real sandbox if the code is model-generated.

Do not expose every SDK method as a separate model tool call if the goal is
"code mode for search." The point is to let the model generate one retrieval
program that fans out, fetches, filters, joins, parses, and summarizes evidence.

## Benchmarks

Run an offline smoke benchmark:

```bash
uv run sac-bench run --suite browsecomp --provider memory --planner template --limit 1
```

Download BrowseComp's public CSV locally:

```bash
uv run sac-bench fetch --suite browsecomp --output benchmarks/data/browsecomp.csv
```

Run a small model-planned benchmark with Parallel and OpenAI OAuth:

```bash
PARALLEL_API_KEY=... \
OPENAI_AUTH_MODE=oauth \
OPENAI_MODEL=gpt-5.5 \
OPENAI_REASONING_EFFORT=low \
uv run sac-bench run \
  --suite browsecomp \
  --data benchmarks/data/browsecomp.csv \
  --provider parallel \
  --planner model \
  --openai \
  --judge \
  --limit 10 \
  --output runs/browsecomp-small.jsonl
```

See [docs/benchmarks.md](docs/benchmarks.md) for supported formats, caveats, and
scoring behavior.

## OpenAI OAuth

For local Codex/ChatGPT OAuth credentials:

```bash
uv run sac-openai-oauth status
OPENAI_AUTH_MODE=oauth OPENAI_MODEL=gpt-5.5 uv run sac-bench ...
```

The OAuth helper searches:

1. `$OPENAI_OAUTH_FILE`
2. `$CHATGPT_LOCAL_HOME/auth.json`
3. `$CODEX_HOME/auth.json`
4. `~/.chatgpt-local/auth.json`
5. `~/.codex/auth.json`

Auth files and tokens are password-equivalent secrets. Do not commit them.

## Parallel And curl.md

Parallel and curl.md solve different parts of the retrieval pipeline:

- **Parallel** is a provider. It discovers sources with Search and extracts page
  evidence with Extract.
- **curl.md** is a markdown conversion primitive. It takes a URL you already
  found and returns a cleaner markdown representation.

When `--provider parallel` is active:

```python
hits = sdk.search.web("official API docs", limit=5)  # Parallel Search
doc = sdk.fetch.url(hits[0].url)                     # Parallel Extract
```

Use curl.md when markdown formatting is the desired fetch behavior:

```python
hits = sdk.search.web("official API docs", limit=5)
docs = sdk.markdown.urls([hit.url for hit in hits])
result = sdk.render.markdown(docs)
```

Rule of thumb: use `sdk.fetch` for provider-native extraction, and
`sdk.markdown` when the downstream model should see markdown-normalized page
content.

## Security

`sac run` executes Python code. It is not a security boundary. Use a locked-down
container, VM, Firecracker microVM, or equivalent sandbox before running
untrusted generated code.

See [SECURITY.md](SECURITY.md).

## Documentation

- [Architecture](docs/architecture.md)
- [Benchmarks](docs/benchmarks.md)
- [Providers](docs/providers.md)
- [Harness integration](docs/harness.md)
- [API reference](docs/api.md)
- [Development](docs/development.md)

## Roadmap

- Sandboxed execution backend.
- Resumable and concurrent benchmark runner with rate limits.
- More provider adapters: Exa, SerpAPI, Tavily, Kagi, local indexes.
- Persistent state helpers for multi-turn research trajectories.
- Better planner prompts and repair loops for generated-code reliability.

## License

MIT. See [LICENSE](LICENSE).
