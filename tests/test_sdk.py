import unittest
from unittest.mock import Mock, patch

from search_as_code import (
    Document,
    MemoryProvider,
    ParallelProvider,
    SearchSDK,
    SearchResult,
)


class SearchSDKTest(unittest.TestCase):
    def test_web_many_preserves_query_order(self) -> None:
        sdk = SearchSDK(MemoryProvider())

        results = sdk.search.web_many(["Python TaskGroup", "Chrome CVE"], limit_per_query=1)

        self.assertEqual(results[0][0].url, "memory://python-taskgroup")
        self.assertEqual(results[1][0].url, "memory://chrome-release")

    def test_unique_urls_canonicalizes_www_and_trailing_slash(self) -> None:
        sdk = SearchSDK(MemoryProvider())
        results = [
            SearchResult(title="A", url="https://www.example.com/path/"),
            SearchResult(title="B", url="https://example.com/path"),
        ]

        unique = sdk.filter.unique_urls(results)

        self.assertEqual(len(unique), 1)
        self.assertEqual(unique[0].title, "A")

    def test_domain_filter_includes_and_excludes_hosts(self) -> None:
        sdk = SearchSDK(MemoryProvider())
        results = [
            SearchResult(title="Keep", url="https://docs.python.org/3/library/asyncio.html"),
            SearchResult(title="Drop", url="https://example.com/python"),
        ]

        filtered = sdk.filter.domains(results, include=["python.org"])

        self.assertEqual([result.title for result in filtered], ["Keep"])

    def test_lexical_rank_promotes_relevant_text(self) -> None:
        sdk = SearchSDK(MemoryProvider())
        results = [
            SearchResult(title="Low", url="memory://low", snippet="general release notes"),
            SearchResult(title="High", url="memory://high", snippet="CVE CVE advisory fixed version"),
        ]

        ranked = sdk.rank.lexical("CVE fixed version", results)

        self.assertEqual(ranked[0].title, "High")
        self.assertIsNotNone(ranked[0].score)

    def test_render_markdown_supports_documents(self) -> None:
        sdk = SearchSDK(MemoryProvider())
        markdown = sdk.render.markdown(
            [Document(url="memory://doc", title="Doc", text="Useful evidence")]
        )

        self.assertIn("### 1. Doc", markdown)
        self.assertIn("Useful evidence", markdown)

    def test_records_support_get_for_generated_code(self) -> None:
        result = SearchResult(title="Hit", url="https://example.com", snippet="Text")
        document = Document(url="https://example.com", title="Doc", text="Body")

        self.assertEqual(result.get("title"), "Hit")
        self.assertEqual(document.get("url"), "https://example.com")
        self.assertEqual(document.get("missing", "fallback"), "fallback")

    def test_render_markdown_supports_dict_fallback_items(self) -> None:
        sdk = SearchSDK(MemoryProvider())
        markdown = sdk.render.markdown(
            [
                Document(url="https://example.com/a", title="Doc", text="Body"),
                {"url": "https://example.com/b", "title": "Fallback", "text": "Fetch failed"},
            ]
        )

        self.assertIn("### 2. Fallback", markdown)
        self.assertIn("Fetch failed", markdown)

    def test_markdown_convert_url_uses_curl_md(self) -> None:
        sdk = SearchSDK(MemoryProvider())

        url = sdk.markdown.convert_url("https://example.com/docs?a=1")

        self.assertEqual(url, "https://curl.md/https://example.com/docs?a=1")

    def test_markdown_url_fetches_curl_md_and_preserves_original_url(self) -> None:
        provider = MemoryProvider(
            [
                Document(
                    url="https://curl.md/https://example.com/docs",
                    title="Markdown",
                    text="# Markdown content",
                )
            ]
        )
        sdk = SearchSDK(provider)

        document = sdk.markdown.url("https://example.com/docs")

        self.assertEqual(document.url, "https://example.com/docs")
        self.assertEqual(document.text, "# Markdown content")
        self.assertEqual(document.metadata["markdown_url"], "https://curl.md/https://example.com/docs")
        self.assertEqual(document.metadata["source"], "curl.md")

    @patch("search_as_code.providers.urllib.request.urlopen")
    def test_parallel_search_maps_excerpts_to_search_results(self, urlopen: Mock) -> None:
        urlopen.return_value.__enter__.return_value.read.return_value = (
            b'{"search_id":"search_1","session_id":"session_1","results":[{"url":"https://example.com","title":"Example","publish_date":"2026-01-01","excerpts":["One","Two"]}]}'
        )

        provider = ParallelProvider(api_key="test-key")
        results = provider.search("latest example result", limit=5)

        self.assertEqual(results[0].title, "Example")
        self.assertEqual(results[0].snippet, "One\n\nTwo")
        self.assertEqual(results[0].source, "parallel")
        self.assertEqual(results[0].metadata["search_id"], "search_1")

    @patch("search_as_code.providers.urllib.request.urlopen")
    def test_parallel_fetch_maps_extract_to_document(self, urlopen: Mock) -> None:
        urlopen.return_value.__enter__.return_value.read.return_value = (
            b'{"extract_id":"extract_1","session_id":"session_1","results":[{"url":"https://example.com","title":"Example","excerpts":["Excerpt"],"full_content":"Full content"}],"errors":[]}'
        )

        provider = ParallelProvider(api_key="test-key")
        document = provider.fetch("https://example.com")

        self.assertEqual(document.title, "Example")
        self.assertEqual(document.text, "Full content")
        self.assertEqual(document.metadata["extract_id"], "extract_1")


if __name__ == "__main__":
    unittest.main()
