import os
import json
import unittest
from unittest.mock import Mock, patch

from sac_bench.openai_client import OpenAIClient, OpenAIError


class OpenAIClientTest(unittest.TestCase):
    def test_uses_oauth_access_token_before_api_key(self) -> None:
        with patch.dict(
            os.environ,
            {
                "OPENAI_ACCESS_TOKEN": "oauth-token",
                "OPENAI_API_KEY": "api-key",
                "OPENAI_MODEL": "test-model",
            },
            clear=True,
        ):
            with patch("sac_bench.openai_client.urllib.request.urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = (
                    b'{"output_text":"answer"}'
                )

                result = OpenAIClient().complete("question")

        self.assertEqual(result, "answer")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.headers["Authorization"], "Bearer oauth-token")

    def test_missing_credentials_mentions_access_token_or_api_key(self) -> None:
        with patch.dict(
            os.environ,
            {"OPENAI_MODEL": "test-model", "OPENAI_AUTH_MODE": "api-key"},
            clear=True,
        ):
            with self.assertRaises(OpenAIError) as context:
                OpenAIClient(purpose="planning")

        self.assertIn("OAuth auth file", str(context.exception))

    def test_sends_reasoning_effort_when_configured(self) -> None:
        with patch.dict(
            os.environ,
            {
                "OPENAI_ACCESS_TOKEN": "oauth-token",
                "OPENAI_MODEL": "gpt-5.5",
                "OPENAI_REASONING_EFFORT": "low",
            },
            clear=True,
        ):
            with patch("sac_bench.openai_client.urllib.request.urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = (
                    b'{"output_text":"answer"}'
                )

                OpenAIClient().complete("question")

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "gpt-5.5")
        self.assertEqual(payload["reasoning"], {"effort": "low"})
        self.assertIs(payload["stream"], True)
        self.assertIs(payload["store"], False)

    def test_parses_streaming_response(self) -> None:
        with patch.dict(
            os.environ,
            {
                "OPENAI_ACCESS_TOKEN": "oauth-token",
                "OPENAI_MODEL": "gpt-5.5",
            },
            clear=True,
        ):
            with patch("sac_bench.openai_client.urllib.request.urlopen") as urlopen:
                response = urlopen.return_value.__enter__.return_value
                response.headers.get.return_value = "text/event-stream"
                response.read.return_value = (
                    b'data: {"type":"response.output_text.delta","delta":"ans"}\n\n'
                    b'data: {"type":"response.output_text.delta","delta":"wer"}\n\n'
                    b"data: [DONE]\n\n"
                )

                result = OpenAIClient().complete("question")

        self.assertEqual(result, "answer")


if __name__ == "__main__":
    unittest.main()
