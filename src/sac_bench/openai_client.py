from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from search_as_code.openai_oauth import OpenAIOAuthError, load_oauth_token


class OpenAIError(RuntimeError):
    pass


class OpenAIClient:
    default_base_url = "https://api.openai.com/v1"

    def __init__(
        self,
        api_key: str | None = None,
        access_token: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        auth_mode: str | None = None,
        reasoning_effort: str | None = None,
        purpose: str = "OpenAI calls",
    ) -> None:
        credential = _resolve_credential(
            access_token=access_token,
            api_key=api_key,
            auth_mode=auth_mode,
        )
        self._access_token = credential.access_token
        self._model = model or os.environ.get("OPENAI_MODEL")
        self._reasoning_effort = reasoning_effort or os.environ.get("OPENAI_REASONING_EFFORT")
        self._base_url = _base_url(base_url, credential.base_url, self.default_base_url)
        if not self._access_token:
            raise OpenAIError(
                f"OpenAI OAuth auth file, OPENAI_ACCESS_TOKEN, or OPENAI_API_KEY is required for {purpose}"
            )
        if not self._model:
            raise OpenAIError(
                f"OPENAI_MODEL is required for {purpose}; "
                "set it to the model from your OpenAI subscription"
            )

    @property
    def model(self) -> str:
        return self._model

    def complete(self, prompt: str, max_output_tokens: int = 800) -> str:
        request = self._request(prompt)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return _read_response_text(response)
        except urllib.error.HTTPError as exc:
            content = exc.read().decode("utf-8", errors="replace")
            raise OpenAIError(f"OpenAI API error {exc.code}: {content}") from exc
        except urllib.error.URLError as exc:
            raise OpenAIError(str(exc)) from exc

    def _request(self, prompt: str) -> urllib.request.Request:
        payload = _request_payload(
            model=self._model,
            prompt=prompt,
            reasoning_effort=self._reasoning_effort,
        )
        return urllib.request.Request(
            urllib.parse.urljoin(f"{self._base_url}/", "responses"),
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers=_request_headers(self._access_token),
        )


class _Credential:
    def __init__(self, access_token: str | None, base_url: str | None = None) -> None:
        self.access_token = access_token
        self.base_url = base_url


def _resolve_credential(
    access_token: str | None,
    api_key: str | None,
    auth_mode: str | None,
) -> _Credential:
    explicit = _explicit_credential(access_token, api_key)
    if explicit:
        return _Credential(explicit)

    mode = auth_mode or os.environ.get("OPENAI_AUTH_MODE") or "auto"
    if mode not in {"auto", "oauth", "api-key"}:
        raise OpenAIError(f"Unknown OPENAI_AUTH_MODE: {mode}")
    if mode == "api-key":
        return _Credential(None)
    try:
        oauth_token = load_oauth_token()
    except OpenAIOAuthError as exc:
        if mode == "oauth":
            raise OpenAIError(str(exc)) from exc
        return _Credential(None)
    return _Credential(oauth_token.access_token, oauth_token.base_url)


def _base_url(
    explicit_base_url: str | None,
    oauth_base_url: str | None,
    default_base_url: str,
) -> str:
    return (
        explicit_base_url
        or os.environ.get("OPENAI_BASE_URL")
        or oauth_base_url
        or default_base_url
    ).rstrip("/")


def _request_payload(
    model: str,
    prompt: str,
    reasoning_effort: str | None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "model": model,
        "instructions": (
            "You are a precise benchmark agent. Follow the user request exactly "
            "and return only the requested content."
        ),
        "input": [{"role": "user", "content": prompt}],
        "store": False,
        "stream": True,
    }
    if reasoning_effort:
        payload["reasoning"] = {"effort": reasoning_effort}
    return payload


def _request_headers(access_token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _read_response_text(response: object) -> str:
    content_type = response.headers.get("content-type", "")
    body = response.read().decode("utf-8")
    if _is_event_stream(content_type, body):
        return _stream_response_text(body)
    return _response_text(json.loads(body))


def _is_event_stream(content_type: str, body: str) -> bool:
    return "text/event-stream" in content_type or body.startswith("event:") or "\ndata:" in body


def _response_text(payload: dict[str, object]) -> str:
    if isinstance(payload.get("output_text"), str):
        return str(payload["output_text"])
    texts: list[str] = []
    for item in payload.get("output", []) or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []) or []:
            if isinstance(content, dict) and isinstance(content.get("text"), str):
                texts.append(content["text"])
    return "\n".join(texts).strip()


def _stream_response_text(body: str) -> str:
    texts: list[str] = []
    completed_payload: dict[str, object] | None = None
    for line in body.splitlines():
        if not line.startswith("data:"):
            continue
        data = line.removeprefix("data:").strip()
        if not data or data == "[DONE]":
            continue
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            continue
        delta = event.get("delta")
        if isinstance(delta, str):
            texts.append(delta)
        if event.get("type") == "response.completed" and isinstance(event.get("response"), dict):
            completed_payload = event["response"]
    if texts:
        return "".join(texts).strip()
    if completed_payload:
        return _response_text(completed_payload)
    return ""


def _explicit_credential(access_token: str | None, api_key: str | None) -> str | None:
    return (
        access_token
        or os.environ.get("OPENAI_ACCESS_TOKEN")
        or api_key
        or os.environ.get("OPENAI_API_KEY")
    )
