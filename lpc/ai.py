"""Provider-agnostic text/vision generation for the AI steps.

Two backends, selectable by env var:

  claude  — Anthropic API (default). Needs ANTHROPIC_API_KEY.
  local   — any OpenAI-compatible server: Ollama, LM Studio, llama.cpp's
            server, vLLM, etc. Uses the stdlib only (no extra deps).

Selection (global, with optional per-step override):

  LPC_BACKEND              claude | local            (default: claude)
  LPC_<STEP>_BACKEND       per-step override, e.g. LPC_CLEANUP_BACKEND=local
                           and LPC_PROOFREAD_BACKEND=claude

Claude backend:
  ANTHROPIC_API_KEY        required
  LPC_CLAUDE_MODEL         default: claude-opus-4-8

Local backend:
  LPC_LOCAL_MODEL          default: qwen2.5-coder:7b
  LPC_LOCAL_BASE_URL       default: http://localhost:11434/v1   (Ollama)
  LPC_LOCAL_API_KEY        default: ollama  (most local servers ignore it)

So the common setup — local cleanup, Claude proofreading — is just:

  export LPC_CLEANUP_BACKEND=local
  export LPC_PROOFREAD_BACKEND=claude
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

_MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
          ".gif": "image/gif", ".webp": "image/webp"}


class AIError(RuntimeError):
    pass


# --- the little block vocabulary the steps build their prompts from ----------

def text(s: str) -> dict:
    return {"type": "text", "text": s}


def image(path) -> dict:
    return {"type": "image", "path": str(path)}


def _b64(path: Path) -> tuple[str, str]:
    path = Path(path)
    media = _MEDIA.get(path.suffix.lower())
    if media is None:
        raise AIError(f"Unsupported image type: {path.suffix} ({path})")
    return media, base64.standard_b64encode(path.read_bytes()).decode("utf-8")


# --- backends ----------------------------------------------------------------

def _resolve_backend(step: str | None) -> str:
    if step:
        per = os.environ.get(f"LPC_{step.upper()}_BACKEND")
        if per:
            return per.lower()
    return os.environ.get("LPC_BACKEND", "claude").lower()


def _claude(system: str, blocks: list[dict], max_tokens: int) -> str:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise AIError(
            "claude backend selected but ANTHROPIC_API_KEY is not set.\n"
            "  export ANTHROPIC_API_KEY=sk-ant-...\n"
            "(or switch a step to a local model, e.g. LPC_CLEANUP_BACKEND=local)"
        )
    try:
        import anthropic
    except ImportError as e:
        raise AIError("`anthropic` not installed. Run: pip install -r requirements.txt") from e

    content = []
    for b in blocks:
        if b["type"] == "text":
            content.append({"type": "text", "text": b["text"]})
        else:
            media, data = _b64(Path(b["path"]))
            content.append({"type": "image",
                            "source": {"type": "base64", "media_type": media, "data": data}})

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=os.environ.get("LPC_CLAUDE_MODEL", "claude-opus-4-8"),
        max_tokens=max_tokens,
        system=system,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": content}],
    )
    return "".join(b.text for b in resp.content if b.type == "text")


def _local(system: str, blocks: list[dict], max_tokens: int) -> str:
    base = os.environ.get("LPC_LOCAL_BASE_URL", "http://localhost:11434/v1").rstrip("/")
    model = os.environ.get("LPC_LOCAL_MODEL", "qwen2.5-coder:7b")
    key = os.environ.get("LPC_LOCAL_API_KEY", "ollama")

    content = []
    for b in blocks:
        if b["type"] == "text":
            content.append({"type": "text", "text": b["text"]})
        else:
            media, data = _b64(Path(b["path"]))
            content.append({"type": "image_url",
                            "image_url": {"url": f"data:{media};base64,{data}"}})

    payload = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": 0,
        "stream": False,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base}/chat/completions", data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise AIError(
            f"Could not reach a local model at {base} ({e.reason}).\n"
            "Is your local server running? e.g.  ollama serve  &&  ollama pull "
            f"{model}\nOverride with LPC_LOCAL_BASE_URL / LPC_LOCAL_MODEL."
        ) from e
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as e:
        raise AIError(f"Unexpected response from {base}: {body}") from e


def generate(system: str, blocks: list[dict], *, max_tokens: int = 8000,
             step: str | None = None) -> str:
    """Run the selected backend on a system prompt + a list of text/image blocks."""
    backend = _resolve_backend(step)
    if backend == "claude":
        return _claude(system, blocks, max_tokens)
    if backend == "local":
        return _local(system, blocks, max_tokens)
    raise AIError(f"Unknown backend '{backend}'. Use 'claude' or 'local'.")
