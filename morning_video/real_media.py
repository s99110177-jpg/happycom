"""실사(實寫) 영상용 사진·영상 소재 목록과 내려받기.

소재는 위키미디어 공용(Wikimedia Commons)의 자유 이용 허락 사진/영상만 쓴다.
라이선스 조건(저작자 표시, CC BY-SA 는 같은 조건 변경 허락)을 지키기 위해 영상 하단에 출처를 넣고
assets/real/CREDITS.md 에 목록을 남긴다.

    python -m morning_video.real_media            # 목록의 소재를 assets/real/ 로 내려받기 (이미 있으면 건너뜀)

직접 찍은 사진을 쓰려면 assets/real/ 에 넣고 MEDIA 에 한 줄 추가한다(credit 에 본인 이름).
"""
from __future__ import annotations

import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .render_common import REPO

REAL = REPO / "assets" / "real"
UA = "Mozilla/5.0 (compatible; happy-morning-video/1.0)"


@dataclass(frozen=True)
class Media:
    file: str           # assets/real/ 안의 파일 이름
    commons: str        # Commons 파일 이름 (File: 제외)
    kind: str           # photo / video
    tags: tuple         # morning, gwangan, christmas, city, harbor ...
    author: str
    license: str

    @property
    def credit(self) -> str:
        return f"{self.author} · {self.license} · Wikimedia Commons"

    @property
    def page(self) -> str:
        return "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(self.commons.replace(" ", "_"))


MEDIA = [
    Media("morning_gwangan.jpg", "Marine City and Gwangan Bridge at Early Morning.jpg", "photo",
          ("morning", "gwangan", "sea"), "Rowan Peter", "CC BY-SA 2.0"),
    Media("gwangan_2019.jpg", "Gwangandaegyo in 2019 - 1.jpg", "photo",
          ("gwangan", "sea", "day"), "Garam", "Attribution"),
    Media("xmas_tree_city.jpg", "The Busan Christmas Tree Festival.jpg", "photo",
          ("christmas", "night", "city"), "Busan Metropolitan City", "CC BY-SA 4.0"),
    Media("xmas_tree_appleysj.jpg", "Busan Christmas Festival.jpg", "photo",
          ("christmas", "night", "city"), "Appleysj", "CC BY-SA 4.0"),
    Media("harbor_ferry.webm", "Busan Harbor Bridge - from ferry - 2013-9-5.webm", "video",
          ("harbor", "sea", "day", "motion"), "Nesnad", "CC BY-SA 4.0"),
]


def _md5_path(name: str) -> str:
    import hashlib
    n = name.replace(" ", "_")
    h = hashlib.md5(n.encode()).hexdigest()
    return f"{h[0]}/{h[:2]}/{urllib.parse.quote(n)}"


def urls(m: Media) -> list[str]:
    p = _md5_path(m.commons)
    n = urllib.parse.quote(m.commons.replace(" ", "_"))
    if m.kind == "video":
        return [f"https://upload.wikimedia.org/wikipedia/commons/transcoded/{p}/{n}.480p.vp9.webm",
                f"https://upload.wikimedia.org/wikipedia/commons/{p}"]
    # upload.wikimedia.org 는 표준 썸네일 폭만 허용한다 (https://w.wiki/GHai)
    return [f"https://upload.wikimedia.org/wikipedia/commons/thumb/{p}/{w}px-{n}" for w in (3840, 1920)]


def _ok(path: Path, kind: str) -> bool:
    if not path.exists() or path.stat().st_size < 20000:
        return False
    head = path.read_bytes()[:16]
    return head.startswith(b"\xff\xd8") if kind == "photo" else head.startswith(b"\x1a\x45\xdf\xa3")


def fetch(delay=4.0) -> list[str]:
    REAL.mkdir(parents=True, exist_ok=True)
    missing = []
    for m in MEDIA:
        dst = REAL / m.file
        if _ok(dst, m.kind):
            continue
        got = False
        for u in urls(m):
            try:
                req = urllib.request.Request(u, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=60) as r:
                    dst.write_bytes(r.read())
                if _ok(dst, m.kind):
                    print(f"  ✔ {m.file}  ({dst.stat().st_size // 1024}KB)  <- {u.split('/')[2]}")
                    got = True
                    break
            except Exception as e:  # 네트워크/429 등
                print(f"  … {m.file}: {u.split('/')[2]} {type(e).__name__}: {str(e)[:80]}")
            time.sleep(delay)
        if not got:
            dst.unlink(missing_ok=True)
            missing.append(m.file)
    write_credits()
    return missing


def write_credits():
    lines = ["# 실사 소재 출처", "",
             "영상에 쓰인 사진·영상은 위키미디어 공용의 자유 이용 허락 저작물입니다. "
             "CC BY-SA 소재가 들어간 영상은 같은 라이선스(CC BY-SA)로 공유해야 하며, 영상 하단에 출처를 표시합니다.", "",
             "| 파일 | 원본 | 저작자 | 라이선스 |", "|---|---|---|---|"]
    for m in MEDIA:
        lines.append(f"| `{m.file}` | [{m.commons}]({m.page}) | {m.author} | {m.license} |")
    (REAL / "CREDITS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def available(*tags: str, kind: str | None = None) -> list[Media]:
    """태그를 하나라도 가진, 실제로 내려받아 둔 소재."""
    out = []
    for m in MEDIA:
        if kind and m.kind != kind:
            continue
        if tags and not set(tags) & set(m.tags):
            continue
        if _ok(REAL / m.file, m.kind):
            out.append(m)
    return out


if __name__ == "__main__":
    miss = fetch()
    print("없음:" if miss else "모두 준비됨", ", ".join(miss))
