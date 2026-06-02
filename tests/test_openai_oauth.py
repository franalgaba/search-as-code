import base64
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from search_as_code.openai_oauth import (
    OpenAIOAuthConfig,
    discover_auth_file,
    load_oauth_token,
)


class OpenAIOAuthTest(unittest.TestCase):
    def test_discovers_codex_home_auth_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            auth_file = Path(temp_dir) / "auth.json"
            auth_file.write_text("{}", encoding="utf-8")

            with patch.dict(os.environ, {"CODEX_HOME": temp_dir}, clear=True):
                self.assertEqual(discover_auth_file(), auth_file)

    def test_loads_fresh_nested_codex_token(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            auth_file = Path(temp_dir) / "auth.json"
            auth_file.write_text(
                json.dumps({"tokens": {"access_token": _jwt(exp_offset=3600)}}),
                encoding="utf-8",
            )

            token = load_oauth_token(
                OpenAIOAuthConfig(auth_file=auth_file, write_back=False)
            )

        self.assertEqual(token.source, str(auth_file))
        self.assertTrue(token.access_token)

    @patch("search_as_code.openai_oauth.urllib.request.urlopen")
    def test_refreshes_expired_token_and_writes_back(self, urlopen: Mock) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            auth_file = Path(temp_dir) / "auth.json"
            auth_file.write_text(
                json.dumps(
                    {
                        "tokens": {
                            "access_token": _jwt(exp_offset=-60),
                            "refresh_token": "old-refresh",
                        }
                    }
                ),
                encoding="utf-8",
            )
            urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
                {
                    "access_token": _jwt(exp_offset=3600),
                    "refresh_token": "new-refresh",
                }
            ).encode()

            token = load_oauth_token(OpenAIOAuthConfig(auth_file=auth_file))

            payload = json.loads(auth_file.read_text(encoding="utf-8"))

        self.assertTrue(token.access_token)
        self.assertEqual(payload["tokens"]["refresh_token"], "new-refresh")


def _jwt(exp_offset: int) -> str:
    header = _b64({"alg": "none"})
    payload = _b64({"exp": int(time.time()) + exp_offset})
    return f"{header}.{payload}.signature"


def _b64(payload: dict[str, int | str]) -> str:
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    return encoded.rstrip("=")


if __name__ == "__main__":
    unittest.main()
