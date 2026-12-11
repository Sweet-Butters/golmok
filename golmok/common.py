"""Shared constants and helpers."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path("data") / "golmok.rl"          # relative to the repo root
SOURCE_DIR = Path("data") / "source"
QUERY_DIR = Path("queries")
WEB_DATA_DIR = Path("web") / "public" / "data"

AS_OF = "2026-12-11"                           # the fixed demo date
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBED_DIMS = 384
NEAR_MAX_METERS = 700
WALK_METERS_PER_MIN = 70                       # straight-line metres per walking minute (rough, includes detours)
SIMILAR_K = 3

DISTRICTS_EN = {
    "종로구": "Jongno-gu", "중구": "Jung-gu", "용산구": "Yongsan-gu", "성동구": "Seongdong-gu",
    "광진구": "Gwangjin-gu", "동대문구": "Dongdaemun-gu", "중랑구": "Jungnang-gu", "성북구": "Seongbuk-gu",
    "강북구": "Gangbuk-gu", "도봉구": "Dobong-gu", "노원구": "Nowon-gu", "은평구": "Eunpyeong-gu",
    "서대문구": "Seodaemun-gu", "마포구": "Mapo-gu", "양천구": "Yangcheon-gu", "강서구": "Gangseo-gu",
    "구로구": "Guro-gu", "금천구": "Geumcheon-gu", "영등포구": "Yeongdeungpo-gu", "동작구": "Dongjak-gu",
    "관악구": "Gwanak-gu", "서초구": "Seocho-gu", "강남구": "Gangnam-gu", "송파구": "Songpa-gu",
    "강동구": "Gangdong-gu", "춘천시": "Chuncheon-si", "가평군": "Gapyeong-gun",
}
AREAS = {  # area -> (English name, district Korean name)
    "euljiro": ("Euljiro", "중구"), "myeongdong": ("Myeongdong", "중구"), "namdaemun": ("Namdaemun", "중구"),
    "sinchon": ("Sinchon", "서대문구"), "hongdae": ("Hongdae", "마포구"), "chuncheon": ("Chuncheon", "춘천시"),
    "nami": ("Nami Island", "춘천시"),
}
KINDS_KO = {  # kind -> Korean words, space separated so the full-text index can match each word
    "exhibition": "전시", "classical concert": "클래식 공연", "festival": "축제", "theatre": "연극 공연",
    "concert": "콘서트 공연", "Korean traditional music": "국악 전통음악 공연", "musical / opera": "뮤지컬 오페라",
    "film": "영화 상영", "dance": "무용 공연",
}
HERITAGE = {
    "baeknyeon": ("Baeknyeon Gage (Century Store)", "백년가게",
                  "Ministry of SMEs and Startups / SEMAS designation for long-running small businesses"),
}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def short_hash(s: str, n: int = 8) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:n]


# --- Hangul romanization (Revised Romanization, letter by letter, no sound-change rules) ---
_INI = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
_MED = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi",
        "yu", "eu", "ui", "i"]
_FIN = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t",
        "ng", "t", "t", "k", "t", "p", "t"]


def romanize(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            i, rem = divmod(code, 588)
            m, f = divmod(rem, 28)
            out.append(_INI[i] + _MED[m] + _FIN[f])
        else:
            out.append(ch)
    s = "".join(out)
    s = re.sub(r"\s+", " ", s).strip()
    return " ".join(w[:1].upper() + w[1:] for w in s.split(" "))


def source_policy(url: str) -> tuple[str, int]:
    """(kind of record, days after which a fact from it should be re-checked)."""
    if "data.seoul.go.kr" in url:
        return "event listing", 14          # schedules change; re-check every two weeks
    if "localdata.go.kr" in url or "15045016" in url:
        return "licence record", 365        # licence dates do not change; closures show up yearly
    if "15132695" in url:
        return "designation list", 365
    if "data.go.kr" in url:
        return "tourism database", 180
    return "official web page", 180
