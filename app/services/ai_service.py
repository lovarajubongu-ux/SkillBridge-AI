import time
from urllib.parse import quote

import requests
from flask import current_app


class AIServiceError(RuntimeError):
    def __init__(self, message, kind="service"):
        super().__init__(message)
        self.kind = kind


def generate_response(system_prompt, message, context=""):
    providers = _provider_chain()
    user_content = f"{context}\n\nRequest: {message}".strip()
    failures = []

    for selected in providers:
        try:
            content = _request_provider(selected, system_prompt, user_content)
            return content, "local" if selected == "ollama" else "live"
        except AIServiceError as error:
            failures.append((selected, error))
            current_app.logger.warning("AI provider %s failed: %s", selected, error)

    if not failures:
        raise AIServiceError("No AI provider is configured.", kind="configuration")
    kinds = {error.kind for _, error in failures}
    if kinds == {"configuration"}:
        raise AIServiceError(
            "No AI provider is configured. Add a provider API key and model in the server environment.",
            kind="configuration",
        )
    if kinds == {"quota"}:
        raise AIServiceError(
            "Configured AI providers have reached their rate or free-tier quota limits. Please try again later.",
            kind="quota",
        )
    if "disabled" in kinds and kinds.issubset({"disabled", "configuration"}):
        error = next(error for _, error in failures if error.kind == "disabled")
        raise AIServiceError(str(error), kind="disabled")
    if kinds.issubset({"authentication", "configuration"}):
        raise AIServiceError(
            "The configured AI provider rejected its credentials. Check the server-side API key.",
            kind="authentication",
        )
    if kinds.issubset({"network", "configuration"}):
        raise AIServiceError(
            "The configured AI providers could not be reached. Please try again later.",
            kind="network",
        )
    raise AIServiceError(
        "All configured AI providers are unavailable or have exhausted their limits. Please try again later.",
        kind="service",
    )


def ai_provider_status():
    providers = ai_provider_names()
    if not providers:
        return "unconfigured"
    if all(provider == "ollama" for provider in providers):
        return "local"
    return "configured"


def ai_provider_names():
    return [
        provider for provider in _provider_chain()
        if _provider_is_configured(provider)
    ]


def _request_provider(provider, system_prompt, user_content):
    if provider == "gemini":
        key = current_app.config.get("GEMINI_API_KEY")
        model = current_app.config.get("GEMINI_MODEL")
        if not key:
            raise AIServiceError("Gemini is not configured.", kind="configuration")
        if not isinstance(model, str) or not model.strip():
            raise AIServiceError(
                "Gemini model is not configured.", kind="configuration"
            )
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{quote(model, safe='')}:generateContent"
        )
        return _request_with_retry(
            provider,
            url,
            headers={"x-goog-api-key": key},
            json={
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_content}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": 2048},
            },
            extract=_gemini_content,
        )

    if provider == "groq":
        return _openai_compatible_content(
            provider,
            "https://api.groq.com/openai/v1",
            current_app.config.get("GROQ_API_KEY"),
            current_app.config.get("GROQ_MODEL"),
            system_prompt,
            user_content,
        )

    if provider == "huggingface":
        if not (
            current_app.config.get("HUGGINGFACE_ENABLED")
            and current_app.config.get("HUGGINGFACE_ALLOW_PAID")
        ):
            raise AIServiceError(
                "Hugging Face is disabled. Enable it only when inference credits or billing are configured.",
                kind="disabled",
            )
        return _openai_compatible_content(
            provider,
            current_app.config.get("HUGGINGFACE_BASE_URL"),
            current_app.config.get("HUGGINGFACE_API_KEY"),
            current_app.config.get("HUGGINGFACE_MODEL"),
            system_prompt,
            user_content,
        )

    if provider == "ollama":
        return _openai_compatible_content(
            provider,
            current_app.config.get("AI_BASE_URL", "http://127.0.0.1:11434/v1"),
            None,
            current_app.config.get("AI_MODEL"),
            system_prompt,
            user_content,
        )

    if provider == "openai":
        return _openai_compatible_content(
            provider,
            current_app.config.get("AI_BASE_URL"),
            current_app.config.get("AI_API_KEY"),
            current_app.config.get("AI_MODEL"),
            system_prompt,
            user_content,
        )

    raise AIServiceError(f"Unsupported AI provider: {provider}.")


def _openai_compatible_content(provider, base_url, api_key, model, system_prompt, user_content):
    if not api_key and provider != "ollama":
        raise AIServiceError(
            f"{provider.title()} is not configured.", kind="configuration"
        )
    if not isinstance(model, str) or not model.strip():
        raise AIServiceError(
            f"{provider.title()} model is not configured.", kind="configuration"
        )
    if not isinstance(base_url, str) or not base_url.strip():
        raise AIServiceError(
            f"{provider.title()} endpoint is not configured.", kind="configuration"
        )
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    return _request_with_retry(
        provider,
        f"{base_url.rstrip('/')}/chat/completions",
        headers=headers,
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.4,
            "max_tokens": 2048,
        },
        extract=_openai_content,
    )


def _request_with_retry(provider, url, headers, json, extract):
    timeout = (5, 180 if provider == "ollama" else 45)
    for attempt in range(2):
        try:
            response = requests.post(url, headers=headers, json=json, timeout=timeout)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 0:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        delay = min(max(float(retry_after), 0), 2)
                    except (TypeError, ValueError):
                        delay = 0.5
                    time.sleep(delay)
                    continue
            response.raise_for_status()
            content = extract(response.json())
            if not isinstance(content, str) or not content.strip():
                raise AIServiceError(
                    "The provider returned an empty response.", kind="invalid_response"
                )
            return content.strip()
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else "unknown"
            kind = (
                "authentication" if status in {401, 403}
                else "quota" if status == 429
                else "network" if isinstance(status, int) and status >= 500
                else "service"
            )
            raise AIServiceError(
                f"{provider.title()} returned HTTP {status}.", kind=kind
            ) from error
        except requests.RequestException as error:
            if attempt == 0:
                time.sleep(min(0.5 * (2 ** attempt), 2))
                continue
            raise AIServiceError(
                f"{provider.title()} could not be reached.", kind="network"
            ) from error
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise AIServiceError(
                f"{provider.title()} returned an invalid response.",
                kind="invalid_response",
            ) from error
    raise AIServiceError(
        f"{provider.title()} is temporarily unavailable.", kind="service"
    )


def _openai_content(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid completion object.")
    return payload["choices"][0]["message"]["content"]


def _gemini_content(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid generation object.")
    parts = payload["candidates"][0]["content"]["parts"]
    if not isinstance(parts, list):
        raise ValueError("Invalid generation parts.")
    return "\n".join(
        part["text"]
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )


def _provider_is_configured(provider):
    config = current_app.config
    if provider == "gemini":
        return bool(config.get("GEMINI_API_KEY") and config.get("GEMINI_MODEL"))
    if provider == "groq":
        return bool(config.get("GROQ_API_KEY") and config.get("GROQ_MODEL"))
    if provider == "huggingface":
        return bool(
            config.get("HUGGINGFACE_ENABLED")
            and config.get("HUGGINGFACE_ALLOW_PAID")
            and config.get("HUGGINGFACE_API_KEY")
            and config.get("HUGGINGFACE_MODEL")
        )
    if provider == "openai":
        return bool(config.get("AI_API_KEY") and config.get("AI_MODEL"))
    return provider == "ollama"


def _active_provider():
    configured = current_app.config.get("LLM_PROVIDER", "gemini")
    legacy = current_app.config.get("AI_PROVIDER")
    if legacy in {"openai", "ollama"} and legacy != configured:
        return legacy
    return configured


def _provider_chain():
    providers = [_active_provider()]
    providers.extend(
        item.strip().lower()
        for item in current_app.config.get("LLM_FALLBACK_PROVIDERS", "").split(",")
        if item.strip()
    )
    return list(dict.fromkeys(providers))
