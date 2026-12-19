from __future__ import annotations
import os, requests

class AIProviderError(RuntimeError): pass

class OpenAICompatibleProvider:
    def __init__(self, api_key=None, base_url=None, model=None):
        self.api_key = api_key or os.getenv("AI_API_KEY")
        self.base_url = (base_url or os.getenv("AI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.model = model or os.getenv("AI_MODEL", "gpt-4o-mini")
    @property
    def available(self): return bool(self.api_key)
    def chat(self, messages, temperature=0.4, max_tokens=900):
        if not self.api_key:
            raise AIProviderError("AI_API_KEY is not configured. Add it in Streamlit Secrets.")
        try:
            response = requests.post(
                self.base_url + "/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "messages": messages, "temperature": temperature,
                      "max_tokens": max_tokens},
                timeout=60
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except requests.RequestException as exc:
            raise AIProviderError(f"AI request failed: {exc}") from exc
        except (KeyError, ValueError, IndexError) as exc:
            raise AIProviderError("AI provider returned an unexpected response.") from exc

def create_ai_provider(settings=None):
    settings = settings or {}
    try:
        import streamlit as st
        api_key = st.secrets.get("ai", {}).get("api_key", os.getenv("AI_API_KEY"))
    except Exception: api_key = os.getenv("AI_API_KEY")
    ai_cfg = settings.get("ai", {})
    return OpenAICompatibleProvider(api_key=api_key, base_url=ai_cfg.get("base_url"),
                                    model=ai_cfg.get("model"))
