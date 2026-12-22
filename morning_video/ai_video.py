"""실사형 AI 영상 생성: 프롬프트 → 사진 같은 9:16 영상 클립.

엔진 (위에서부터 시도):
  1) comfy  : Comfy Router(api.comfy.org)로 Kling V3 호출. 유료, 가장 사실적. 키는 환경의 네트워크 비밀(COMFY API key)로 주입된다.
  2) ltx    : Hugging Face Space 'Lightricks/ltx-video-distilled' (무료, ZeroGPU 할당량 필요, HF_TOKEN 이 있으면 사용)

생성한 클립은 assets/ai/YYYY-MM-DD/<이름>.mp4 에 저장해 같은 날 다시 만들 때 재사용한다(비용 절약).
AI 로 만든 장면이므로 영상에는 'AI 생성 영상' 표시를 넣는다.

    python -m morning_video.ai_video --date 2026-12-23     # 그날 쓸 클립 3개 미리 생성
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import time
import urllib.request
import uuid
from pathlib import Path

from . import calendar_kr as cal
from .render_common import REPO

AI_DIR = REPO / "assets" / "ai"
COMFY = "https://api.comfy.org/v2/models/kling/kling-v3"
NEG = "text, watermark, logo, subtitles, cartoon, illustration, CGI look, distorted, deformed, blurry, flicker"
STYLE = "Real documentary footage, photorealistic, natural colors, 4k, smooth stable camera motion. "


def _req(url, body=None, method=None):
    headers = {"X-API-Key": os.environ.get("COMFY_API_KEY", "placeholder"),  # 프록시가 실제 키로 바꿔 넣음
               "Content-Type": "application/json"}
    if body is not None:
        headers["Idempotency-Key"] = str(uuid.uuid4())
    r = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                               headers=headers, method=method or ("POST" if body is not None else "GET"))
    with urllib.request.urlopen(r, timeout=120) as resp:
        return resp.status, json.loads(resp.read() or b"{}"), dict(resp.headers)


def _comfy(prompt: str, out: Path, seconds=6) -> Path:
    body = {"aspect_ratio": "9:16", "duration": str(seconds), "mode": "std", "sound": "off", "cfg_scale": 0.5,
            "prompt": STYLE + prompt, "negative_prompt": NEG}
    _, sub, _ = _req(COMFY + "/requests", body)
    rid = sub["request_id"]
    for _ in range(120):  # 최대 약 10분
        code, res, hdr = _req(f"{COMFY}/requests/{rid}")
        if code == 200 and res.get("data", {}).get("task_status") == "succeed":
            url = res["data"]["task_result"]["videos"][0]["url"]
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "morning-video"}), timeout=300) as r:
                out.write_bytes(r.read())
            return out
        if res.get("status") in ("FAILED", "CANCELLED") or res.get("data", {}).get("task_status") == "failed":
            raise RuntimeError(f"Comfy/Kling 실패: {json.dumps(res, ensure_ascii=False)[:300]}")
        time.sleep(float(hdr.get("Retry-After", 5)))
    raise TimeoutError("Comfy/Kling 응답 시간 초과")


def _ltx(prompt: str, out: Path, seconds=6, seed=0) -> Path:
    from gradio_client import Client
    c = Client("Lightricks/ltx-video-distilled", hf_token=os.environ.get("HF_TOKEN"), verbose=False)
    r = c.predict(prompt=STYLE + prompt, negative_prompt=NEG, input_image_filepath=None, input_video_filepath=None,
                  height_ui=1216, width_ui=704, mode="text-to-video", duration_ui=seconds, ui_frames_to_use=9,
                  seed_ui=seed, randomize_seed=False, ui_guidance_scale=1, improve_texture_flag=True,
                  api_name="/text_to_video")
    shutil.copy(r[0]["video"], out)
    return out


def generate(name: str, prompt: str, d: dt.date, engines=("comfy", "ltx")) -> Path:
    folder = AI_DIR / d.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{name}.mp4"
    if out.exists() and out.stat().st_size > 50000:
        return out
    errors = []
    for e in engines:
        try:
            print(f"  ▶ AI 클립 생성: {name} ({e})")
            path = _comfy(prompt, out) if e == "comfy" else _ltx(prompt, out, seed=d.toordinal())
            (folder / f"{name}.json").write_text(json.dumps({"engine": e, "prompt": prompt}, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
            return path
        except Exception as ex:  # 다음 엔진으로
            errors.append(f"{e}: {type(ex).__name__}: {str(ex)[:160]}")
            print("   ", errors[-1])
    raise RuntimeError("AI 영상 생성 실패 — " + " | ".join(errors))


# ---------------------------------------------------------------- 그날의 장면 프롬프트

def prompts_for(d: dt.date) -> dict[str, str]:
    days = cal.days_of(d)
    target = days[0] if days else (cal.next_notable(d) or (None, None))[0]
    name = target.name if target else ""
    winter = d.month in (12, 1, 2)
    season = "crisp winter morning, light haze" if winter else ("spring morning, cherry blossoms" if d.month in (3, 4) else "fresh morning")
    busan = (f"Slow drone shot at sunrise over Gwangalli Beach in Busan, South Korea, {season}. The long double-deck "
             "Gwangan suspension bridge stretches across the calm bay, apartment towers of Haeundae on the shore, "
             "golden sunlight glittering on gentle waves, a few seagulls gliding.")
    if "성탄" in name or "크리스마스" in name:
        anniv = ("Night street in Gwangbok-ro, Busan, decorated for Christmas: a giant illuminated Christmas tree, "
                 "warm string lights over the street, gentle snowfall, people strolling in winter coats, bokeh lights, "
                 "slow push-in camera.")
    elif target and target.solemn:
        anniv = "Quiet dawn at a memorial park in Busan, rows of white flowers, soft mist, calm slow camera, respectful mood."
    else:
        anniv = (f"Festive yet calm scene in Busan celebrating '{name}', city streets in the morning, soft sunlight, "
                 "people walking, slow camera.") if name else busan
    char = ("Close view of the sandy shore of Gwangalli Beach in Busan in the morning, small waves rolling in, the "
            "Gwangan Bridge softly out of focus in the background, empty space in the lower center of the frame, static "
            "camera on a tripod, gentle natural motion only.")
    return {"busan": busan, "anniversary": anniv, "character": char}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--engine", choices=["comfy", "ltx"], action="append")
    a = ap.parse_args(argv)
    d = dt.date.fromisoformat(a.date) if a.date else cal.today_kst()
    for name, p in prompts_for(d).items():
        print(generate(name, p, d, tuple(a.engine or ("comfy", "ltx"))))


if __name__ == "__main__":
    main()
