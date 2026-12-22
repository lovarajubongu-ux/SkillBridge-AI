import requests
from flask import current_app


def generate_response(system_prompt, message, context="", fallback_answer=None):
    provider = current_app.config.get("AI_PROVIDER", "openai")
    api_key = current_app.config.get("AI_API_KEY")
    model = current_app.config.get("AI_MODEL")
    if provider not in {"openai", "ollama"}:
        raise RuntimeError("The configured AI provider is not supported.")
    is_local = provider == "ollama"
    if not is_local and not api_key:
        if fallback_answer:
            return (
                "Demo mode (curated SkillBridge guidance):\n\n"
                f"{fallback_answer}"
            ), "demo"
        return (
            "Demo mode (AI provider not configured): I received your request. "
            "Configure an AI provider for generated responses. "
            "Meanwhile, break the goal into a small practice task, review the result, and record what you learned."
        ), "demo"

    try:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        response = requests.post(
            f"{current_app.config['AI_BASE_URL']}/chat/completions",
            headers=headers,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"{context}\n\nRequest: {message}".strip()},
                ],
                "temperature": 0.4,
            },
            timeout=(5, 180 if is_local else 45),
        )
        response.raise_for_status()
        payload = response.json()
        content = payload["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("The AI provider returned an empty response.")
        return content.strip(), "local" if is_local else "live"
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
        current_app.logger.exception("Configured AI provider request failed")
        raise RuntimeError("The AI service is temporarily unavailable. Please try again later.") from exc
