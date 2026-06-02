from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
DEFAULT_TOKEN_URL = "https://auth.openai.com/oauth/token"
DEFAULT_CODEX_BASE_URL = "https://chatgpt.com/backend-api/codex"


class OpenAIOAuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class OpenAIOAuthConfig:
    auth_file: Path
    client_id: str = DEFAULT_CLIENT_ID
    token_url: str = DEFAULT_TOKEN_URL
    base_url: str = DEFAULT_CODEX_BASE_URL
    refresh_margin_seconds: int = 300
    write_back: bool = True


@dataclass(frozen=True)
class OpenAIOAuthToken:
    access_token: str
    base_url: str
    source: str


def load_oauth_token(config: OpenAIOAuthConfig | None = None) -> OpenAIOAuthToken:
    resolved = config or default_oauth_config()
    payload = _read_auth_file(resolved.auth_file)
    access_token = _access_token(payload)
    refresh_token = _refresh_token(payload)

    if access_token and not _is_expiring(access_token, resolved.refresh_margin_seconds):
        return OpenAIOAuthToken(
            access_token=access_token,
            base_url=resolved.base_url,
            source=str(resolved.auth_file),
        )

    if not refresh_token:
        raise OpenAIOAuthError(
            f"No usable OAuth access token or refresh token found in {resolved.auth_file}"
        )

    refreshed = refresh_oauth_token(refresh_token, resolved)
    updated_payload = _merge_tokens(payload, refreshed)
    if resolved.write_back:
        _write_auth_file(resolved.auth_file, updated_payload)
    return OpenAIOAuthToken(
        access_token=_access_token(updated_payload) or refreshed["access_token"],
        base_url=resolved.base_url,
        source=str(resolved.auth_file),
    )


def default_oauth_config() -> OpenAIOAuthConfig:
    auth_file = discover_auth_file()
    return OpenAIOAuthConfig(
        auth_file=auth_file,
        client_id=os.environ.get("OPENAI_OAUTH_CLIENT_ID", DEFAULT_CLIENT_ID),
        token_url=os.environ.get("OPENAI_OAUTH_TOKEN_URL", DEFAULT_TOKEN_URL),
        base_url=os.environ.get("OPENAI_OAUTH_BASE_URL", DEFAULT_CODEX_BASE_URL),
        write_back=_bool_env("OPENAI_OAUTH_WRITE_BACK", default=True),
    )


def discover_auth_file() -> Path:
    explicit = os.environ.get("OPENAI_OAUTH_FILE")
    if explicit:
        return Path(explicit).expanduser()

    candidates = []
    for env_name in ("CHATGPT_LOCAL_HOME", "CODEX_HOME"):
        if os.environ.get(env_name):
            candidates.append(Path(os.environ[env_name]).expanduser() / "auth.json")
    candidates.extend(
        [
            Path.home() / ".chatgpt-local" / "auth.json",
            Path.home() / ".codex" / "auth.json",
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise OpenAIOAuthError(
        "No OpenAI OAuth auth file found. Set OPENAI_OAUTH_FILE or run Codex login first."
    )


def refresh_oauth_token(
    refresh_token: str,
    config: OpenAIOAuthConfig,
) -> dict[str, Any]:
    form = urllib.parse.urlencode(
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": config.client_id,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        config.token_url,
        data=form,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        content = exc.read().decode("utf-8", errors="replace")
        raise OpenAIOAuthError(f"OAuth refresh failed {exc.code}: {content}") from exc
    except urllib.error.URLError as exc:
        raise OpenAIOAuthError(str(exc)) from exc


def _read_auth_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise OpenAIOAuthError(f"OAuth auth file does not exist: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_auth_file(path: Path, payload: dict[str, Any]) -> None:
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    temp_path.replace(path)


def _merge_tokens(payload: dict[str, Any], refreshed: dict[str, Any]) -> dict[str, Any]:
    updated = dict(payload)
    tokens = dict(updated.get("tokens") or {})
    for key in ("access_token", "refresh_token", "id_token", "account_id"):
        if refreshed.get(key):
            tokens[key] = refreshed[key]
    updated["tokens"] = tokens
    updated["last_refresh"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return updated


def _access_token(payload: dict[str, Any]) -> str | None:
    return _token_value(payload, "access_token")


def _refresh_token(payload: dict[str, Any]) -> str | None:
    return _token_value(payload, "refresh_token")


def _token_value(payload: dict[str, Any], key: str) -> str | None:
    if isinstance(payload.get(key), str):
        return payload[key]
    tokens = payload.get("tokens")
    if isinstance(tokens, dict) and isinstance(tokens.get(key), str):
        return tokens[key]
    return None


def _is_expiring(token: str, margin_seconds: int) -> bool:
    expires_at = _jwt_exp(token)
    if expires_at is None:
        return False
    return expires_at <= int(time.time()) + margin_seconds


def _jwt_exp(token: str) -> int | None:
    parts = token.split(".")
    if len(parts) < 2:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        decoded = json.loads(base64.urlsafe_b64decode(payload.encode()))
    except (ValueError, json.JSONDecodeError):
        return None
    exp = decoded.get("exp")
    return int(exp) if isinstance(exp, int) else None


def _bool_env(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() not in {"0", "false", "no", "off"}

