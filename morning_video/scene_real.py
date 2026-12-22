"""실사(實寫) 스타일 R: 진짜 부산 사진·영상으로 만드는 아침 영상 3종의 공용 도구.

- 사진: 켄 번즈(천천히 다가가며 패닝) + 영화풍 색보정 + 빛 번짐 + 필름 그레인
- 가로 영상: 쇼츠에서 흔히 쓰는 '흐린 배경 + 가운데 원본' 9:16 구성 (ffmpeg)
- 하단에 소재 출처(저작자 · 라이선스)를 항상 표시
소재 목록과 내려받기는 real_media.py.
"""
from __future__ import annotations

import math
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .real_media import REAL, Media
from .render_common import FPS, H, NFRAMES, W, clamp, ease_in_out, font, lerp, paste, text_layer

# 소재별 구도 기준점 (0~1, 9:16 으로 자를 때 중심) — 미리보기로 맞춘 값
FOCUS = {
    "morning_gwangan.jpg": (0.42, 0.5),
    "gwangan_2019.jpg": (0.5, 0.5),
    "xmas_tree_city.jpg": (0.5, 0.5),
    "xmas_tree_appleysj.jpg": (0.42, 0.5),
}


class KenBurns:
    """사진 한 장을 9:16 로 자르고, 시간에 따라 확대·이동."""

    def __init__(self, m: Media, zoom=(1.0, 1.12), pan=(0.0, 0.0), focus=None):
        img = ImageOps.exif_transpose(Image.open(REAL / m.file)).convert("RGB")
        fx, fy = focus or FOCUS.get(m.file, (0.5, 0.5))
        # 9:16 영역 (원본 안에서 가능한 가장 큰 세로 사각형)
        ch = img.height
        cw = ch * W / H
        if cw > img.width:
            cw, ch = img.width, img.width * H / W
        x0 = clamp(fx * img.width - cw / 2, 0, img.width - cw)
        y0 = clamp(fy * img.height - ch / 2, 0, img.height - ch)
        self.img, self.box = img, (x0, y0, cw, ch)
        self.zoom, self.pan = zoom, pan

    def frame(self, p: float) -> Image.Image:
        x0, y0, cw, ch = self.box
        z = lerp(self.zoom[0], self.zoom[1], ease_in_out(p))
        w, h = cw / z, ch / z
        cx = x0 + cw / 2 + self.pan[0] * cw * (p - 0.5)
        cy = y0 + ch / 2 + self.pan[1] * ch * (p - 0.5)
        box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        return self.img.resize((W, H), Image.BICUBIC, box=box)


class PanoShot:
    """가로로 긴 저해상도 사진용: 흐린 배경 위에 원본을 선명하게 두고 천천히 가로로 훑는다."""

    def __init__(self, m: Media, box_h=760, top=330, focus=0.5, travel=0.18):
        img = ImageOps.exif_transpose(Image.open(REAL / m.file)).convert("RGB")
        bg = ImageOps.fit(img, (W // 4, H // 4), Image.BILINEAR, centering=(focus, 0.5))
        bg = bg.filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BICUBIC)
        self.bg = Image.eval(bg, lambda v: int(v * 0.55))
        self.scale = box_h * 1.12 / img.height
        self.fg = img.resize((int(img.width * self.scale), int(img.height * self.scale)), Image.LANCZOS)
        self.box_h, self.top, self.focus, self.travel = box_h, top, focus, travel
        r = 36
        mask = Image.new("L", (W - 80, box_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 81, box_h - 1), r, fill=255)
        self.mask = mask
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((40, top + 18, W - 40, top + box_h + 18), r, fill=(0, 0, 0, 150))
        self.shadow = sh.filter(ImageFilter.GaussianBlur(22))

    def frame(self, p: float) -> Image.Image:
        z = lerp(1.0, 1.06, ease_in_out(p))
        fg = self.fg if z == 1.0 else self.fg.resize((int(self.fg.width * z), int(self.fg.height * z)), Image.BILINEAR)
        cx = fg.width * (self.focus + self.travel * (p - 0.5))
        x0 = int(clamp(cx - (W - 80) / 2, 0, fg.width - (W - 80)))
        y0 = int((fg.height - self.box_h) / 2)
        crop = fg.crop((x0, y0, x0 + W - 80, y0 + self.box_h))
        out = self.bg.copy().convert("RGBA")
        out.alpha_composite(self.shadow)
        out.paste(crop, (40, self.top), self.mask)
        return out.convert("RGB")


class VideoClip:
    """가로 영상 → 9:16 (흐린 배경 + 가운데 원본). 필요한 구간만 ffmpeg 로 디코딩."""

    def __init__(self, m: Media, start: float, dur: float):
        flt = ("[0:v]split[a][b];[a]scale=-2:1920,crop=1080:1920,boxblur=24:2,eq=brightness=-0.08[bg];"
               "[b]scale=1080:-2,unsharp=5:5:0.8[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-80,fps=30")
        cmd = ["ffmpeg", "-loglevel", "error", "-ss", f"{start}", "-t", f"{dur + 0.2}", "-i", str(REAL / m.file),
               "-filter_complex", flt, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        n = len(raw) // (W * H * 3)
        self.frames = [Image.frombuffer("RGB", (W, H), raw[i * W * H * 3:(i + 1) * W * H * 3]) for i in range(n)]

    def frame(self, p: float) -> Image.Image:
        return self.frames[min(len(self.frames) - 1, int(p * (len(self.frames) - 1)))].copy()


class CoverClip:
    """세로/가로 영상을 9:16 화면에 꽉 차게(잘라서) 맞춤. 짧으면 느리게 늘려 5.5초를 채운다."""

    def __init__(self, path, dur: float):
        vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
        cmd = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", vf, "-t", f"{dur + 0.2}",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        n = len(raw) // (W * H * 3)
        self.frames = [Image.frombuffer("RGB", (W, H), raw[i * W * H * 3:(i + 1) * W * H * 3]) for i in range(n)]

    def frame(self, p: float) -> Image.Image:
        return self.frames[min(len(self.frames) - 1, int(clamp(p) * (len(self.frames) - 1)))].copy()


def ai_clip(d, name: str):
    """assets/ai/YYYY-MM-DD/<name>.mp4 가 있으면 (CoverClip, 출처문구) 를, 없으면 None."""
    import json
    from .ai_video import AI_DIR
    path = AI_DIR / d.isoformat() / f"{name}.mp4"
    if not path.exists():
        return None
    meta = path.with_suffix(".json")
    engine = json.loads(meta.read_text(encoding="utf-8")).get("engine", "ai") if meta.exists() else "ai"
    label = {"comfy": "Kling V3 (Comfy Router)", "ltx": "LTX-Video"}.get(engine, engine)
    return CoverClip(path, NFRAMES / FPS), f"AI 생성 영상 · {label}"


# ---------------------------------------------------------------- 색보정/효과

def grade(img: Image.Image, warmth=0.0, contrast=1.08, sat=1.05, lift=0.0) -> np.ndarray:
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    a = (a - 0.5) * contrast + 0.5 + lift
    g = a.mean(axis=2, keepdims=True)
    a = g + (a - g) * sat
    a[..., 0] *= 1 + warmth * 0.10
    a[..., 2] *= 1 - warmth * 0.08
    return np.clip(a, 0, 1)


_VIG = None


def finish(a: np.ndarray, t: float, leak=None, grain=5.0, seed=0) -> Image.Image:
    """비네팅 + 빛 번짐 + 그레인 후 RGBA 로."""
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        _VIG = np.clip(1 - 0.5 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / (H * 0.9)) ** 2) * 2.2, 0.5, 1)[..., None]
    a = a * _VIG
    if leak is not None:  # (x, y, 반경, (r,g,b), 세기)
        x, y, r, col, s = leak
        yy, xx = np.ogrid[0:H, 0:W]
        g = np.exp(-(((xx - x) ** 2 + (yy - y) ** 2) / (2 * r * r))).astype(np.float32)[..., None]
        a = 1 - (1 - a) * (1 - g * s * np.array(col, dtype=np.float32) / 255)  # 스크린 합성
    if grain:
        a = a + np.random.default_rng(int(t * 1000) + seed).normal(0, grain / 255, (H, W, 1)).astype(np.float32)
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


def crossfade(a: Image.Image, b: Image.Image, k: float) -> Image.Image:
    return b if k >= 1 else (a if k <= 0 else Image.blend(a, b, k))


_GRAD = {}


def bottom_gradient(top=0.55, strength=210) -> Image.Image:
    key = (top, strength)
    if key not in _GRAD:
        ys = np.linspace(0, 1, H)
        a = (np.clip((ys - top) / (1 - top), 0, 1) ** 1.3 * strength).astype(np.uint8)
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g.putalpha(Image.fromarray(np.repeat(a[:, None], W, axis=1)))
        _GRAD[key] = g
    return _GRAD[key]


_TOPG = {}


def top_gradient(bottom=0.32, strength=170) -> Image.Image:
    key = (bottom, strength)
    if key not in _TOPG:
        ys = np.linspace(0, 1, H)
        a = (np.clip(1 - ys / bottom, 0, 1) ** 1.2 * strength).astype(np.uint8)
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g.putalpha(Image.fromarray(np.repeat(a[:, None], W, axis=1)))
        _TOPG[key] = g
    return _TOPG[key]


def credit_layer(media) -> Image.Image:
    """media: Media 목록 또는 출처 문자열."""
    if isinstance(media, str):
        txt = media
    else:
        txt = "자료: " + " / ".join(dict.fromkeys(m.credit for m in media))
    return text_layer(txt, font("regular", 24), (235, 235, 235), shadow=(0, 1, 3, (0, 0, 0, 200)))


SH = (0, 3, 12, (0, 0, 0, 170))


def date_block(d, accent=(255, 220, 170)):
    from . import calendar_kr as cal
    en = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][d.weekday()]
    return (text_layer(f"{d.year} . {d.month:02d} . {d.day:02d}   {en}", font("semibold", 36), accent, shadow=SH),
            text_layer(f"{d.month}월 {d.day}일 {cal.WEEKDAYS[d.weekday()]}", font("bold", 92), (255, 255, 255), shadow=SH))


class Snow:
    """천천히 내리는 눈/빛 입자 (보케)."""

    def __init__(self, n=90, seed=1, color=(255, 255, 255)):
        rng = np.random.default_rng(seed)
        self.p = [(rng.uniform(0, W), rng.uniform(-H, H), rng.uniform(2, 9), rng.uniform(40, 120), rng.uniform(0, 6.28))
                  for _ in range(n)]
        self.color = color

    def draw(self, img: Image.Image, t: float, alpha=1.0):
        fx = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(fx)
        for x0, y0, r, v, ph in self.p:
            y = (y0 + v * t) % (H + 40) - 20
            x = x0 + 18 * math.sin(t * 1.2 + ph)
            a = int(200 * alpha * (0.5 + 0.5 * math.sin(t * 2 + ph)))
            d.ellipse((x - r, y - r, x + r, y + r), fill=self.color + (a,))
        img.alpha_composite(fx.filter(ImageFilter.GaussianBlur(1.4)))
