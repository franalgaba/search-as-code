# API Reference

This is a compact reference for the public Python surface.

## Data Models

```python
from search_as_code import SearchResult, Document
```

`SearchResult`

- `title: str`
- `url: str`
- `snippet: str`
- `score: float | None`
- `source: str | None`
- `metadata: dict[str, Any]`

`Document`

- `url: str`
- `text: str`
- `title: str | None`
- `status_code: int | None`
- `content_type: str | None`
- `metadata: dict[str, Any]`

Both objects support `.get(key, default)` to make generated code more forgiving.

## SDK

```python
from search_as_code import SearchSDK, make_provider

sdk = SearchSDK(make_provider("duckduckgo"))
```

Search:

```python
sdk.search.web("query", limit=10)
sdk.search.web_many(["q1", "q2"], limit_per_query=10, concurrency=8)
```

Fetch:

```python
sdk.fetch.url("https://example.com")
sdk.fetch.urls(["https://example.com"], concurrency=8)
```

curl.md markdown conversion:

```python
sdk.markdown.url("https://example.com")
sdk.markdown.urls(["https://example.com"], concurrency=8)
sdk.markdown.convert_url("https://example.com")
```

Filter:

```python
sdk.filter.unique_urls(results)
sdk.filter.domains(results, include=["example.com"], exclude=["spam.example"])
```

Rank:

```python
sdk.rank.lexical("query terms", results)
```

Render:

```python
sdk.render.markdown(results_or_documents, max_chars=8000)
```

## Runner

```python
from search_as_code.runner import CodeRunner

result = CodeRunner(provider_name="memory").run_file("pipeline.py").json()
```

The pipeline file receives `sdk` and should set `result` or `output`.
