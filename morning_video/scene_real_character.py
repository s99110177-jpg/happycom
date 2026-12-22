"""실사 R-3: 실사 배경 + 캐릭터 합성 — 진짜 광안리 풍경 속에 해피 갈매기가 날아와 앉아 인사한다(AR 느낌).

캐릭터는 배경의 색감에 맞춰 살짝 톤을 맞추고, 바닥 그림자를 넣어 실제 장면에 있는 것처럼 보이게 한다.
"""
from __future__ import annotations

import datetime as dt
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import calendar_kr as cal
from .messages import character_message, weekday_tag
from .real_media import available
from .render_common import (FPS, H, NFRAMES, W, clamp, ease_out_back, ease_out_cubic, finish_audio, font, melody,
                            paste, progress, render_video, rounded_rect_layer, text_layer)
from .scene_character import CH, CW, INK, WEEK_STYLE, draw_gull
from .scene_real import SH, KenBurns, ai_clip, credit_layer, finish, grade, top_gradient


def _tone(g: Image.Image, tint, k=0.12) -> Image.Image:
    a = np.asarray(g, dtype=np.float32)
    a[..., :3] = a[..., :3] * (1 - k) + np.array(tint, dtype=np.float32) * k
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")


def build(d: dt.date, out: Path, brand: str = "", audio=True, **_):
    ai = ai_clip(d, "character")
    photos = available("day", kind="photo") or available("sea", kind="photo") or available(kind="photo")
    if ai:
        bg = ai[0]
    elif not photos:
        raise FileNotFoundError("실사 소재가 없습니다: python -m morning_video.ai_video 또는 real_media 로 먼저 준비하세요.")
    else:
        bg = KenBurns(photos[0], zoom=(1.0, 1.06), pan=(0.0, 0.0), focus=(0.6, 0.5))
    _, _, accent = WEEK_STYLE[d.weekday()]
    # 배경 평균색으로 캐릭터 톤 맞춤
    sample = np.asarray(bg.frame(0.5).resize((64, 112)), dtype=np.float32).reshape(-1, 3).mean(axis=0)
    cache = {}

    def gull(wing, blink, mouth):
        key = (round(wing / 4) * 4, blink, round(mouth, 1))
        if key not in cache:
            g = draw_gull(key[0], key[1], key[2], accent).resize((int(CW * 0.78), int(CH * 0.78)), Image.LANCZOS)
            cache[key] = _tone(g, sample)
        return cache[key]

    shadow = Image.new("RGBA", (420, 70), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((0, 0, 419, 69), fill=(0, 0, 0, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))

    msg = character_message(d)
    tag = weekday_tag(d)
    t_md = text_layer(f"{d.month}월 {d.day}일", font("round", 120), (255, 255, 255), stroke=10, stroke_fill=INK)
    t_wd = text_layer(f"{d.year} · {cal.WEEKDAYS[d.weekday()]}", font("round", 52), (255, 255, 255), shadow=SH)
    t_tag = text_layer(tag, font("round", 48), (255, 255, 255))
    pill = rounded_rect_layer(t_tag.width + 80, 88, 44, accent + (255,), INK + (255,), 5)
    pill.alpha_composite(t_tag, ((pill.width - t_tag.width) // 2, (88 - t_tag.height) // 2 - 2))
    mt = text_layer(msg, font("round", 64), INK, line_gap=0.25)
    bub = Image.new("RGBA", (mt.width + 100, mt.height + 130), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bub)
    bw, bh = mt.width + 96, mt.height + 70
    bd.rounded_rectangle((2, 2, bw, bh), 46, fill=(255, 255, 255, 240), outline=INK + (255,), width=7)
    bd.polygon([(bw * 0.55, bh - 6), (bw * 0.7, bh - 6), (bw * 0.66, bh + 50)], fill=(255, 255, 255, 240))
    bd.line([(bw * 0.55, bh - 2), (bw * 0.66, bh + 50), (bw * 0.7, bh - 2)], fill=INK + (255,), width=7)
    bub.alpha_composite(mt, (48, 34))
    t_credit = credit_layer(ai[1] if ai else photos[:1])
    t_brand = text_layer(brand, font("bold", 40), (255, 255, 255), shadow=SH) if brand else None
    total = NFRAMES / FPS
    base_y = 1640

    def frame(t, i):
        img = finish(grade(bg.frame(t / total), warmth=0.35, contrast=1.06, sat=1.08), t, grain=4, seed=d.toordinal())
        img.alpha_composite(top_gradient(0.3, 160))
        # 갈매기: 오른쪽 위에서 날아 내려와 착지 → 손 흔들기
        pf = progress(t, 0.2, 1.1)
        if pf > 0:
            k = ease_out_cubic(pf)
            gx = 980 - (980 - W / 2) * k
            gy = base_y - 900 * (1 - k) ** 2
            land = t - 1.3
            squash = 0.08 * math.exp(-land * 7) * math.cos(land * 22) if land > 0 else 0
            flying = pf < 1
            wing = 60 * math.sin(t * 16) + 20 if flying else 35 + 35 * math.sin((t - 1.3) * 7.5)
            talking = 2.0 < t < 3.4
            g = gull(wing, 1 if abs(t - 4.4) < 0.07 else 0, (0.5 + 0.5 * math.sin(t * 18)) if talking else 0.2)
            if abs(squash) > 0.003:
                g = g.resize((int(g.width * (1 + squash)), int(g.height * (1 - squash))), Image.BILINEAR)
            hop = 0 if flying else 6 * math.sin(t * 3)
            sh_k = clamp(1 - (base_y - gy) / 900, 0.25, 1)
            paste(img, shadow.resize((int(420 * sh_k), int(70 * sh_k))), (gx, base_y - 6), sh_k)
            paste(img, g, (gx - g.width / 2, gy - g.height - hop), anchor="lt")
        # 날짜
        a = ease_out_back(progress(t, 0.0, 0.6))
        paste(img, t_md, (W / 2, 200 - 60 * (1 - clamp(a))), clamp(a * 1.5))
        a = ease_out_cubic(progress(t, 0.3, 0.6))
        paste(img, t_wd, (W / 2, 320), a)
        a = clamp(ease_out_back(progress(t, 0.6, 0.5)))
        if a > 0.01:
            paste(img, pill.resize((max(1, int(pill.width * a)), max(1, int(pill.height * a)))), (W / 2, 430))
        # 말풍선
        pb = progress(t, 1.6, 0.45)
        if pb > 0:
            k = clamp(ease_out_back(pb), 0.01, 2)
            b2 = bub.resize((max(1, int(bub.width * k)), max(1, int(bub.height * k))), Image.BILINEAR)
            paste(img, b2, (W / 2 - 60, 880), clamp(pb * 2))
        if t_brand:
            paste(img, t_brand, (W / 2, H - 100), ease_out_cubic(progress(t, 2.0, 0.5)))
        paste(img, t_credit, (W / 2, H - 40), 0.9)
        fo = progress(t, total - 0.3, 0.3)
        if fo > 0:
            img = Image.blend(img, Image.new("RGBA", (W, H), (255, 255, 255, 255)), fo * 0.4)
        return img

    snd = None
    if audio:
        from .render_common import ocean_noise
        notes = [(0.3, 84, .2, .4), (0.45, 86, .2, .4), (0.6, 88, .3, .4), (1.3, 60, .3, .6),
                 (1.8, 72, .3, .5), (2.0, 76, .3, .5), (2.2, 79, .5, .55), (2.8, 77, .3, .5), (3.0, 76, .3, .5),
                 (3.2, 74, .5, .5), (3.8, 72, 1.4, .55), (3.8, 76, 1.4, .4)]
        snd = finish_audio(melody(notes, decay=4.0, harmonics=((1, 1), (2, .35))) + ocean_noise(seed=7) * 0.35, vol=0.5)
    render_video(out, frame, snd)
    return {"media": ai[1] if ai else [m.file for m in photos[:1]], "message": msg, "tag": tag}
