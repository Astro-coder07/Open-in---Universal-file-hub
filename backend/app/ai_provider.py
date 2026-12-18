from typing import Any
import httpx


class AIProviderError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


ACTION_PROMPTS: dict[str, str] = {
    "rewrite": "Rewrite the following text clearly. Tone: {tone}. Return only the rewritten text.",
    "summarize": "Summarize the following text concisely.",
    "translate": "Translate the following text to {language}. Return only the translation.",
    "explain": "Explain the following text in simple, clear words.",
    "ask": "You are the Open in… Document Assistant. Answer the user's request or draft the requested document content cleanly in Markdown so the user can export it to PDF or Word. Request: {question}",
    "extract": "Extract key points, dates, names, or structured tables from the following text.",
    "filename": "Suggest a short descriptive filename for this document. Return only the base name without an extension.",
    "markdown": "Format this OCR text as readable Markdown. Preserve the original meaning and wording. Return only Markdown.",
}


def build_prompt(action: str, text: str, options: dict[str, Any] | None = None) -> str:
    opts = options or {}
    template = ACTION_PROMPTS.get(action)
    if not template:
        raise AIProviderError(400, f"Unsupported AI action: {action}")
    instruction = template.format(
        tone=opts.get("tone", "clear and professional"),
        language=opts.get("language", "English"),
        question=opts.get("question", "Summarize the key points."),
    )
    return f"{instruction}\n\n---\n{text}"


async def _pick_gemini_models(client: httpx.AsyncClient, api_key: str) -> list[str]:
    resp = await client.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": api_key},
    )
    if resp.status_code in (401, 403):
        raise AIProviderError(401, "Invalid or expired Gemini API key.")
    if resp.status_code != 200:
        return ["gemini-2.5-flash", "gemini-2.0-flash-lite"]

    models = resp.json().get("models", [])
    candidates = [
        m["name"].removeprefix("models/")
        for m in models
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and "gemini" in m.get("name", "").lower()
        and not any(skip in m.get("name", "").lower() for skip in ("embedding", "tts", "audio", "image", "robotics", "computer-use"))
    ]
    ranked: list[str] = []
    for pref in ("flash-lite", "flash", "pro"):
        for name in candidates:
            if pref in name.lower() and name not in ranked:
                ranked.append(name)
    for name in candidates:
        if name not in ranked:
            ranked.append(name)
    return ranked[:5] if ranked else ["gemini-2.5-flash"]


async def _call_gemini(prompt: str, api_key: str) -> str:
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    last_resp: httpx.Response | None = None
    async with httpx.AsyncClient(timeout=30.0) as client:
        models = await _pick_gemini_models(client, api_key)
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = await client.post(url, headers=headers, json=payload)
            last_resp = resp
            if resp.status_code in (404, 429):
                continue
            break

    resp = last_resp
    assert resp is not None
    if resp.status_code in (401, 403):
        raise AIProviderError(401, "Invalid or expired Gemini API key.")
    if resp.status_code == 400:
        detail = ""
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except Exception:
            pass
        if "API_KEY_INVALID" in detail or "API key not valid" in detail:
            raise AIProviderError(401, "Invalid or expired Gemini API key.")
        raise AIProviderError(400, detail or "Bad request to Gemini API.")
    if resp.status_code == 429:
        raise AIProviderError(429, "Gemini free quota reached across available models. Wait a few seconds and retry, or switch to Groq in AI Settings.")
    if resp.status_code == 413:
        raise AIProviderError(413, "Text is too long for the chosen model. Select a smaller section.")
    if resp.status_code >= 500:
        raise AIProviderError(502, "Gemini provider is currently unavailable.")
    if resp.status_code != 200:
        detail = ""
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except Exception:
            pass
        raise AIProviderError(resp.status_code, detail or f"Gemini error ({resp.status_code}).")

    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError) as exc:
        reason = data.get("candidates", [{}])[0].get("finishReason", "unknown")
        raise AIProviderError(502, f"Unexpected response from Gemini (finishReason: {reason}).") from exc


async def _pick_groq_models(client: httpx.AsyncClient, api_key: str) -> list[str]:
    resp = await client.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    if resp.status_code in (401, 403):
        raise AIProviderError(401, "Invalid or expired Groq API key.")
    if resp.status_code != 200:
        return ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]

    models = [m["id"] for m in resp.json().get("data", []) if "id" in m]
    chat_models = [
        m for m in models
        if not any(bad in m.lower() for bad in ("whisper", "guard", "tts", "playai", "safeguard"))
    ]
    ranked: list[str] = []
    for pref in ("llama-3.3", "llama-3.1", "llama", "qwen", "mixtral", "gemma"):
        for m in chat_models:
            if pref in m.lower() and m not in ranked:
                ranked.append(m)
    for m in chat_models:
        if m not in ranked:
            ranked.append(m)
    return ranked[:5] if ranked else ["llama-3.3-70b-versatile"]


async def _call_groq(prompt: str, api_key: str) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    last_resp: httpx.Response | None = None
    async with httpx.AsyncClient(timeout=30.0) as client:
        models = await _pick_groq_models(client, api_key)
        for model in models:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
            }
            resp = await client.post(url, headers=headers, json=payload)
            last_resp = resp
            if resp.status_code in (404, 429):
                continue
            break

    resp = last_resp
    assert resp is not None
    if resp.status_code in (401, 403):
        raise AIProviderError(401, "Invalid or expired Groq API key.")
    if resp.status_code == 400:
        detail = ""
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except Exception:
            pass
        raise AIProviderError(400, detail or "Bad request to Groq API.")
    if resp.status_code == 429:
        raise AIProviderError(429, "Groq free quota reached across available models. Wait a few seconds and retry, or switch to Gemini in AI Settings.")
    if resp.status_code == 413:
        raise AIProviderError(413, "Text is too long for the chosen model. Select a smaller section.")
    if resp.status_code >= 500:
        raise AIProviderError(502, "Groq provider is currently unavailable.")
    if resp.status_code != 200:
        detail = ""
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except Exception:
            pass
        raise AIProviderError(resp.status_code, detail or f"Groq error ({resp.status_code}).")

    data = resp.json()
    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError) as exc:
        raise AIProviderError(502, "Unexpected response from Groq.") from exc


async def generate(prompt: str, key: str, provider: str) -> str:
    """Unified ai_provider interface: generate(prompt, key, provider)."""
    if not key or not key.strip():
        raise AIProviderError(401, "Missing API key in X-AI-Key header.")
    p = provider.lower().strip()
    if p == "gemini":
        return await _call_gemini(prompt, key.strip())
    if p == "groq":
        return await _call_groq(prompt, key.strip())
    raise AIProviderError(400, f"Unsupported provider: {provider}")
