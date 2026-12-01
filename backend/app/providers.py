"""AI provider adapters. Keys come from settings, never from source code."""
from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request

from .errors import (ProviderAuthError, ProviderError, ProviderNotConfigured, ProviderUnavailable, QuotaError)


def _post_json(url: str, body: dict, headers: dict | None = None, timeout: float = 60.0) -> tuple[int, object]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw[:300]}
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        raise ProviderUnavailable(f"cannot reach provider: {getattr(e, 'reason', e)}") from None


class LLMProvider:
    name = "base"
    is_mock = False

    def generate(self, prompt: str, system: str | None = None, json_mode: bool = False, timeout: float = 60.0) -> str:
        raise NotImplementedError


class NoProvider(LLMProvider):
    name = "none"

    def generate(self, *a, **k):
        raise ProviderNotConfigured("No AI provider configured. Set AVF_PROVIDER to ollama or gemini (or mock for testing).")


class MockProvider(LLMProvider):
    """Deterministic fake used for testing. Output is always labelled as mock."""
    name, is_mock = "mock", True

    def generate(self, prompt, system=None, json_mode=False, timeout=60.0) -> str:
        topic = (re.search(r"^TOPIC: (.+)$", prompt, re.M) or [None, "sample topic"])[1]
        n = int((re.search(r"^SCENE_COUNT: (\d+)$", prompt, re.M) or [None, "4"])[1])
        lang = (re.search(r"^LANGUAGE: (.+)$", prompt, re.M) or [None, "en"])[1]
        scenes = [{"text": f"[MOCK] Scene {i + 1} about {topic}."} for i in range(n)]
        return json.dumps({
            "title": f"[MOCK] {topic}", "description": f"[MOCK OUTPUT, not written by an AI model] Video about {topic}.",
            "hashtags": ["#mock", "#test"], "hook": f"[MOCK] Did you know about {topic}?",
            "short_script": f"[MOCK] Short script about {topic} ({lang}).", "long_script": f"[MOCK] Long script about {topic} ({lang}).",
            "narration": " ".join(s["text"] for s in scenes), "scenes": scenes, "thumbnail_prompt": f"[MOCK] thumbnail for {topic}",
        })


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str):
        self.base, self.model = base_url.rstrip("/"), model

    def generate(self, prompt, system=None, json_mode=False, timeout=120.0) -> str:
        body = {"model": self.model, "prompt": prompt, "stream": False}
        if system: body["system"] = system
        if json_mode: body["format"] = "json"
        code, data = _post_json(f"{self.base}/api/generate", body, timeout=timeout)
        if code == 404:
            raise ProviderError(f"Ollama model '{self.model}' not found. Run: ollama pull {self.model}")
        if code >= 500:
            raise ProviderUnavailable(f"Ollama server error {code}")
        if code != 200 or "response" not in data:
            raise ProviderError(f"Ollama error {code}: {str(data)[:200]}")
        return data["response"]


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str | None, model: str, base_url: str = "https://generativelanguage.googleapis.com/v1beta"):
        if not api_key:
            raise ProviderNotConfigured("Gemini API key missing. Add AVF_GEMINI_API_KEY (free keys have quotas that can change).")
        self._key, self.model, self.base = api_key, model, base_url.rstrip("/")

    def generate(self, prompt, system=None, json_mode=False, timeout=60.0) -> str:
        body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if system: body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode: body["generationConfig"] = {"responseMimeType": "application/json"}
        code, data = _post_json(f"{self.base}/models/{self.model}:generateContent", body, {"x-goog-api-key": self._key}, timeout)
        msg = (data.get("error", {}) or {}).get("message", "") if isinstance(data, dict) else ""
        if code == 429:
            raise QuotaError("Gemini quota or rate limit reached. Wait and retry, or switch provider.")
        if code in (400, 401, 403):
            raise ProviderAuthError(f"Gemini rejected the request ({code}). Check the API key and model name. {msg[:150]}")
        if code >= 500:
            raise ProviderUnavailable(f"Gemini server error {code}")
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(f"Gemini returned no text (blocked or empty). {msg[:150]}") from None


def get_provider(settings) -> LLMProvider:
    p = settings.provider
    if p == "mock": return MockProvider()
    if p == "ollama": return OllamaProvider(settings.ollama_url, settings.ollama_model)
    if p == "gemini": return GeminiProvider(settings.gemini_key, settings.gemini_model)
    if p == "none": return NoProvider()
    raise ProviderNotConfigured(f"unknown provider '{p}'")
