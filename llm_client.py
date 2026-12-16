"""Groq 무료 LLM API 연결 모듈.

사용 전 준비:
  1. https://console.groq.com/keys 에서 무료 API 키 발급
  2. 환경변수 GROQ_API_KEY 에 키 설정 (GitHub Actions는 Secrets 에 등록)
  3. 연결 테스트:  python llm_client.py "안녕?"

코드에서 사용:
  from llm_client import ask
  text = ask("부산 아침 인사 한 줄 써줘")

모델은 환경변수 GROQ_MODEL 로 바꿀 수 있습니다 (기본: openai/gpt-oss-120b).
무료 플랜 한도(대략): 분당 30회, 하루 1,000회.
"""
from __future__ import annotations

import os
import sys

DEFAULT_MODEL = "openai/gpt-oss-120b"


def ask(prompt: str, *, system: str | None = None, model: str | None = None,
        temperature: float = 0.8, max_tokens: int = 512) -> str:
    """프롬프트를 보내고 답변 텍스트를 돌려준다. 키가 없거나 실패하면 예외."""
    from groq import Groq

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY 환경변수가 설정되지 않았습니다.")

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    client = Groq(api_key=api_key)
    resp = client.chat.completions.create(
        model=model or os.environ.get("GROQ_MODEL", DEFAULT_MODEL),
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "한국어로 짧게 아침 인사를 해줘."
    try:
        print(ask(question))
    except Exception as e:  # 연결 테스트용 메시지
        print(f"[Groq 연결 실패] {e}", file=sys.stderr)
        sys.exit(1)
