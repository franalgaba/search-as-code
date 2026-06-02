from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html import unescape
from typing import Protocol

from search_as_code.models import Document, SearchResult


class ProviderError(RuntimeError):
    pass


class SearchProvider(Protocol):
    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        ...

    def fetch(self, url: str) -> Document:
        ...


class MemoryProvider:
    def __init__(self, documents: list[Document] | None = None) -> None:
        self._documents = documents or _default_memory_documents()

    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        terms = _terms(query)
        scored = []
        for document in self._documents:
            haystack = f"{document.title or ''} {document.text}".lower()
            score = sum(haystack.count(term) for term in terms)
            if score:
                scored.append((score, document))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            SearchResult(
                title=document.title or document.url,
                url=document.url,
                snippet=document.text[:240],
                score=float(score),
                source="memory",
            )
            for score, document in scored[:limit]
        ]

    def fetch(self, url: str) -> Document:
        for document in self._documents:
            if document.url == url:
                return document
        raise ProviderError(f"Memory document not found: {url}")


class DuckDuckGoProvider:
    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        params = urllib.parse.urlencode({"q": query})
        request = urllib.request.Request(
            f"https://html.duckduckgo.com/html/?{params}",
            headers={"User-Agent": _user_agent()},
        )
        html = _open_text(request)
        return _parse_duckduckgo_results(html, limit)

    def fetch(self, url: str) -> Document:
        request = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(2_000_000)
            content_type = response.headers.get("content-type")
            text = raw.decode(_encoding_from_content_type(content_type), errors="replace")
            return Document(
                url=url,
                text=_html_to_text(text),
                status_code=response.status,
                content_type=content_type,
            )


class BraveSearchProvider:
    endpoint = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or os.environ.get("BRAVE_SEARCH_API_KEY")
        if not self._api_key:
            raise ProviderError("BRAVE_SEARCH_API_KEY is required for the brave provider")

    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        request = _json_get_request(
            self.endpoint,
            params={"q": query, "count": min(limit, 20)},
            headers={"X-Subscription-Token": self._api_key},
        )
        payload = json.loads(_open_text(request))
        raw_results = payload.get("web", {}).get("results", [])
        return [
            SearchResult(
                title=item.get("title") or item.get("url") or "",
                url=item.get("url") or "",
                snippet=item.get("description") or "",
                source="brave",
                metadata={"age": item.get("age"), "language": item.get("language")},
            )
            for item in raw_results[:limit]
            if item.get("url")
        ]

    def fetch(self, url: str) -> Document:
        return DuckDuckGoProvider().fetch(url)


class ParallelProvider:
    search_endpoint = "https://api.parallel.ai/v1/search"
    extract_endpoint = "https://api.parallel.ai/v1/extract"

    def __init__(
        self,
        api_key: str | None = None,
        mode: str | None = None,
        max_chars_total: int | None = None,
        client_model: str | None = None,
    ) -> None:
        self._api_key = api_key or os.environ.get("PARALLEL_API_KEY")
        if not self._api_key:
            raise ProviderError("PARALLEL_API_KEY is required for the parallel provider")
        self._mode = mode or os.environ.get("PARALLEL_SEARCH_MODE") or "advanced"
        self._max_chars_total = max_chars_total or _int_env("PARALLEL_MAX_CHARS_TOTAL")
        self._client_model = client_model or os.environ.get("PARALLEL_CLIENT_MODEL")
        self._session_id = os.environ.get("PARALLEL_SESSION_ID")

    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        payload = _without_none(
            {
                "objective": query,
                "search_queries": [_parallel_query(query)],
                "mode": self._mode,
                "max_chars_total": self._max_chars_total,
                "session_id": self._session_id,
                "client_model": self._client_model,
            }
        )
        response = self._post_json(self.search_endpoint, payload)
        self._session_id = response.get("session_id") or self._session_id
        search_id = response.get("search_id")
        return [
            SearchResult(
                title=item.get("title") or item.get("url") or "",
                url=item.get("url") or "",
                snippet="\n\n".join(item.get("excerpts") or []),
                source="parallel",
                metadata=_without_none(
                    {
                        "publish_date": item.get("publish_date"),
                        "search_id": search_id,
                        "session_id": self._session_id,
                        "rank": index,
                    }
                ),
            )
            for index, item in enumerate(response.get("results", [])[:limit], start=1)
            if item.get("url")
        ]

    def fetch(self, url: str) -> Document:
        payload = _without_none(
            {
                "urls": [url],
                "objective": "Extract the content most useful for answering the current research task.",
                "max_chars_total": self._max_chars_total,
                "session_id": self._session_id,
                "client_model": self._client_model,
            }
        )
        response = self._post_json(self.extract_endpoint, payload)
        self._session_id = response.get("session_id") or self._session_id
        errors = response.get("errors") or []
        if errors and not response.get("results"):
            raise ProviderError(errors[0].get("content") or f"Parallel extract failed: {url}")

        result = next(
            (item for item in response.get("results", []) if item.get("url") == url),
            None,
        )
        if not result:
            raise ProviderError(f"Parallel extract returned no result for: {url}")

        full_content = result.get("full_content")
        excerpts = result.get("excerpts") or []
        return Document(
            url=url,
            title=result.get("title"),
            text=full_content or "\n\n".join(excerpts),
            metadata=_without_none(
                {
                    "extract_id": response.get("extract_id"),
                    "session_id": self._session_id,
                    "excerpts": excerpts,
                }
            ),
        )

    def _post_json(self, endpoint: str, payload: dict[str, object]) -> dict[str, object]:
        request = _json_post_request(
            endpoint,
            payload=payload,
            headers={"x-api-key": self._api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            content = exc.read().decode("utf-8", errors="replace")
            raise ProviderError(f"Parallel API error {exc.code}: {content}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(str(exc)) from exc


def make_provider(name: str | None = None) -> SearchProvider:
    provider_name = (name or os.environ.get("SEARCH_AS_CODE_PROVIDER") or "duckduckgo").lower()
    if provider_name in {"duckduckgo", "ddg"}:
        return DuckDuckGoProvider()
    if provider_name == "brave":
        return BraveSearchProvider()
    if provider_name == "parallel":
        return ParallelProvider()
    if provider_name == "memory":
        return MemoryProvider()
    raise ProviderError(f"Unknown provider: {provider_name}")


def _default_memory_documents() -> list[Document]:
    return [
        Document(
            url="memory://mozilla-advisory",
            title="Mozilla Foundation Security Advisory",
            text="High impact CVE fixed in Firefox release. Vendor advisory includes affected product and fixed version.",
        ),
        Document(
            url="memory://chrome-release",
            title="Chrome Stable Channel Update",
            text="Stable channel has been updated. High CVE entries include fixes and version details.",
        ),
        Document(
            url="memory://python-taskgroup",
            title="Python asyncio TaskGroup",
            text="TaskGroup provides structured concurrency for asyncio tasks in Python.",
        ),
    ]


def _parse_duckduckgo_results(html: str, limit: int) -> list[SearchResult]:
    results: list[SearchResult] = []
    pattern = re.compile(
        r'<a rel="nofollow" class="result__a" href="(?P<href>.*?)".*?>(?P<title>.*?)</a>',
        re.DOTALL,
    )
    for match in pattern.finditer(html):
        url = _clean_duckduckgo_url(unescape(match.group("href")))
        title = _html_to_text(match.group("title"))
        if url and title:
            results.append(SearchResult(title=title, url=url, source="duckduckgo"))
        if len(results) >= limit:
            break
    return results


def _clean_duckduckgo_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    if "uddg" in query:
        return query["uddg"][0]
    return url


def _open_text(request: urllib.request.Request) -> str:
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise ProviderError(str(exc)) from exc


def _json_get_request(
    endpoint: str,
    params: dict[str, object],
    headers: dict[str, str] | None = None,
) -> urllib.request.Request:
    query = urllib.parse.urlencode(params)
    return urllib.request.Request(
        f"{endpoint}?{query}",
        headers=_json_headers(headers),
    )


def _json_post_request(
    endpoint: str,
    payload: dict[str, object],
    headers: dict[str, str] | None = None,
) -> urllib.request.Request:
    return urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers=_json_headers(headers),
    )


def _json_headers(extra_headers: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": _user_agent(),
    }
    headers.update(extra_headers or {})
    return headers


def _html_to_text(value: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(without_tags)).strip()


def _encoding_from_content_type(content_type: str | None) -> str:
    if not content_type:
        return "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type)
    return match.group(1) if match else "utf-8"


def _terms(query: str) -> list[str]:
    return [term.lower() for term in re.findall(r"[a-zA-Z0-9_:-]+", query) if len(term) > 2]


def _parallel_query(query: str) -> str:
    terms = _terms(query)
    if len(terms) <= 6:
        return query
    return " ".join(terms[:6])


def _int_env(name: str) -> int | None:
    value = os.environ.get(name)
    return int(value) if value else None


def _without_none(payload: dict[str, object | None]) -> dict[str, object]:
    return {key: value for key, value in payload.items() if value is not None}


def _user_agent() -> str:
    return "search-as-code/0.1 (+https://github.com/search-as-code/search-as-code)"
