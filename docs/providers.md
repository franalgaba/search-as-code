# Providers

Search as Code providers implement a small contract:

```python
search(query: str, limit: int = 10) -> list[SearchResult]
fetch(url: str) -> Document
```

The SDK keeps provider-specific details behind this interface so generated
pipelines can stay portable.

## memory

Deterministic in-memory provider for tests, examples, and offline smoke runs.

```bash
uv run sac --provider memory search "Python TaskGroup"
```

## duckduckgo

No-key HTML search fallback. Useful for demos and low-stakes experiments.

```bash
uv run sac --provider duckduckgo search "site:python.org asyncio TaskGroup"
```

Aliases: `duckduckgo`, `ddg`.

## brave

Uses Brave Search API.

```bash
BRAVE_SEARCH_API_KEY=... uv run sac --provider brave search "structured concurrency Python"
```

## parallel

Uses Parallel Search and Extract APIs.

```bash
PARALLEL_API_KEY=... uv run sac --provider parallel search "latest AI search benchmark"
```

Optional environment variables:

- `PARALLEL_SEARCH_MODE`
- `PARALLEL_MAX_CHARS_TOTAL`
- `PARALLEL_CLIENT_MODEL`
- `PARALLEL_SESSION_ID`

## Adding Providers

Add a class in `src/search_as_code/providers.py` that implements:

```python
def search(self, query: str, limit: int = 10) -> list[SearchResult]: ...
def fetch(self, url: str) -> Document: ...
```

Then register it in `make_provider`.

Provider implementations should:

- preserve useful provider metadata in `.metadata`
- raise `ProviderError` for provider-specific failures
- keep request configuration explicit through environment variables
- avoid adding hard dependencies unless the provider needs them

## curl.md Primitive

curl.md is exposed as an SDK primitive instead of a provider:

```python
sdk.markdown.url("https://example.com")
sdk.markdown.urls(["https://example.com"])
```

This wraps the current provider's `fetch()` around a `https://curl.md/<url>`
request and returns a `Document` whose `.url` is the original URL. Metadata
includes `markdown_url` and `source = "curl.md"`.
