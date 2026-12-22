"""실사 R-1: 진짜 부산 아침 — 이른 아침 광안대교 사진(켄 번즈) → 부산항대교 배 위 실제 영상."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from .messages import morning_message
from .real_media import MEDIA, available
from .render_common import FPS, H, NFRAMES, W, ease_out_cubic, finish_audio, font, melody, ocean_noise, paste, progress, render_video, text_layer
from .scene_real import (SH, KenBurns, VideoClip, ai_clip, bottom_gradient, credit_layer, crossfade, date_block, finish,
                         grade, top_gradient)

CUT = 3.0  # 첫 장면 길이(초)


def build(d: dt.date, out: Path, brand: str = "", audio=True, **_):
    ai = ai_clip(d, "busan")
    photos = available("morning", kind="photo") or available("sea", kind="photo")
    if ai:
        shot_a = shot_b = ai[0]
        used = ai[1]
    elif not photos:
        raise FileNotFoundError("실사 소재가 없습니다: python -m morning_video.ai_video 또는 real_media 로 먼저 준비하세요.")
    else:
        shot_a = KenBurns(photos[0], zoom=(1.0, 1.10), pan=(0.35, 0.0))
        used = [photos[0]]
    vids = available("sea", "harbor", kind="video")
    if ai:
        pass
    elif vids:
        shot_b, used = VideoClip(vids[0], start=12.0, dur=NFRAMES / FPS - CUT + 0.4), used + [vids[0]]
    else:
        alt = [m for m in available("sea", "gwangan", kind="photo") if m not in photos[:1]]
        shot_b = KenBurns(alt[0], zoom=(1.12, 1.0)) if alt else KenBurns(photos[0], zoom=(1.25, 1.35), focus=(0.62, 0.42))
        used += alt[:1]

    msg = morning_message(d)
    t_kick, t_date = date_block(d)
    t_msg = text_layer(msg, font("serif", 70), (255, 255, 255), line_gap=0.45, shadow=(0, 3, 16, (0, 0, 0, 200)))
    t_loc = text_layer("BUSAN · 광안대교 · 부산항", font("semibold", 32), (255, 230, 200), shadow=SH)
    t_credit = credit_layer(used)
    t_brand = text_layer(brand, font("bold", 40), (255, 255, 255), shadow=SH) if brand else None
    total = NFRAMES / FPS

    def frame(t, i):
        if ai:
            base = shot_a.frame(t / total)
        elif t > CUT - 0.4:
            k = ease_out_cubic(progress(t, CUT - 0.4, 0.5))
            b_img = shot_b.frame((t - CUT + 0.4) / (total - CUT + 0.4))
            base = crossfade(shot_a.frame(t / (CUT + 0.4)), b_img, k)
        else:
            base = shot_a.frame(t / (CUT + 0.4))
        sun = (W * 0.7, H * 0.36, 520, (255, 190, 120), 0.35 + 0.1 * (t / total))
        img = finish(grade(base, warmth=0.55, contrast=1.1, sat=1.08), t, leak=sun, seed=d.toordinal())
        img.alpha_composite(top_gradient())
        img.alpha_composite(bottom_gradient())
        a = ease_out_cubic(progress(t, 0.2, 0.8))
        paste(img, t_kick, (W / 2, 150 + 14 * (1 - a)), a)
        a = ease_out_cubic(progress(t, 0.35, 0.8))
        paste(img, t_date, (W / 2, 245 + 18 * (1 - a)), a)
        a = ease_out_cubic(progress(t, 1.0, 1.0))
        paste(img, t_msg, (W / 2, 1470 + 20 * (1 - a)), a)
        a = ease_out_cubic(progress(t, 1.6, 0.8))
        paste(img, t_loc, (W / 2, 1690), a)
        if t_brand:
            paste(img, t_brand, (W / 2, 1760), a)
        paste(img, t_credit, (W / 2, H - 40), 0.9)
        fo = progress(t, total - 0.35, 0.35)
        if fo > 0:
            from PIL import Image
            img = Image.blend(img, Image.new("RGBA", (W, H), (0, 0, 0, 255)), fo * 0.5)
        return img

    snd = None
    if audio:
        notes = [(0.1, 62, 3.0, 0.3), (0.1, 69, 3.0, 0.25), (1.0, 74, 2.5, 0.25), (2.0, 76, 2.5, 0.22),
                 (3.0, 78, 2.5, 0.22), (3.8, 81, 1.8, 0.2)]
        snd = finish_audio(ocean_noise(seed=d.toordinal()) * 0.8 + melody(notes, decay=0.7, harmonics=((1, 1), (2, .2))),
                           vol=0.5)
    render_video(out, frame, snd)
    return {"scene": "real busan", "media": used if isinstance(used, str) else [m.file for m in used], "message": msg}
