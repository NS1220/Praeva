"""Provider abstraction: Gemini / OpenAI / Claude behind one interface, with retry + fallback.
Language models only interpret patient text. They never classify or segment images."""
import json, os, time, re
from abc import ABC, abstractmethod

class ProviderError(Exception): pass

def describe_error(e, p=None):
    msg = f"{type(e).__name__}: {str(e)[:220]}"
    key = os.getenv(p.env_key, "") if p else ""
    return msg.replace(key, "***") if key else msg

class Provider(ABC):
    name = ""
    env_key = ""
    env_model = ""
    default_model = ""
    @property
    def model(self): return os.getenv(self.env_model, "").strip() or self.default_model
    def available(self): return bool(os.getenv(self.env_key)) and bool(self.model)
    @abstractmethod
    def _call(self, system: str, user: str, timeout: float) -> str: ...
    def complete(self, system, user, timeout=60):
        if not self.available():
            raise ProviderError(f"{self.name} not configured (missing key or model ID)")
        return self._call(system, user, timeout)

class Gemini(Provider):
    name, env_key, env_model = "gemini", "GEMINI_API_KEY", "GEMINI_MODEL"
    default_model = "gemini-3.5-flash"  # model ID listed as GA in Google's Gemini API docs (checked Dec 2026)
    def _call(self, system, user, timeout):
        from google import genai
        from google.genai import types
        key = os.environ[self.env_key].strip()
        mode = os.getenv("GEMINI_BACKEND", "auto").strip().lower()  # auto | developer | enterprise
        cfg = types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json")
        def run(client):
            return client.models.generate_content(model=self.model, contents=user, config=cfg).text
        if mode == "enterprise":
            return run(genai.Client(enterprise=True, api_key=key))
        if mode == "developer":
            return run(genai.Client(api_key=key))
        try:
            return run(genai.Client(api_key=key))
        except Exception as e:
            # "AQ." keys can be Agent Platform (Vertex) express-mode keys, which use a different endpoint.
            if key.startswith("AQ.") and any(t in str(e) for t in ("401", "UNAUTHENTICATED", "ACCESS_TOKEN_TYPE_UNSUPPORTED")):
                return run(genai.Client(enterprise=True, api_key=key))
            raise

class OpenAI(Provider):
    name, env_key, env_model = "openai", "OPENAI_API_KEY", "OPENAI_MODEL"
    def _call(self, system, user, timeout):
        from openai import OpenAI as C
        c = C(api_key=os.environ[self.env_key], timeout=timeout)
        r = c.chat.completions.create(model=self.model, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return r.choices[0].message.content

class Claude(Provider):
    name, env_key, env_model = "anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"
    def _call(self, system, user, timeout):
        import anthropic
        c = anthropic.Anthropic(api_key=os.environ[self.env_key], timeout=timeout)
        r = c.messages.create(model=self.model, max_tokens=3000, system=system,
                              messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in r.content if b.type == "text")

PROVIDERS = {p.name: p for p in (Gemini(), OpenAI(), Claude())}

def status():
    return [{"provider": p.name, "model": p.model or None, "configured": p.available()} for p in PROVIDERS.values()]

def _extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)

def complete_json(system, user, preferred=None, retries=2, timeout=60):
    order = [preferred] if preferred else []
    order += [n for n in os.getenv("PROVIDER_ORDER", "gemini,openai,anthropic").split(",") if n not in order]
    errors = []
    for name in order:
        p = PROVIDERS.get(name.strip())
        if not p or not p.available():
            errors.append(f"{name}: not configured"); continue
        for attempt in range(retries + 1):
            try:
                return _extract_json(p.complete(system, user, timeout)), p.name
            except Exception as e:  # rate limits, timeouts, bad JSON
                errors.append(f"{name}: {describe_error(e, p)}")
                time.sleep(min(2 ** attempt, 8))
    raise ProviderError("; ".join(errors))
