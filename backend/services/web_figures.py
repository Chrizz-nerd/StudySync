"""Step 2 visual fallback: search open-licensed Wikimedia Commons diagrams when a slide has no figure."""
import hashlib
import html
import io
import json
import logging
from pathlib import Path
import re
from urllib.parse import urlparse

import httpx
import numpy as np
from PIL import Image

import config
from services.slide_figures import Figure

log = logging.getLogger(__name__)

API_URL = "https://commons.wikimedia.org/w/api.php"
ALLOWED_IMAGE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org", "commons.wikimedia.org"}
USER_AGENT = "StudySync/1.0 (https://github.com/studysync; educational-notes) python-httpx"
MAX_IMAGE_BYTES = 5 * 1024 * 1024

ALLOWED_MIMES = {"image/svg+xml", "image/png", "image/jpeg", "image/webp"}
OPEN_LICENSE_RE = re.compile(
    r"\b(cc0|public\s+domain|pd[-\s]|cc[-\s]?by(?:[-\s]?sa)?(?:\s*\d\.\d)?|gfdl)\b",
    re.IGNORECASE,
)
RESTRICTED_LICENSE_RE = re.compile(
    r"\b(nc|nd|non-?commercial|no-?deriv|fair\s+use|copyrighted|all\s+rights\s+reserved|restricted)\b",
    re.IGNORECASE,
)

SKIP_TITLE_RE = re.compile(
    r"\b(typography|fonts?\s+used|colors?\s+used|template|usage\s+guidelines|agenda|"
    r"table\s+of\s+contents|roadmap|overview|conclusion|drawing\s+conclusions|"
    r"thank\s+you|closure|attribution|references|bibliography|credits|q\s*&\s*a|"
    r"important\s+instructions|summary\s+slide)\b",
    re.IGNORECASE,
)

JUNK_NAME_RE = re.compile(
    r"\b(logo|icon|flag|coat[\s_-]of[\s_-]arms|emblem|seal[\s_-]of|stamp|coin|medal|"
    r"signature|autograph|book[\s_-]cover|title[\s_-]page|frontispiece|portrait|"
    r"bust[\s_-]of|statue[\s_-]of|grave|tomb|screenshot|wikibooks|commons-logo|"
    r"ambox|question[\s_-]book|nuvola|crystal[\s_-]clear|stub|banner|button|"
    r"disambig|folder|pictogram|emoticon|smiley|award|trophy|plaque|poster|"
    r"album[\s_-]cover|movie[\s_-]poster|dvd|vinyl|magazine|newspaper|cartoon|"
    r"meme|selfie|headshot|building|exterior|interior|street|museum|sewer|"
    r"wastewater|sanitation|latrine|toilet|manhole|plumbing|birdhouse|"
    r"bmw|tesla|sedan|hatchback|minivan|suv|automobil)\b",
    re.IGNORECASE,
)

NON_EN_TAG_RE = re.compile(
    r"(?:^|[_\-\s(])(de|fr|es|it|pt|ru|zh|ja|ko|ar|hi|nl|pl|sv|tr|uk|cs|vi|he|fa|el|ro|hu|fi|da|no|bg|sr|hr|ca|eu|gl|th|id|ms)(?:[_\-\s.)]|$)",
    re.IGNORECASE,
)

# Words common in non-English European diagram filenames when no language suffix is present.
NON_EN_WORD_RE = re.compile(
    r"\b(ebbe|flut|gezeiten|auswirkung|gravite|terrestre|verificacion|parabole|schema|kraft|masse|feld)\b",
    re.IGNORECASE,
)

EDU_BONUS_RE = re.compile(
    r"\b(diagram|schematic|illustration|vector|chart|graph|physics|astronomy|"
    r"orbit|gravity|gravitational|tidal|tide|satellite|gps|spacetime|field|"
    r"force|charge|dipole|electric|magnetic|wave|atom|molecule|cell|circuit|"
    r"nasa|esa|mechanics|newton|einstein|solar\s+system|earth|moon|black\s+hole)\b",
    re.IGNORECASE,
)

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "about", "action", "all", "allows",
    "always", "attracts", "attractive", "basic", "be", "between", "by", "can",
    "causes", "changes", "common", "concept", "concepts", "core", "day",
    "define", "defining", "depends", "different", "drawing", "due", "each",
    "everyday", "example", "examples", "explain", "explained", "explaining",
    "explore", "exploring", "fact", "facts", "features", "for", "from",
    "future", "general", "global", "great", "helps", "history", "how", "human",
    "idea", "ideas", "identifying", "important", "in", "insights", "interesting",
    "into", "intro", "introduction", "invisible", "is", "it", "its", "keeps",
    "key", "large", "lesson", "life", "link", "main", "makes", "modern", "more",
    "moving", "natural", "nature", "objects", "of", "on", "or", "our",
    "overview", "part", "parts", "permitted", "points", "presentation",
    "principle", "properties", "pulls", "real", "relies", "reviewing", "role",
    "science", "shows", "simple", "slide", "slightly", "small", "special",
    "strong", "structuring", "study", "summary", "synthesize", "system",
    "systems", "tech", "technology", "test", "that", "the", "their", "this", "to",
    "topic", "types", "understanding", "unique", "use", "used", "using",
    "vanishing", "variable", "variations", "varies", "very", "weak", "what",
    "when", "where", "why", "with", "work", "works", "world",
}

TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(text: str) -> str:
    if not isinstance(text, str):
        return ""
    plain = html.unescape(TAG_RE.sub(" ", text))
    return re.sub(r"\s+", " ", plain).strip()


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zA-Z]{3,}", text.lower()) if w not in STOP_WORDS]


def _stem(word: str) -> str:
    for suffix in ("ational", "tional", "ities", "iness", "ings", "ment", "tion", "sion", "ing", "ies", "es", "ed", "al", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def should_search(lesson) -> bool:
    """Skip non-educational meta/template/roadmap/conclusion slides."""
    title = (getattr(lesson, "title", "") or "").strip()
    if not title or SKIP_TITLE_RE.search(title):
        return False
    visual_query = (getattr(lesson, "visual_query", "") or "").strip().lower()
    if visual_query == "none":
        return False
    definition = (getattr(lesson, "definition", "") or "").strip()
    if SKIP_TITLE_RE.search(definition[:120]):
        return False
    return bool(_words(title))


def build_queries(lesson) -> list[str]:
    """Build 1-3 concise Wikimedia Commons search queries directly from the lesson."""
    explicit = (getattr(lesson, "visual_query", "") or "").strip()
    if explicit and explicit.lower() != "none":
        q = re.sub(r"\s+", " ", explicit)[:90]
        return [q]

    title = (getattr(lesson, "title", "") or "").strip()
    title_words = _words(title)
    if not title_words:
        return []

    # Pull concrete domain nouns from step headings first (concise subtopics like
    # "Microgravity", "Ocean Tides", "Satellite", "GPS"), then key points.
    extra = []
    seen = {_stem(w) for w in title_words}
    sources = [getattr(step, "heading", "") for step in (getattr(lesson, "steps", None) or [])[:5]]
    sources.extend(list(getattr(lesson, "key_points", None) or []))
    for text in sources:
        for w in _words(text):
            st = _stem(w)
            if st not in seen and len(w) >= 3:
                seen.add(st)
                extra.append(w)
            if len(extra) >= 4:
                break
        if len(extra) >= 4:
            break

    queries = []
    if len(title_words) >= 2:
        queries.append(" ".join(title_words[:3]))
        if len(title_words) >= 3:
            queries.append(" ".join(title_words[:2]))
        if extra:
            queries.append(" ".join(title_words[:2] + [extra[0]]))
    else:
        if len(extra) >= 2:
            queries.append(" ".join([title_words[0], extra[0], extra[1]]))
        if extra:
            queries.append(" ".join([title_words[0], extra[0]]))
        if len(extra) >= 3:
            queries.append(" ".join([title_words[0], extra[1], extra[2]]))
        queries.append(f"{title_words[0]} physics")

    deduped = []
    for q in queries:
        ql = q.lower()
        if ql not in {d.lower() for d in deduped}:
            deduped.append(q)
    return deduped[:3]


def _is_open_license(extmeta: dict) -> tuple[bool, str]:
    short = _clean_html((extmeta.get("LicenseShortName") or {}).get("value", ""))
    name = _clean_html((extmeta.get("License") or {}).get("value", ""))
    combined = f"{short} {name}".strip()
    if not combined or RESTRICTED_LICENSE_RE.search(combined):
        return False, ""
    if not OPEN_LICENSE_RE.search(combined):
        return False, ""
    return True, short or name


def _format_credit(extmeta: dict, license_label: str) -> str:
    artist = _clean_html((extmeta.get("Artist") or {}).get("value", ""))
    # Strip boilerplate prefixes like "User:" or URLs.
    artist = re.sub(r"https?://\S+", "", artist).strip(" :-|,;")
    if len(artist) > 26:
        artist = artist[:25].rstrip() + "…"
    lic = license_label[:22]
    if artist and artist.lower() not in {"unknown", "anonymous"}:
        return f"Wikimedia Commons · {artist} ({lic})"
    return f"Wikimedia Commons ({lic})"


def _score_candidate(page: dict, topic_stems: set[str], primary_stems: set[str], used_titles: set[str]):
    title = page.get("title") or ""
    if not title or title in used_titles:
        return None
    infos = page.get("imageinfo") or []
    if not infos:
        return None
    info = infos[0]
    mime = (info.get("mime") or "").lower()
    if mime not in ALLOWED_MIMES:
        return None

    thumb_url = info.get("thumburl") or info.get("url") or ""
    parsed = urlparse(thumb_url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_IMAGE_HOSTS:
        return None

    tw = int(info.get("thumbwidth") or info.get("width") or 0)
    th = int(info.get("thumbheight") or info.get("height") or 0)
    if tw < 320 or th < 200:
        return None
    ratio = tw / max(th, 1)
    if ratio < 0.55 or ratio > 2.6:
        return None

    extmeta = info.get("extmetadata") or {}
    ok_license, license_label = _is_open_license(extmeta)
    if not ok_license:
        return None

    file_stem = title.removeprefix("File:")
    if not file_stem.isascii():
        return None
    desc = _clean_html((extmeta.get("ImageDescription") or {}).get("value", ""))
    obj_name = _clean_html((extmeta.get("ObjectName") or {}).get("value", ""))
    cats = _clean_html((extmeta.get("Categories") or {}).get("value", ""))

    if JUNK_NAME_RE.search(file_stem) or JUNK_NAME_RE.search(obj_name):
        return None
    if JUNK_NAME_RE.search(desc[:200]):
        return None
    if NON_EN_WORD_RE.search(file_stem):
        return None

    # Require peer-reviewed usage on at least one Wikimedia/Wikipedia page (eliminates unreviewed crank uploads).
    usage = page.get("globalusage") or []
    article_usage = [
        g for g in usage
        if ":" not in (g.get("title") or "")  # main-namespace articles, not Talk:/User: pages
    ]
    en_articles = [g for g in article_usage if g.get("wiki") == "en.wikipedia.org"]
    if not article_usage:
        return None

    title_tokens = {_stem(w) for w in _words(f"{file_stem} {obj_name}")}
    meta_tokens = {_stem(w) for w in _words(f"{desc[:350]} {cats[:350]}")}
    wiki_tokens = {_stem(w) for g in en_articles[:4] for w in _words(g.get("title", ""))}
    all_tokens = title_tokens | meta_tokens | wiki_tokens

    primary_title_hits = len(primary_stems & title_tokens)
    primary_any_hits = len(primary_stems & all_tokens)
    topic_title_hits = len(topic_stems & title_tokens)
    topic_any_hits = len(topic_stems & all_tokens)

    # Require genuine topical alignment: multi-word titles must match at least 2 primary
    # stems (preventing e.g. "Electric Field Intensity" from matching "Electric Test Vehicle").
    if primary_any_hits == 0:
        return None
    if len(primary_stems) >= 2 and primary_any_hits < 2:
        return None
    if len(primary_stems) == 1 and topic_any_hits < 2 and not en_articles:
        return None

    score = 0.0
    score += primary_title_hits * 4.5
    score += (primary_any_hits - primary_title_hits) * 2.0
    score += (topic_title_hits - primary_title_hits) * 2.5
    score += max(0, topic_any_hits - primary_any_hits - (topic_title_hits - primary_title_hits)) * 1.0

    # Peer-review trust bonus for images embedded on real Wikipedia articles.
    score += min(4.0, len(article_usage) * 0.5)
    if en_articles:
        score += 3.0

    if mime == "image/svg+xml":
        score += 3.5
    elif mime == "image/png":
        score += 1.0

    edu_blob = f"{file_stem} {obj_name} {desc[:250]} {cats[:250]}"
    if EDU_BONUS_RE.search(edu_blob):
        score += 2.0
    if "diagram" in file_stem.lower() or "schematic" in file_stem.lower():
        score += 1.5

    # Prefer English or language-neutral diagrams over foreign-language labelled SVGs.
    if NON_EN_TAG_RE.search(file_stem):
        score -= 6.0
    if re.search(r"(?:^|[_\-\s(])en(?:[_\-\s.)]|$)", file_stem, re.IGNORECASE):
        score += 1.5

    # Prefer landscape/balanced figures that fit StudySync's right-hand visual slot cleanly.
    if 0.9 <= ratio <= 2.0:
        score += 1.0

    if score < 8.0:
        return None

    return {
        "score": score,
        "title": title,
        "url": thumb_url,
        "source_url": info.get("descriptionurl") or "",
        "mime": mime,
        "license": license_label,
        "credit": _format_credit(extmeta, license_label),
    }


def _normalize_image(raw_bytes: bytes) -> Image.Image | None:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as src:
            if src.width * src.height > 16_000_000:
                return None
            has_alpha = src.mode in ("RGBA", "LA") or "transparency" in src.info
            if has_alpha:
                rgba = src.convert("RGBA")
                pad = 14
                canvas = Image.new("RGB", (rgba.width + pad * 2, rgba.height + pad * 2), "#FFFFFF")
                canvas.paste(rgba, (pad, pad), rgba)
                img = canvas
            else:
                img = src.convert("RGB")
            img.thumbnail((1120, 800), Image.Resampling.LANCZOS)
            if min(img.size) < 160:
                return None
            # Reject blank or nearly flat images.
            gray = np.asarray(img.convert("L"), dtype=np.int16)
            edges = (
                np.count_nonzero(np.abs(np.diff(gray, axis=0)) > 24)
                + np.count_nonzero(np.abs(np.diff(gray, axis=1)) > 24)
            )
            if edges < max(120, gray.size * 0.002):
                return None
            return img
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _cache_key(lesson) -> str:
    payload = {
        "title": getattr(lesson, "title", ""),
        "visual_query": getattr(lesson, "visual_query", ""),
        "key_points": list(getattr(lesson, "key_points", None) or [])[:3],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def load_cached(job: Path, index: int, lesson, used_titles: set[str] | None = None) -> Figure | None:
    """Return cached Wikimedia figure if present and matching the lesson key."""
    folder = job / "figures"
    meta_path = folder / f"web_{index:02}.json"
    img_path = folder / f"web_{index:02}.png"
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_bytes())
    except (OSError, ValueError):
        return None
    if meta.get("key") != _cache_key(lesson):
        return None
    if meta.get("status") == "none":
        return None
    if img_path.is_file() and isinstance(meta.get("credit"), str):
        if used_titles is not None and isinstance(meta.get("title"), str):
            used_titles.add(meta["title"])
        return Figure(img_path, meta["credit"], (), index, "wikimedia")
    return None


def _has_fresh_cache(job: Path, index: int, lesson) -> bool:
    meta_path = job / "figures" / f"web_{index:02}.json"
    if not meta_path.is_file():
        return False
    try:
        meta = json.loads(meta_path.read_bytes())
    except (OSError, ValueError):
        return False
    if meta.get("key") != _cache_key(lesson):
        return False
    if meta.get("status") == "none":
        return True
    return (job / "figures" / f"web_{index:02}.png").is_file()


async def _search_commons(client: httpx.AsyncClient, query: str) -> list[dict]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:bitmap|drawing",
        "gsrlimit": "10",
        "prop": "imageinfo|globalusage",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "960",
        "gulimit": "120",
        "format": "json",
        "formatversion": "2",
    }
    resp = await client.get(API_URL, params=params)
    if resp.status_code != 200:
        return []
    data = resp.json()
    return (data.get("query") or {}).get("pages") or []


async def _download_image(client: httpx.AsyncClient, url: str) -> bytes | None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_IMAGE_HOSTS:
        return None
    resp = await client.get(url)
    if resp.status_code != 200 or len(resp.content) > MAX_IMAGE_BYTES:
        return None
    return resp.content


async def find_figure(
    job: Path,
    index: int,
    lesson,
    *,
    client: httpx.AsyncClient | None = None,
    used_titles: set[str] | None = None,
) -> Figure | None:
    """Find and cache one open-licensed Wikimedia Commons diagram for a slide without a figure."""
    if not getattr(config, "WEB_FIGURES", True):
        return None
    if not should_search(lesson):
        return None
    if _has_fresh_cache(job, index, lesson):
        return load_cached(job, index, lesson, used_titles=used_titles)

    queries = build_queries(lesson)
    if not queries:
        return None

    primary_stems = {_stem(w) for w in _words(getattr(lesson, "title", ""))}
    explicit = (getattr(lesson, "visual_query", "") or "").strip()
    if explicit and explicit.lower() != "none":
        primary_stems |= {_stem(w) for w in _words(explicit)}
    topic_stems = set(primary_stems)
    for kp in (getattr(lesson, "key_points", None) or [])[:3]:
        topic_stems |= {_stem(w) for w in _words(kp)}
    for step in (getattr(lesson, "steps", None) or [])[:2]:
        topic_stems |= {_stem(w) for w in _words(getattr(step, "heading", ""))}

    used = used_titles if used_titles is not None else set()
    folder = job / "figures"
    folder.mkdir(exist_ok=True)
    meta_path = folder / f"web_{index:02}.json"
    img_path = folder / f"web_{index:02}.png"
    key = _cache_key(lesson)

    async def _run(active: httpx.AsyncClient) -> Figure | None:
        best = None
        seen_pages = set()
        for query in queries:
            try:
                pages = await _search_commons(active, query)
            except (httpx.HTTPError, ValueError):
                log.warning("Wikimedia search unavailable for slide %d", index)
                return None
            for page in pages:
                ptitle = page.get("title") or ""
                if ptitle in seen_pages:
                    continue
                seen_pages.add(ptitle)
                cand = _score_candidate(page, topic_stems, primary_stems, used)
                if cand and (best is None or cand["score"] > best["score"]):
                    best = cand
            if best and best["score"] >= 16.0:
                break

        if not best:
            meta_path.write_text(
                json.dumps({"key": key, "status": "none", "queries": queries}),
                encoding="utf-8",
            )
            return None

        try:
            raw_bytes = await _download_image(active, best["url"])
        except httpx.HTTPError:
            log.warning("Wikimedia download unavailable for slide %d", index)
            return None
        if not raw_bytes:
            return None

        img = _normalize_image(raw_bytes)
        if img is None:
            meta_path.write_text(
                json.dumps({"key": key, "status": "none", "queries": queries}),
                encoding="utf-8",
            )
            return None

        tmp_img = img_path.with_suffix(".tmp.png")
        img.save(tmp_img, "PNG", compress_level=2)
        tmp_img.replace(img_path)
        used.add(best["title"])
        meta = {
            "key": key,
            "status": "ok",
            "title": best["title"],
            "credit": best["credit"],
            "license": best["license"],
            "source_url": best["source_url"],
            "score": round(best["score"], 2),
        }
        tmp_meta = meta_path.with_suffix(".tmp")
        tmp_meta.write_text(json.dumps(meta), encoding="utf-8")
        tmp_meta.replace(meta_path)
        return Figure(img_path, best["credit"], (), index, "wikimedia")

    if client is not None:
        return await _run(client)
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(12.0, connect=6.0),
        follow_redirects=False,
    ) as own_client:
        return await _run(own_client)
