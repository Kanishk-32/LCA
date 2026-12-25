"""Optional Emergency Tier-2 LLM escalation adapter.

Strictly dormant (ECOLENS_AGENT_PROVIDER=none) and never invoked for greetings,
glossary Q&A, playbooks, BOM recipes, or prompts resolved by multi-hop DB search.
Free/local options are supported via Ollama (no API key) and OpenRouter/Groq free tiers.
The LLM is only allowed to propose *stages*; all quantities still come from the
deterministic resolver, so it cannot fabricate emission factors.
"""
from __future__ import annotations

import json
import os
import urllib.request
from functools import lru_cache
from typing import Any, Optional

from ecolens import config
from ecolens.agent.loader import load_agent_system_prompt
from ecolens.agent.schemas import PipelineStage

_MAX_PROMPT_CHARS = 2000


def _provider_key() -> tuple[str, str, str]:
    provider = config.agent_provider()
    api_key = (os.environ.get("ECOLENS_AGENT_API_KEY") or "").strip()
    model = config.agent_model()
    return provider, api_key, model


def _extract_json_object(raw: str) -> Optional[dict[str, Any]]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
    return None


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _usage(provider: str, model: str, input_tokens: int = 0, output_tokens: int = 0) -> dict[str, Any]:
    return {
        "provider": provider,
        "model": model,
        "input_tokens": max(0, int(input_tokens)),
        "output_tokens": max(0, int(output_tokens)),
        "total_tokens": max(0, int(input_tokens) + int(output_tokens)),
    }


def _invoke_provider_json(
    provider: str,
    model: str,
    api_key: str,
    instruction: str,
    *,
    max_tokens: Optional[int] = None,
) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    """Call the configured LLM provider and return ``(parsed_json, usage)`` or None."""
    timeout = float(config.agent_tool_timeout_seconds())
    # Local Ollama models need longer than serverless 8s budgets to cold-load and emit JSON flowsheets.
    if provider == "ollama":
        timeout = max(timeout, 120.0)
    max_tok = min(max_tokens or 1800, config.agent_max_turn_tokens())

    try:
        if provider == "ollama":
            use_model = model or "llama3.2"
            data = _post_json(
                f"{config.agent_ollama_base_url()}/api/chat",
                {
                    "model": use_model,
                    "messages": [{"role": "user", "content": instruction}],
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1, "num_predict": max_tok},
                },
                {},
                timeout,
            )
            content = (data.get("message") or {}).get("content") or ""
            parsed = _extract_json_object(content)
            if parsed is None:
                return None
            return parsed, _usage(
                "ollama",
                use_model,
                int(data.get("prompt_eval_count") or 0),
                int(data.get("eval_count") or 0),
            )

        if provider in {"openai", "openrouter", "groq"}:
            if provider == "openai":
                url = "https://api.openai.com/v1/chat/completions"
                use_model = model or "gpt-4o-mini"
            elif provider == "openrouter":
                url = "https://openrouter.ai/api/v1/chat/completions"
                use_model = model or "meta-llama/llama-3.3-70b-instruct:free"
            else:
                url = "https://api.groq.com/openai/v1/chat/completions"
                use_model = model or "llama-3.1-8b-instant"
            headers = {"Authorization": f"Bearer {api_key}"}
            if provider == "openrouter":
                headers.update(
                    {
                        "HTTP-Referer": "https://github.com/Kanishk-32/LCA",
                        "X-Title": "EcoLens LCA Agent",
                    }
                )
            data = _post_json(
                url,
                {
                    "model": use_model,
                    "messages": [{"role": "user", "content": instruction}],
                    "temperature": 0.1,
                    "max_tokens": max_tok,
                },
                headers,
                timeout,
            )
            content = data["choices"][0]["message"]["content"]
            parsed = _extract_json_object(content)
            if parsed is None:
                return None
            u = data.get("usage") or {}
            return parsed, _usage(
                provider,
                use_model,
                int(u.get("prompt_tokens") or 0),
                int(u.get("completion_tokens") or 0),
            )

        if provider == "gemini":
            use_model = model or "gemini-3.5-flash-lite"
            data = _post_json(
                f"https://generativelanguage.googleapis.com/v1beta/models/{use_model}:generateContent",
                {
                    "contents": [{"parts": [{"text": instruction}]}],
                    "generationConfig": {
                        "temperature": 0.1,
                        "maxOutputTokens": max_tok,
                        "responseMimeType": "application/json",
                    },
                },
                # The key travels in a header, never in the query string, so it cannot
                # leak into proxy logs, browser history or stack traces.
                {"x-goog-api-key": api_key},
                max(timeout, 25.0),
            )
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json_object(content)
            if parsed is None:
                return None
            u = data.get("usageMetadata") or {}
            return parsed, _usage(
                "gemini",
                use_model,
                int(u.get("promptTokenCount") or 0),
                int(u.get("candidatesTokenCount") or 0),
            )

        if provider == "anthropic":
            use_model = model or "claude-3-5-haiku-latest"
            data = _post_json(
                "https://api.anthropic.com/v1/messages",
                {
                    "model": use_model,
                    "max_tokens": max_tok,
                    "messages": [{"role": "user", "content": instruction}],
                },
                {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                timeout,
            )
            content = data["content"][0]["text"]
            parsed = _extract_json_object(content)
            if parsed is None:
                return None
            u = data.get("usage") or {}
            return parsed, _usage(
                "anthropic",
                use_model,
                int(u.get("input_tokens") or 0),
                int(u.get("output_tokens") or 0),
            )
    except Exception:
        return None
    return None


def call_llm_json(instruction: str, *, max_tokens: Optional[int] = None) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    """Public helper calling the configured LLM provider (Ollama requires no API key)."""
    provider, api_key, model = _provider_key()
    if provider == "none":
        return None
    if provider != "ollama" and not api_key:
        return None
    return _invoke_provider_json(provider, model, api_key, instruction, max_tokens=max_tokens)


@lru_cache(maxsize=64)
def _cached_emergency_call(
    provider: str,
    model: str,
    api_key: str,
    prompt_norm: str,
    data_mode: str,
) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
    sys_prompt = load_agent_system_prompt()
    instruction = (
        f"{sys_prompt}\n\n"
        f"Emergency decomposition request (data_mode={data_mode}).\n"
        "Return ONLY valid JSON with keys:\n"
        '{"valid_lca": true|false, "rejection_reason": "...", "title": "...", '
        '"stages": [{"id": "snake_id", "name": "Stage Name", "node_type": "source|process|transport|waste", '
        '"stage": "cradle|gate|use|grave", "ghg_scope": "scope_1|scope_2|scope_3", "default_flows": ["raw_material"], "notes": "..."}]}\n'
        "Do not invent numeric quantities or emission factors. Use 3-8 stages that reflect the actual "
        "product's material and process route.\n"
        f"User input: {prompt_norm[:_MAX_PROMPT_CHARS]}"
    )
    return _invoke_provider_json(provider, model, api_key, instruction, max_tokens=1200)


def emergency_decompose_prompt(prompt: str, data_mode: str = "hybrid") -> Optional[dict[str, Any]]:
    """Invoke Tier-2 LLM ONLY when configured and all zero-token planners cannot decompose the prompt."""
    provider, api_key, model = _provider_key()
    if provider == "none":
        return None
    if provider != "ollama" and not api_key:
        return None
    norm = " ".join((prompt or "").strip().split())
    if not norm or len(norm) < 6:
        return None
    cached = _cached_emergency_call(provider, model, api_key, norm, data_mode)
    if not isinstance(cached, tuple) or len(cached) != 2:
        return None
    res, usage = cached
    if not isinstance(res, dict):
        return None
    if res.get("valid_lca") is False:
        return {
            "valid_lca": False,
            "rejection_reason": str(res.get("rejection_reason") or ""),
            "usage": usage,
        }

    raw_stages = res.get("stages")
    if not isinstance(raw_stages, list) or not raw_stages:
        return None
    validated_stages: list[PipelineStage] = []
    for item in raw_stages[:8]:
        try:
            validated_stages.append(PipelineStage.model_validate(item))
        except Exception:
            continue
    if not validated_stages:
        return None
    return {
        "valid_lca": True,
        "title": str(res.get("title") or norm[:80]),
        "stages": validated_stages,
        "usage": usage,
    }
