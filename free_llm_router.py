"""Router LLM gratuito a cascata: Groq -> OpenRouter Free -> Ollama Locale (stdlib only)."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_env(env_path: Optional[Path] = None) -> None:
    """Carica le variabili dal file .env in os.environ se non gia' impostate."""
    path = env_path or (Path(__file__).resolve().parent / ".env")
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "openrouter/free")
LOCAL_OLLAMA_URL = os.environ.get("LOCAL_OLLAMA_URL", "http://localhost:11434").rstrip("/")
LOCAL_OLLAMA_MODEL = os.environ.get("LOCAL_OLLAMA_MODEL", "qwen2.5-coder:3b")


def _http_post_json(
    url: str,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Esegue una richiesta POST JSON con urllib e restituisce il JSON parsato."""
    req_headers = {"Content-Type": "application/json", "User-Agent": "ImmobiliareGiancani-Router/1.0"}
    if headers:
        req_headers.update(headers)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_openai_compat(
    provider: str,
    url: str,
    api_key: str,
    model: str,
    prompt: str,
    system: Optional[str] = None,
    extra_headers: Optional[Dict[str, str]] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Chiama un endpoint compatibile OpenAI Chat Completions."""
    if not api_key or "INCOLLA_QUI" in api_key:
        raise ValueError(f"Chiave API {provider} mancante o segnaposto in .env")

    messages: List[Dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    headers = {"Authorization": f"Bearer {api_key}"}
    if extra_headers:
        headers.update(extra_headers)

    t0 = time.perf_counter()
    data = _http_post_json(
        url,
        {"model": model, "messages": messages, "temperature": 0.2},
        headers=headers,
        timeout=timeout,
    )
    content = data["choices"][0]["message"]["content"]
    return {
        "ok": True,
        "provider": provider,
        "model": data.get("model", model),
        "latency_s": round(time.perf_counter() - t0, 2),
        "response": content,
    }


def _call_groq(prompt: str, system: Optional[str] = None) -> Dict[str, Any]:
    """Prova la chiave Groq principale e, se fallisce, la chiave Groq di backup."""
    keys = [
        os.environ.get("GROQ_API_KEY", "").strip(),
        os.environ.get("GROQ_API_KEY_BACKUP", "").strip(),
    ]
    keys = [k for k in keys if k and "INCOLLA_QUI" not in k]
    if not keys:
        raise ValueError("Nessuna GROQ_API_KEY valida trovata in .env")

    last_err: Optional[Exception] = None
    for idx, key in enumerate(keys, start=1):
        try:
            res = _call_openai_compat("groq", GROQ_URL, key, GROQ_MODEL, prompt, system=system)
            res["key_slot"] = idx
            return res
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body[:200]}")
        except Exception as exc:
            last_err = exc
    raise last_err or RuntimeError("Groq non disponibile")


def _call_openrouter(prompt: str, system: Optional[str] = None) -> Dict[str, Any]:
    """Chiama OpenRouter Free come fallback di livello 2."""
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    try:
        return _call_openai_compat(
            "openrouter",
            OPENROUTER_URL,
            key,
            OPENROUTER_MODEL,
            prompt,
            system=system,
            extra_headers={
                "HTTP-Referer": "https://www.immobiliaregiancani.it",
                "X-Title": "Immobiliare Giancani Free Router",
            },
        )
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code}: {err_body[:200]}") from exc


def _call_ollama_local(prompt: str, system: Optional[str] = None) -> Dict[str, Any]:
    """Chiama Ollama locale come paracadute offline finale."""
    payload: Dict[str, Any] = {
        "model": LOCAL_OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }
    if system:
        payload["system"] = system
    t0 = time.perf_counter()
    data = _http_post_json(f"{LOCAL_OLLAMA_URL}/api/generate", payload, timeout=180.0)
    return {
        "ok": True,
        "provider": "ollama_local",
        "model": LOCAL_OLLAMA_MODEL,
        "latency_s": round(time.perf_counter() - t0, 2),
        "response": data.get("response", ""),
    }


def route_prompt(
    prompt: str,
    system: Optional[str] = None,
    provider: str = "auto",
) -> Dict[str, Any]:
    """Esegue la cascata Groq -> OpenRouter Free -> Ollama Locale."""
    order = (
        ["groq", "openrouter", "ollama"]
        if provider == "auto"
        else [provider]
    )
    errors: List[Dict[str, str]] = []

    for step in order:
        try:
            if step == "groq":
                res = _call_groq(prompt, system=system)
            elif step == "openrouter":
                res = _call_openrouter(prompt, system=system)
            elif step == "ollama":
                res = _call_ollama_local(prompt, system=system)
            else:
                raise ValueError(f"Provider sconosciuto: {step}")
            if errors:
                res["fallback_from"] = errors
            return res
        except Exception as exc:
            errors.append({"provider": step, "error": f"{type(exc).__name__}: {exc}"})

    return {"ok": False, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description="Free LLM Router (Groq -> OpenRouter -> Ollama Locale)")
    parser.add_argument("--prompt", type=str, help="Prompt da inviare al router")
    parser.add_argument("--system", type=str, default=None, help="System prompt opzionale")
    parser.add_argument("--provider", choices=["auto", "groq", "openrouter", "ollama"], default="auto")
    parser.add_argument("--json", action="store_true", help="Output JSON completo")
    args = parser.parse_args()

    if not args.prompt:
        parser.print_help()
        return 0

    res = route_prompt(args.prompt, system=args.system, provider=args.provider)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if res.get("ok"):
        print(f"[{res['provider']} | {res['model']} | {res['latency_s']}s]\n{res['response']}")
        return 0

    print(json.dumps(res, indent=2, ensure_ascii=False), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
