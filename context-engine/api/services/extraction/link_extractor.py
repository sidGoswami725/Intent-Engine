"""
api/services/extraction/link_extractor.py

Turns a pasted URL into clean, model-ready content using a STRUCTURED-DATA
LADDER rather than scraping the whole page and hoping:

    1. JSON-LD  (Recipe / Product / VideoObject)  → clean, labelled data   [HIGH]
    2. og: / meta tags  (title, description, keywords)                     [MEDIUM]
    3. cleaned main-content text (<article>/<main>)                        [LOW]
    4. nothing usable  → raise ValueError → caller returns a graceful 422  [DECLINE]

The site author publishes JSON-LD specifically so machines (Google) can read
exactly what a page is.  Reading that contract is far more reliable than
guessing item names out of noisy page text — so the lanes we support best
(recipe / product / video) are exactly the ones with the strongest coverage.

content_type returned by scrape_url is one of:
    "recipe" | "product" | "youtube" | "metadata" | "article"
which build_link_prompt uses to tailor instructions and confidence guidance.
"""

import json
import re
from urllib.parse import parse_qs, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from api.utils.constants import PROMPTS_DIR, SYSTEM_PROMPT_FILE
from api.utils.logger import get_logger

log = get_logger(__name__)

_SYSTEM_PROMPT: str = (PROMPTS_DIR / SYSTEM_PROMPT_FILE).read_text(encoding="utf-8").strip()

MAX_BODY_CHARS = 3_000          # cleaned body fed to the LLM (tight → less noise)
MAX_TRANSCRIPT_CHARS = 6_000    # youtube transcript enrichment cap
FETCH_TIMEOUT = 12.0

_INTENT_LABELS = (
    "recipe, groceries, party, birthday, dinner, fitness, camping, outdoor, "
    "gardening, travel, electronics, diy, home_repair, beauty, gifting, "
    "home_decor, entertainment, kitchen, gaming, office, unknown"
)


# ===========================================================================
# YouTube
# ===========================================================================

def _extract_youtube_id(url: str) -> str | None:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if "youtube.com" in host:
        return parse_qs(parsed.query).get("v", [None])[0]
    if "youtu.be" in host:
        return parsed.path.lstrip("/").split("/")[0] or None
    return None


def _fetch_youtube_transcript(video_id: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi

    ytt_api = YouTubeTranscriptApi()
    transcript = ytt_api.fetch(video_id)
    return " ".join(entry.text for entry in transcript)


def _fetch_html(url: str, *, browser_ua: bool = False) -> str:
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        if browser_ua
        else "Mozilla/5.0 (compatible; IntentEngine/1.0)"
    )
    with httpx.Client(timeout=FETCH_TIMEOUT, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"})
        resp.raise_for_status()
        return resp.text


def _scrape_youtube(url: str, video_id: str) -> tuple[str, str]:
    """Metadata-FIRST for videos (clean, author-written), transcript as enrichment."""
    meta_block = ""
    try:
        soup = BeautifulSoup(_fetch_html(url, browser_ua=True), "html.parser")
        meta = _extract_meta(soup)
        meta_block = _format_meta_block(meta)
    except Exception as exc:  # noqa: BLE001
        log.warning("youtube_metadata_failed", video_id=video_id, error=str(exc))

    transcript = ""
    try:
        transcript = _fetch_youtube_transcript(video_id)[:MAX_TRANSCRIPT_CHARS]
    except Exception as exc:  # noqa: BLE001
        log.warning("youtube_transcript_unavailable", video_id=video_id, error=str(exc))

    parts = []
    if meta_block:
        parts.append(meta_block)
    if transcript:
        parts.append("---\nVideo transcript (may contain sponsor/intro filler):\n" + transcript)

    content = "\n".join(parts).strip()
    if len(content) < 20:
        raise ValueError(
            "This video has no readable title/description and its transcript is "
            "unavailable (captions may be disabled)."
        )
    return content, "youtube"


# ===========================================================================
# JSON-LD  (tier 1 — the contract)
# ===========================================================================

def _parse_jsonld(soup: BeautifulSoup) -> list[dict]:
    """Return every JSON-LD object on the page, flattening @graph wrappers."""
    items: list[dict] = []
    for script in soup.find_all("script", {"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for c in candidates:
            if not isinstance(c, dict):
                continue
            if "@graph" in c and isinstance(c["@graph"], list):
                items.extend(g for g in c["@graph"] if isinstance(g, dict))
            else:
                items.append(c)
    return items


def _type_matches(item: dict, type_name: str) -> bool:
    t = item.get("@type", "")
    if isinstance(t, list):
        return any(type_name.lower() == str(x).lower() for x in t)
    return str(t).lower() == type_name.lower()


def _first_of_type(items: list[dict], type_name: str) -> dict | None:
    for item in items:
        if _type_matches(item, type_name):
            return item
    return None


def _extract_recipe(item: dict) -> str | None:
    name = item.get("name")
    ingredients = item.get("recipeIngredient") or item.get("ingredients")
    if not ingredients or not isinstance(ingredients, list):
        return None
    ingredients = [str(i).strip() for i in ingredients if str(i).strip()]
    if not ingredients:
        return None

    lines = []
    if name:
        lines.append(f"Recipe: {name}")
    servings = item.get("recipeYield")
    if servings:
        if isinstance(servings, list):
            servings = servings[0]
        lines.append(f"Servings: {servings}")
    lines.append("Ingredients (authoritative list from the recipe):")
    lines.extend(f"  - {ing}" for ing in ingredients[:30])
    return "\n".join(lines)


def _extract_product(item: dict) -> str | None:
    name = item.get("name")
    if not name:
        return None
    lines = [f"Product: {name}"]

    brand = item.get("brand")
    if isinstance(brand, dict):
        brand = brand.get("name")
    if brand:
        lines.append(f"Brand: {brand}")

    category = item.get("category")
    if category:
        lines.append(f"Category: {category}")

    desc = item.get("description")
    if desc:
        lines.append(f"Description: {str(desc)[:300]}")

    offers = item.get("offers")
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if isinstance(offers, dict) and offers.get("price"):
        lines.append(f"Price: {offers.get('priceCurrency', '')} {offers['price']}".strip())

    return "\n".join(lines)


def _extract_video_jsonld(item: dict) -> str | None:
    name = item.get("name")
    desc = item.get("description")
    if not name and not desc:
        return None
    lines = []
    if name:
        lines.append(f"Video Title: {name}")
    if desc:
        lines.append(f"Video Description: {str(desc)[:400]}")
    kws = item.get("keywords")
    if kws:
        if isinstance(kws, list):
            kws = ", ".join(str(k) for k in kws)
        lines.append(f"Keywords: {kws}")
    return "\n".join(lines)


# ===========================================================================
# Metadata  (tier 2 — og: / meta tags)
# ===========================================================================

def _extract_meta(soup: BeautifulSoup) -> dict[str, str]:
    meta: dict[str, str] = {}

    og_title = soup.find("meta", {"property": "og:title"})
    if og_title and og_title.get("content"):
        meta["title"] = og_title["content"].strip()
    elif soup.title and soup.title.get_text(strip=True):
        meta["title"] = soup.title.get_text(strip=True)

    for attr, key in (
        ({"property": "og:description"}, "description"),
        ({"name": "description"}, "description"),
        ({"name": "keywords"}, "keywords"),
    ):
        if key in meta:
            continue
        tag = soup.find("meta", attr)
        if tag and tag.get("content"):
            meta[key] = tag["content"].strip()[:300]

    return meta


def _format_meta_block(meta: dict[str, str]) -> str:
    lines = []
    if meta.get("title"):
        lines.append(f"Page Title: {meta['title']}")
    if meta.get("description"):
        lines.append(f"Description: {meta['description']}")
    if meta.get("keywords"):
        lines.append(f"Keywords: {meta['keywords']}")
    return "\n".join(lines)


def _meta_is_useful(meta: dict[str, str]) -> bool:
    """Useful if we have a title plus some description/keywords to extract from."""
    text = f"{meta.get('description', '')} {meta.get('keywords', '')}".strip()
    return bool(meta.get("title")) and len(text) >= 20


# ===========================================================================
# Main-content text  (tier 3 — cleaned <article>/<main>)
# ===========================================================================

def _extract_main_text(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "noscript", "iframe", "svg",
                     "nav", "footer", "header", "aside", "form",
                     "button", "input", "select"]):
        tag.decompose()

    container: Tag | None = soup.find("article") or soup.find("main")  # type: ignore[assignment]
    if container is None:
        container = soup.find(attrs={"role": "main"})  # type: ignore[assignment]
    root = container if container is not None else soup

    chunks: list[str] = []
    seen: set[str] = set()
    for el in root.find_all(["p", "li", "h1", "h2", "h3", "h4", "td"]):
        text = el.get_text(separator=" ", strip=True)
        if len(text) < 25 or text in seen:
            continue
        seen.add(text)
        chunks.append(text)

    return "\n".join(chunks)


# ===========================================================================
# Public: scrape_url — runs the ladder
# ===========================================================================

def scrape_url(url: str) -> tuple[str, str]:
    """
    Scrape a URL into (content, content_type) via the structured-data ladder.

    Raises:
        ValueError: when no usable content can be extracted (graceful decline).
    """
    video_id = _extract_youtube_id(url)
    if video_id:
        log.info("scraping_youtube", video_id=video_id)
        return _scrape_youtube(url, video_id)

    log.info("scraping_page", url=url)
    try:
        html = _fetch_html(url, browser_ua=True)
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not fetch the page: {exc}") from exc

    soup = BeautifulSoup(html, "html.parser")
    jsonld = _parse_jsonld(soup)

    # --- Tier 1: JSON-LD ----------------------------------------------------
    recipe = _first_of_type(jsonld, "Recipe")
    if recipe is not None:
        block = _extract_recipe(recipe)
        if block:
            log.info("ladder_tier", url=url, tier="jsonld_recipe")
            return block, "recipe"

    product = _first_of_type(jsonld, "Product")
    if product is not None:
        block = _extract_product(product)
        if block:
            log.info("ladder_tier", url=url, tier="jsonld_product")
            return block, "product"

    video = _first_of_type(jsonld, "VideoObject")
    if video is not None:
        block = _extract_video_jsonld(video)
        if block:
            log.info("ladder_tier", url=url, tier="jsonld_video")
            return block, "metadata"

    # --- Tier 2: og: / meta tags -------------------------------------------
    meta = _extract_meta(soup)
    meta_block = _format_meta_block(meta)
    body = _extract_main_text(soup)[:MAX_BODY_CHARS]

    if _meta_is_useful(meta):
        log.info("ladder_tier", url=url, tier="metadata")
        content = meta_block
        if body:
            content += "\n---\nPage content:\n" + body
        return content, "metadata"

    # --- Tier 3: cleaned main-content text ---------------------------------
    if len(body.strip()) >= 200:
        log.info("ladder_tier", url=url, tier="article")
        content = (meta_block + "\n---\n" if meta_block else "") + "Page content:\n" + body
        return content, "article"

    # --- Tier 4: decline ----------------------------------------------------
    raise ValueError(
        "Couldn't read enough from this page. This works best with recipe, "
        "product, and video links — try one of those."
    )


# ===========================================================================
# Public: build_link_prompt — tailored per lane + confidence guidance
# ===========================================================================

_LANE_GUIDANCE: dict[str, str] = {
    "recipe": (
        "This is a RECIPE. The ingredient list above is authoritative. "
        "Set intent=\"recipe\". For entities, use the listed ingredients — strip "
        "quantities/units (e.g. \"2 tbsp butter\" -> \"butter\"). Do NOT add items "
        "that are not in the ingredient list. If a servings count is shown, set "
        "people_count to it. confidence: 0.9-0.99."
    ),
    "product": (
        "This is a PRODUCT page. Pick the intent that best fits the product's "
        "category. For entities, list the product itself AND complementary items a "
        "buyer would naturally need with it (e.g. a camera -> lens, memory card, "
        "bag, tripod). Extract 4-8 entities. confidence: 0.85-0.97."
    ),
    "youtube": (
        "This is a VIDEO. Lead with the title/description/keywords — these are the "
        "reliable signal. The transcript may contain sponsor reads, intros, and "
        "\"like & subscribe\" filler: IGNORE those and only extract items central "
        "to the video's actual topic. Extract 3-8 entities. confidence: 0.7-0.9."
    ),
    "metadata": (
        "Only the page's title/description/keywords are reliable here. Extract the "
        "main subject and the items it clearly implies. Ignore anything from "
        "\"related\", \"recommended\", \"popular\", or comment sections. "
        "Extract 3-6 entities. confidence: 0.6-0.8."
    ),
    "article": (
        "Extract entities ONLY from the page's main subject. IGNORE items from "
        "\"related\", \"recommended\", \"you may also like\", \"popular\", and "
        "comment sections. If the page is not really about shopping, return "
        "intent=\"unknown\" with []. Extract up to 8 entities. confidence: 0.5-0.75."
    ),
}

_SOURCE_DESC: dict[str, str] = {
    "recipe":   "recipe page",
    "product":  "product page",
    "youtube":  "YouTube video",
    "metadata": "web page",
    "article":  "web article",
}


def build_link_prompt(url: str, content: str, content_type: str) -> str:
    """Build the full LLM prompt, tailored to the detected lane."""
    source_desc = _SOURCE_DESC.get(content_type, "web page")
    lane_guidance = _LANE_GUIDANCE.get(content_type, _LANE_GUIDANCE["article"])

    user_prompt = (
        f"Extract shopping intent from this {source_desc}.\n\n"
        f"Source URL: {url}\n\n"
        f"Extracted content:\n{content}\n\n"
        f"Guidance for this page type:\n{lane_guidance}\n\n"
        f"Instructions:\n"
        f"1. source: must be \"browser\".\n"
        f"2. intent: pick ONE lowercase label from: {_INTENT_LABELS}. "
        f"Use \"unknown\" only if the page has no shopping relevance.\n"
        f"3. entities: specific, buyable item names. Be specific "
        f"(\"trail running shoes\", not \"shoes\"). Use [] only if nothing applies.\n"
        f"4. event_type: null (always null for links).\n"
        f"5. people_count: integer if servings/people are given, else null.\n"
        f"6. confidence: follow the range in the guidance above.\n\n"
        f"Return ONLY the JSON object. No markdown, no backticks, no explanation."
    )
    return f"{_SYSTEM_PROMPT}\n\n{user_prompt}"
