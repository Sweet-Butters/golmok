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

AS_OF = "2026-12-11"                           # the demo date (default for the $date query parameter)
SNAPSHOT_DATE = "2026-11-04"                   # when the Seoul Open Data event listing was retrieved
EXTEND_MAX_METERS = 1200                       # extend_course: an event must be this close to a course stop
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBED_DIMS = 384
NEAR_MAX_METERS = 1000                         # NEAR edges up to ~15 min on foot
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
OUT_OF_COVERAGE_AREAS = {"chuncheon", "nami"}  # outside Seoul: kept in data/source, left out of the graph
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


def venue_key(e: dict) -> str:
    """Rooms of one building share a coordinate in the event listing; group them into one Venue."""
    if e.get("lat") is None:
        return "v_" + short_hash(e["venueKo"] + "|" + e["districtKo"])
    return "v_" + short_hash(f"{e['lat']:.5f},{e['lon']:.5f}|{e['districtKo']}")


# --- Schedule text -> latest listed time per weekday (derived by Golmok; the raw text stays on the Event) ---
_DAYS = "월화수목금토일"
_DAY_TOKEN = re.compile(
    r"평일|주말|매일|연중무휴|상설"
    r"|(?<![가-힣0-9])([월화수목금토일])(?:요일)?\s*[-~]\s*([월화수목금토일])(?:요일)?(?![가-힣])"
    r"|(?<![가-힣0-9])([월화수목금토일])(?:요일)(?![가-힣])"
    r"|(?<![가-힣0-9])([월화수목금토일])(?![가-힣])")
_TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})")
_CLOSED = re.compile(r"휴관|휴무|공연\s*없음")
_CLAUSE_START = re.compile(r"[※|┃]|(?<!\d)\d{1,2}:\d{2}")


def _closed_days(s: str) -> tuple[set[int], str]:
    """Days named in a clause that ends in 휴관/휴무/공연 없음 (the clause starts after the last ※, | or time)."""
    closed: set[int] = set()
    keep, pos = [], 0
    for m in _CLOSED.finditer(s):
        start = pos
        for b in _CLAUSE_START.finditer(s, pos, m.start()):
            start = b.end()
        for tok in _DAY_TOKEN.finditer(s[start:m.start()]):
            closed |= _days_in(tok)
        keep.append(s[pos:start])
        pos = m.end()
    keep.append(s[pos:])
    return closed, " ".join(keep)


def _days_in(tok: re.Match) -> set[int]:
    t = tok.group(0)
    if t == "평일":
        return {0, 1, 2, 3, 4}
    if t == "주말":
        return {5, 6}
    if t in ("매일", "연중무휴", "상설"):
        return set(range(7))
    if tok.group(1):
        a, b = _DAYS.index(tok.group(1)), _DAYS.index(tok.group(2))
        return {d % 7 for d in range(a, b + 1 if b >= a else b + 8)}
    return {_DAYS.index(tok.group(3) or tok.group(4))}


def parse_schedule(text: str | None) -> tuple[str, bool]:
    """Return (latestTimeByDay, parsed).

    latestTimeByDay is seven comma-separated values, Monday..Sunday: the latest time the schedule lists for
    that weekday ("HH:MM"), "?" when the day is listed without a time, or "-" when the day is not listed or is
    a closing day. parsed is False when the text names neither days nor times (e.g. "varies by programme");
    then every day is "?".
    """
    s = re.sub(r"평일\s*\(([^)]*)\)", r"\1", text or "")
    closed, s = _closed_days(s)
    groups: list[list] = []                      # [days, times]
    for m in re.finditer(_DAY_TOKEN.pattern + r"|" + _TIME.pattern, s):
        if m.group(0)[:1].isdigit():
            hh, mm = m.group(m.lastindex - 1), m.group(m.lastindex)
            if not groups:
                groups.append([set(), []])
            groups[-1][1].append(f"{int(hh):02d}:{mm}")
        else:
            days = _days_in(_DAY_TOKEN.match(m.group(0)) or m)
            if not groups or groups[-1][1]:
                if groups and not groups[-1][0]:  # "10:00~17:00, 매일": times first, then the days they apply to
                    groups[-1][0] |= days
                    continue
                groups.append([set(), []])
            groups[-1][0] |= days
    if not groups:
        return ",".join(["?"] * 7), False
    if all(not d for d, _ in groups):           # times only: every day
        groups = [[set(range(7)), [t for _, ts in groups for t in ts]]]
    slots = ["-"] * 7
    for days, times in groups:
        for d in days or set(range(7)):
            if d in closed:
                continue
            best = max(times) if times else "?"
            if slots[d] in ("-", "?") or (best != "?" and best > slots[d]):
                slots[d] = best if slots[d] == "-" or best != "?" else slots[d]
    return ",".join(slots), True


def source_policy(url: str) -> tuple[str, int]:
    """(kind of record, days after which a fact from it should be re-checked)."""
    if "data.seoul.go.kr" in url:
        return "event listing", 14          # schedules change; re-check every two weeks
    if "localdata.go.kr" in url or "15045016" in url:
        return "licence record", 365        # licence dates do not change; closures show up yearly
    if "golmok/blob" in url:
        return "author curation", 365       # the author's own walking-course stop order
    if "15132695" in url:
        return "designation list", 365
    if "data.go.kr" in url:
        return "tourism database", 180
    return "official web page", 180
