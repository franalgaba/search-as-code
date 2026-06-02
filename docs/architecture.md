# Architecture

Search as Code moves control over retrieval from a fixed service pipeline into
agent-written code. The system keeps nondeterministic reasoning and deterministic
data processing in separate places:

- The agent plans evidence needs and writes code.
- The runner executes code with bounded resources.
- The SDK exposes retrieval, fetch, ranking, filtering, and rendering primitives.

## SDK Surface

The SDK is deliberately small:

```python
sdk.search.web(query, limit=10)
sdk.search.web_many(queries, limit_per_query=10, concurrency=8)
sdk.fetch.url(url)
sdk.fetch.urls(urls, concurrency=8)
sdk.markdown.url(url)
sdk.markdown.urls(urls, concurrency=8)
sdk.filter.unique_urls(results)
sdk.filter.domains(results, include=["example.com"])
sdk.rank.lexical("query terms", results)
sdk.render.markdown(results)
```

Higher-level pipelines should be written in ordinary Python. That keeps the SDK
general and lets task-specific logic live in generated code.

## Provider Contract

Providers implement:

```python
search(query: str, limit: int) -> list[SearchResult]
fetch(url: str) -> Document
```

The built-in SDK can use a web provider or a deterministic memory provider. New
providers should keep returned fields stable and avoid hiding ranking metadata.

## Provider Notes

`parallel` maps this contract onto Parallel's APIs:

- `search(query, limit)` sends `objective` and `search_queries` to `/v1/search`.
- `fetch(url)` sends the URL to `/v1/extract`.
- Response IDs, session IDs, publish dates, ranks, and excerpts are preserved in
  result metadata.

`curl.md` should usually remain outside the provider contract. It converts known
URLs into markdown; it does not discover URLs. A harness can expose it as a
separate URL reader or a pipeline can call it by prefixing URLs with
`https://curl.md/` before fetching.

## Runner Contract

`sac run` injects an initialized `sdk` variable into a Python file and serializes
the file's `result` or `output` variable as JSON.

The runner is intentionally explicit. Generated code can write intermediate
state to disk and load it later, making long trajectories easier to inspect than
implicit REPL state.
