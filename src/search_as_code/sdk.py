from __future__ import annotations

import concurrent.futures
import math
import re
from collections.abc import Iterable, Sequence
from urllib.parse import quote, urlparse

from search_as_code.models import Document, SearchResult
from search_as_code.providers import SearchProvider


class SearchSDK:
    def __init__(self, provider: SearchProvider) -> None:
        self.search = SearchNamespace(provider)
        self.fetch = FetchNamespace(provider)
        self.markdown = MarkdownNamespace(provider)
        self.filter = FilterNamespace()
        self.rank = RankNamespace()
        self.render = RenderNamespace()


class SearchNamespace:
    def __init__(self, provider: SearchProvider) -> None:
        self._provider = provider

    def web(self, query: str, limit: int = 10) -> list[SearchResult]:
        return self._provider.search(query, limit=limit)

    def web_many(
        self,
        queries: Sequence[str] | Sequence[dict[str, str]],
        limit_per_query: int = 10,
        concurrency: int = 8,
    ) -> list[list[SearchResult]]:
        query_strings = [_query_text(query) for query in queries]
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [
                executor.submit(self.web, query, limit_per_query)
                for query in query_strings
            ]
            return [future.result() for future in futures]


class FetchNamespace:
    def __init__(self, provider: SearchProvider) -> None:
        self._provider = provider

    def url(self, url: str) -> Document:
        return self._provider.fetch(url)

    def urls(self, urls: Sequence[str], concurrency: int = 8) -> list[Document]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(self.url, url) for url in urls]
            return [future.result() for future in futures]


class MarkdownNamespace:
    def __init__(self, provider: SearchProvider, base_url: str = "https://curl.md") -> None:
        self._provider = provider
        self._base_url = base_url.rstrip("/")

    def url(self, url: str) -> Document:
        markdown_url = self.convert_url(url)
        document = self._provider.fetch(markdown_url)
        return Document(
            url=url,
            text=document.text,
            title=document.title,
            status_code=document.status_code,
            content_type=document.content_type,
            metadata={**document.metadata, "markdown_url": markdown_url, "source": "curl.md"},
        )

    def urls(self, urls: Sequence[str], concurrency: int = 8) -> list[Document]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(self.url, url) for url in urls]
            return [future.result() for future in futures]

    def convert_url(self, url: str) -> str:
        return f"{self._base_url}/{quote(url, safe=':/?#[]@!$&()*+,;=%')}"


class FilterNamespace:
    def unique_urls(self, results: Iterable[SearchResult]) -> list[SearchResult]:
        seen: set[str] = set()
        unique_results: list[SearchResult] = []
        for result in results:
            key = _canonical_url(result.url)
            if key in seen:
                continue
            seen.add(key)
            unique_results.append(result)
        return unique_results

    def domains(
        self,
        results: Iterable[SearchResult],
        include: Sequence[str] | None = None,
        exclude: Sequence[str] | None = None,
    ) -> list[SearchResult]:
        include_domains = tuple(include or [])
        exclude_domains = tuple(exclude or [])
        filtered = []
        for result in results:
            host = urlparse(result.url).netloc.lower()
            if include_domains and not host.endswith(include_domains):
                continue
            if exclude_domains and host.endswith(exclude_domains):
                continue
            filtered.append(result)
        return filtered


class RankNamespace:
    def lexical(self, query: str, results: Sequence[SearchResult]) -> list[SearchResult]:
        terms = _terms(query)
        scored = [
            (_bm25_like_score(terms, f"{result.title} {result.snippet}"), result)
            for result in results
        ]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            SearchResult(
                title=result.title,
                url=result.url,
                snippet=result.snippet,
                score=score,
                source=result.source,
                metadata=result.metadata,
            )
            for score, result in scored
        ]


class RenderNamespace:
    def markdown(
        self,
        results: Sequence[SearchResult] | Sequence[Document] | Sequence[dict[str, object]],
        max_chars: int = 8000,
    ) -> str:
        sections: list[str] = []
        total = 0
        for index, item in enumerate(results, start=1):
            section = _render_item(index, item)
            if total + len(section) > max_chars:
                break
            sections.append(section)
            total += len(section)
        return "\n\n".join(sections)


def _query_text(query: str | dict[str, str]) -> str:
    if isinstance(query, str):
        return query
    return query["query"]


def _render_item(index: int, item: SearchResult | Document | dict[str, object]) -> str:
    if isinstance(item, dict):
        title = str(item.get("title") or item.get("url") or "Untitled")
        url = str(item.get("url") or "")
        text = str(item.get("text") or item.get("snippet") or "")
        return f"### {index}. {title}\nURL: {url}\n{text}".strip()

    if isinstance(item, SearchResult):
        title = item.title or item.url
        snippet = item.snippet.strip()
        score = f"\nScore: {item.score:.4f}" if item.score is not None else ""
        return f"### {index}. {title}\nURL: {item.url}{score}\n{snippet}".strip()

    title = item.title or item.url
    return f"### {index}. {title}\nURL: {item.url}\n{item.text.strip()}".strip()


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    return f"{host}{path}"


def _terms(query: str) -> list[str]:
    return [term.lower() for term in re.findall(r"[a-zA-Z0-9_:-]+", query) if len(term) > 2]


def _bm25_like_score(terms: Sequence[str], text: str) -> float:
    if not terms:
        return 0.0
    words = _terms(text)
    if not words:
        return 0.0
    length_norm = 1.0 / math.sqrt(len(words))
    return sum(words.count(term) for term in terms) * length_norm
