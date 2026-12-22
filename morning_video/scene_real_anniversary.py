"""실사 R-2: 오늘의 기념일 — 기념일과 어울리는 실제 사진 위에 제목. 없으면 다가오는 기념일 D-day.

예) 성탄절 즈음: 부산 광복로 크리스마스트리문화축제 사진 + 내리는 눈.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from PIL import Image

from . import calendar_kr as cal
from .real_media import REAL, available
from .render_common import (FPS, H, NFRAMES, W, clamp, ease_out_back, ease_out_cubic, emoji_image, finish_audio,
                            fit_font, font, melody, paste, progress, render_video, text_layer)
from .scene_anniversary import _wrap_title
from .scene_real import SH, KenBurns, PanoShot, Snow, ai_clip, bottom_gradient, credit_layer, crossfade, finish, grade, top_gradient

# 기념일 이름에 들어간 낱말 → 소재 태그
THEME_TAGS = [(("성탄", "크리스마스"), ("christmas",)), (("바다", "해양"), ("sea",)), (("부산",), ("gwangan", "city"))]


def _tags_for(name: str):
    for words, tags in THEME_TAGS:
        if any(w in name for w in words):
            return tags
    return ("city", "gwangan")


def build(d: dt.date, out: Path, brand: str = "", audio=True, **_):
    days = cal.days_of(d)
    dday = None
    if days:
        main = days[0]
    else:
        main, dday = cal.next_notable(d) or (cal.Day("평범해서 소중한 날", "특별한 일 없는 오늘도\n충분히 소중한 하루", "🍀"), None)
    ai = ai_clip(d, "anniversary")
    photos = available(*_tags_for(main.name), kind="photo") or available(kind="photo")
    xmas = "christmas" in _tags_for(main.name)
    pano = False
    if ai:
        shots = [ai[0]]
    elif not photos:
        raise FileNotFoundError("실사 소재가 없습니다: python -m morning_video.ai_video 또는 real_media 로 먼저 준비하세요.")
    else:
        w0, h0 = Image.open(REAL / photos[0].file).size
        pano = w0 / h0 > 1.5 and h0 < 1400   # 가로로 길고 해상도가 낮으면 파노라마 배치
        if pano:
            shots = [PanoShot(photos[0], focus=0.48)]
        else:
            shots = [KenBurns(photos[0], zoom=(1.0, 1.08), pan=(-0.04, 0))]
            if len(photos) > 1:
                shots.append(KenBurns(photos[1], zoom=(1.12, 1.02), pan=(0.04, 0)))
    snow = Snow(110 if xmas else 50, seed=d.toordinal(), color=(255, 255, 255) if xmas else (255, 230, 180))

    t_date = text_layer(cal.korean_date(d), font("semibold", 42), (255, 255, 255), shadow=SH)
    t_head = text_layer("다가오는 기념일" if dday else "오늘은", font("semibold", 50), (255, 220, 170), shadow=SH)
    title = _wrap_title(main.name, 9)
    big = 0.8 if pano else 1.0
    t_title = text_layer(title, fit_font(title, "bold", 960, int((140 if "\n" not in title else 110) * big)), (255, 255, 255),
                         line_gap=0.12, shadow=(0, 6, 20, (0, 0, 0, 200)))
    t_dday = text_layer(f"D-{dday}", font("bold", int(200 * big)), (255, 214, 120),
                        shadow=(0, 8, 24, (0, 0, 0, 200))) if dday else None
    place = {"christmas": "부산 광복로 크리스마스트리문화축제"}.get(next(iter(_tags_for(main.name))), "")
    t_place = text_layer(place, font("semibold", 34), (255, 236, 210), shadow=SH) if (pano and place) else None
    t_desc = text_layer(main.desc, font("semibold", 52), (255, 255, 255), line_gap=0.4, shadow=SH)
    emo = emoji_image(main.emoji, 150)
    t_credit = credit_layer(ai[1] if ai else photos[:len(shots)])
    t_brand = text_layer(brand, font("bold", 40), (255, 255, 255), shadow=SH) if brand else None
    total = NFRAMES / FPS
    cut = 2.8

    def frame(t, i):
        if len(shots) > 1 and t > cut - 0.4:
            k = ease_out_cubic(progress(t, cut - 0.4, 0.6))
            base = crossfade(shots[0].frame(t / total), shots[1].frame((t - cut + 0.4) / (total - cut + 0.4)), k)
        else:
            base = shots[0].frame(t / total)
        img = finish(grade(base, warmth=0.25 if xmas else 0.45, contrast=1.08, sat=1.1, lift=-0.03), t, grain=4,
                     seed=d.toordinal())
        snow.draw(img, t, 0.9 if xmas else 0.5)
        if not pano:
            img.alpha_composite(top_gradient(0.3, 150))
            img.alpha_composite(bottom_gradient(0.4, 225))
        a = ease_out_cubic(progress(t, 0.1, 0.6))
        paste(img, t_date, (W / 2, 150 - 20 * (1 - a)), a)
        a = ease_out_cubic(progress(t, 0.5, 0.6))
        head_y = 250 if pano else 1010
        paste(img, t_head, (W / 2, head_y + 20 * (1 - a)), a)
        pe = progress(t, 0.6, 0.6)
        if pe > 0:
            sc = clamp(ease_out_back(pe), 0.01, 2)
            paste(img, emo.resize((max(1, int(emo.width * sc)),) * 2), (W - 150, 1080) if pano else (W / 2, 890),
                  clamp(pe * 2))
        a = ease_out_cubic(progress(t, 0.8, 0.8))
        if t_place:
            paste(img, t_place, (W / 2, 1135), ease_out_cubic(progress(t, 0.4, 0.6)))
        y = 1320 if pano else 1140 + t_title.height / 2
        paste(img, t_title, (W / 2, y + 30 * (1 - a)), a)
        y = 1505 if pano else y + t_title.height / 2 + 30
        if t_dday:
            k = clamp(ease_out_back(progress(t, 1.2, 0.6)), 0, 2)
            dd = t_dday.resize((max(1, int(t_dday.width * k)), max(1, int(t_dday.height * k))), Image.BILINEAR)
            paste(img, dd, (W / 2, y + (0 if pano else t_dday.height / 2)), clamp(k))
            y = 1700 if pano else y + t_dday.height - 10
        a = ease_out_cubic(progress(t, 1.7, 0.8))
        paste(img, t_desc, (W / 2, y + (0 if pano else t_desc.height / 2 + 10)), a)
        if t_brand:
            paste(img, t_brand, (W / 2, H - 100), a)
        paste(img, t_credit, (W / 2, H - 40), 0.9)
        fo = progress(t, total - 0.3, 0.3)
        if fo > 0:
            img = Image.blend(img, Image.new("RGBA", (W, H), (0, 0, 0, 255)), fo * 0.5)
        return img

    snd = None
    if audio:
        bells = [(0.4, 76, 1.6, .5), (0.7, 76, 1.6, .5), (1.0, 76, 2.0, .55), (1.6, 76, 1.6, .5), (1.9, 76, 1.6, .5),
                 (2.2, 76, 2.0, .55), (2.8, 76, 1.2, .5), (3.1, 79, 1.2, .5), (3.4, 72, 1.2, .5), (3.7, 74, 1.2, .5),
                 (4.0, 76, 2.0, .6)] if xmas else \
                [(0.4, 72, 1.5, .5), (0.8, 76, 1.5, .5), (1.2, 79, 2, .5), (2.4, 84, 2, .45)]
        snd = finish_audio(melody(bells, decay=2.2, harmonics=((1, 1), (2.76, .4), (5.4, .2))), vol=0.45)
    render_video(out, frame, snd)
    return {"main": main.name, "dday": dday, "media": ai[1] if ai else [m.file for m in photos[:len(shots)]]}
