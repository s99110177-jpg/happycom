"""무료 LLM API 연결 모듈 (Groq / Google Gemini / OpenRouter).

키를 발급받아 환경변수에 넣으면 됩니다 (GitHub Actions는 Secrets 에 등록).
  - Groq        GROQ_API_KEY        https://console.groq.com/keys
  - Gemini      GEMINI_API_KEY      https://aistudio.google.com/apikey
  - OpenRouter  OPENROUTER_API_KEY  https://openrouter.ai/keys

연결 테스트:
  python llm_client.py "안녕?"                  # 키가 있는 곳을 차례로 시도
  python llm_client.py --provider gemini "안녕?"  # 특정 제공사만
  python llm_client.py --check                  # 제공사별 연결 상태 표시

코드에서 사용:
  from llm_client import ask
  text = ask("부산 아침 인사 한 줄 써줘")            # 자동 (실패하면 다음 제공사로)
  text = ask("...", provider="openrouter")

자동 순서는 LLM_PROVIDERS 환경변수로 바꿀 수 있습니다 (기본: groq,gemini,openrouter).
모델은 GROQ_MODEL / GEMINI_MODEL / OPENROUTER_MODEL 로 바꿀 수 있습니다.
"""
from __future__ import annotations

import os
import sys

PROVIDERS = {
    # 이름: (키 환경변수, 모델 환경변수, 기본 모델)
    "groq": ("GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "gemini": ("GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite"),
    # openrouter/free: 그때그때 사용 가능한 무료(:free) 모델로 자동 연결
    "openrouter": ("OPENROUTER_API_KEY", "OPENROUTER_MODEL", "openrouter/free"),
}


def _key(provider: str) -> str:
    env = PROVIDERS[provider][0]
    key = os.environ.get(env)
    if not key and provider == "gemini":
        key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError(f"{env} 환경변수가 설정되지 않았습니다.")
    return key


def _model(provider: str, model: str | None) -> str:
    _, env, default = PROVIDERS[provider]
    return model or os.environ.get(env) or default


def _ask_groq(prompt, system, model, temperature, max_tokens):
    from groq import Groq

    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": prompt})
    resp = Groq(api_key=_key("groq")).chat.completions.create(
        model=_model("groq", model), messages=messages,
        temperature=temperature, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content or ""


def _ask_gemini(prompt, system, model, temperature, max_tokens):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=_key("gemini"))
    resp = client.models.generate_content(
        model=_model("gemini", model),
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            max_output_tokens=max_tokens,
        ),
    )
    return resp.text or ""


def _ask_openrouter(prompt, system, model, temperature, max_tokens):
    import httpx  # groq 패키지와 함께 설치됨

    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": prompt})
    r = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {_key('openrouter')}",
                 "X-Title": "happycom-morning-video"},
        json={"model": _model("openrouter", model), "messages": messages,
              "temperature": temperature, "max_tokens": max_tokens},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


_CALLERS = {"groq": _ask_groq, "gemini": _ask_gemini, "openrouter": _ask_openrouter}


def ask(prompt: str, *, provider: str | None = None, system: str | None = None,
        model: str | None = None, temperature: float = 0.8,
        max_tokens: int = 512) -> str:
    """프롬프트를 보내고 답변 텍스트를 돌려준다.

    provider 를 주지 않으면 LLM_PROVIDERS 순서대로 시도하고, 모두 실패하면 예외.
    """
    if provider:
        order = [provider]
    else:
        order = [p.strip() for p in
                 os.environ.get("LLM_PROVIDERS", "groq,gemini,openrouter").split(",")
                 if p.strip()]
    errors = []
    for p in order:
        if p not in _CALLERS:
            errors.append(f"{p}: 알 수 없는 제공사")
            continue
        try:
            return _CALLERS[p](prompt, system, model if provider else None,
                               temperature, max_tokens).strip()
        except Exception as e:
            errors.append(f"{p}: {e}")
    raise RuntimeError("모든 LLM 제공사 호출 실패 → " + " | ".join(errors))


def check() -> dict[str, str]:
    """제공사별로 짧은 요청을 보내 연결 상태를 확인한다."""
    result = {}
    for p in PROVIDERS:
        try:
            ask("OK 라고만 답해.", provider=p, max_tokens=16, temperature=0)
            result[p] = f"OK ({_model(p, None)})"
        except Exception as e:
            result[p] = f"실패: {e}"
    return result


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--check"]:
        for name, status in check().items():
            print(f"{name:11s} {status}")
        sys.exit(0)
    chosen = None
    if args[:1] == ["--provider"] and len(args) >= 2:
        chosen, args = args[1], args[2:]
    question = " ".join(args) or "한국어로 짧게 아침 인사를 해줘."
    try:
        print(ask(question, provider=chosen))
    except Exception as e:
        print(f"[LLM 연결 실패] {e}", file=sys.stderr)
        sys.exit(1)
