"""backend/scripts/scrape_catalog.py

Scrapes Amazon product pages for all ASINs in generated/selected_products.csv
and produces the final catalog artifacts.

ARCHITECTURE
------------
- ThreadPoolExecutor with N_WORKERS concurrent threads
- Each thread owns one persistent Playwright browser context + page
- Browser instances are reused across all products in a worker (not per-product)
- wait_until="domcontentloaded" throughout (NOT networkidle)
- Exponential back-off retry per URL (max MAX_RETRIES attempts)
- Raw HTML saved to generated/raw_scrapes/<asin>.html for debugging
- Progress reported every PROGRESS_EVERY products

OUTPUTS
-------
generated/catalog.json          — final catalog (list of Product dicts)
generated/catalog_stats.json    — summary statistics
generated/failed_urls.csv       — ASINs that failed after all retries
reports/final_catalog_report.md — human-readable report

RUN FROM PROJECT ROOT
---------------------
    python backend/scripts/scrape_catalog.py [--workers N] [--dry-run] [--limit N]

    --workers N   Number of concurrent browser workers (default: 10)
    --dry-run     Build catalog from CSV data only (no scraping) — useful for testing
    --limit N     Only process first N products (testing)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import local as thread_local

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT           = Path(__file__).resolve().parent.parent.parent
SELECTED_CSV   = ROOT / "generated" / "selected_products.csv"
RAW_DIR        = ROOT / "generated" / "raw_scrapes"
CATALOG_JSON   = ROOT / "generated" / "catalog.json"
STATS_JSON     = ROOT / "generated" / "catalog_stats.json"
FAILED_CSV     = ROOT / "generated" / "failed_urls.csv"
REPORT_MD      = ROOT / "reports"   / "final_catalog_report.md"

# ---------------------------------------------------------------------------
# Scraper configuration
# ---------------------------------------------------------------------------
N_WORKERS       = 10
MAX_RETRIES     = 3
BASE_BACKOFF    = 2.0    # seconds; actual wait = BASE_BACKOFF ** attempt
PAGE_TIMEOUT    = 90_000  # ms — domcontentloaded
SELECTOR_WAIT   = 12_000  # ms — wait for #feature-bullets or fallback
PROGRESS_EVERY  = 50

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Safari/537.36"
)

# ---------------------------------------------------------------------------
# Delivery ETA defaults by major category (minutes)
# 1440 = 1 day standard, 2880 = 2 days, 4320 = 3 days
# ---------------------------------------------------------------------------
ETA_BY_CATEGORY: dict[str, int] = {
    "electronics":      1440,
    "office":           1440,
    "audio_video":      1440,
    "smart_home":       1440,
    "mobile_wearable":  1440,
    "gaming":           1440,
    "content_creation": 1440,
    "home_living":      2880,
    "kitchen":          1440,
    "cleaning_laundry": 1440,
    "tools_hardware":   2880,
    "automotive":       1440,
    "outdoor_sports":   2880,
    "travel_bags":      1440,
    "personal_care":    1440,
    "baby_kids":        1440,
    "pet_care":         1440,
    "crafts_hobbies":   2880,
    "toys_kids_play":   1440,
}

# ---------------------------------------------------------------------------
# Subcategories where requires/provides makes sense
# ---------------------------------------------------------------------------
REQUIRES_PROVIDES_SUBCATS = {
    "phone_charger", "car_charger", "cable_adapter", "usb_hub_dock",
    "laptop_sleeve", "laptop_bag", "monitor_arm_stand",
    "printer_scanner", "ink_toner",
    "capture_card", "audio_interface", "stream_deck",
    "battery", "extension_cord",
}

# ---------------------------------------------------------------------------
# Tag generation helpers
# ---------------------------------------------------------------------------

def generate_tags(title: str, major: str, subcat: str, brand: str) -> list[str]:
    """Generate a concise, deduplicated tag list from product metadata."""
    tags: list[str] = []

    # Category and subcategory always included
    cat_lower = major.lower().replace("_", " ")
    tags.append(cat_lower)
    tags.append(subcat.replace("_", " "))

    # Brand (first word, cleaned)
    if brand and brand.lower() not in ("unknown", ""):
        b = re.sub(r"[^a-z0-9]", "", brand.lower())
        if len(b) >= 2:
            tags.append(b)

    # Key title words (nouns/brands, ≥4 chars, not stopwords)
    _STOPWORDS = {
        "with", "for", "and", "the", "this", "that", "from", "inch",
        "pack", "set", "kit", "new", "black", "white", "gray", "grey",
        "your", "free", "best", "high", "quality", "compatible",
    }
    words = re.findall(r"[a-zA-Z]{4,}", title)
    seen: set[str] = set(tags)
    for w in words[:12]:
        wl = w.lower()
        if wl not in _STOPWORDS and wl not in seen:
            tags.append(wl)
            seen.add(wl)
            if len(tags) >= 10:
                break

    return tags[:10]


def infer_requires_provides(subcat: str, title: str) -> tuple[dict, dict]:
    """
    Return (requires, provides) dicts for subcategories where compatibility
    matters. Most products return ({}, {}).
    """
    title_l = title.lower()
    requires: dict = {}
    provides: dict = {}

    if subcat == "phone_charger" or subcat == "car_charger":
        if "usb-c" in title_l or "usb c" in title_l or "type-c" in title_l:
            provides["connector"] = "USB-C"
        elif "lightning" in title_l:
            provides["connector"] = "Lightning"
        elif "micro usb" in title_l or "micro-usb" in title_l:
            provides["connector"] = "Micro-USB"
        # wattage
        m = re.search(r"(\d+)\s*w\b", title_l)
        if m:
            provides["wattage"] = int(m.group(1))

    elif subcat == "cable_adapter":
        if "usb-c" in title_l or "usb c" in title_l:
            provides["connector"] = "USB-C"
        elif "hdmi" in title_l:
            provides["connector"] = "HDMI"
        elif "displayport" in title_l:
            provides["connector"] = "DisplayPort"

    elif subcat == "ink_toner":
        # Printer brand compatibility
        for brand_kw in ("hp", "canon", "brother", "epson", "lexmark"):
            if brand_kw in title_l:
                requires["printer_brand"] = brand_kw.upper()
                break

    elif subcat == "laptop_sleeve" or subcat == "laptop_bag":
        m = re.search(r'(\d+(?:\.\d+)?)["\s]*inch', title_l)
        if not m:
            m = re.search(r'(\d+(?:\.\d+)?)"', title_l)
        if m:
            requires["laptop_size_inch"] = float(m.group(1))

    return requires, provides


# ---------------------------------------------------------------------------
# Thread-local Playwright browser/page
# ---------------------------------------------------------------------------
_tl = thread_local()


def get_page():
    """Get or create a Playwright browser page for this thread."""
    if not hasattr(_tl, "page") or _tl.page is None:
        from playwright.sync_api import sync_playwright
        _tl.pw   = sync_playwright().start()
        _tl.browser = _tl.pw.chromium.launch(headless=True)
        _tl.ctx  = _tl.browser.new_context(user_agent=USER_AGENT)
        _tl.page = _tl.ctx.new_page()
    return _tl.page


def close_thread_browser():
    """Close the browser for this thread (called on shutdown)."""
    try:
        if hasattr(_tl, "page") and _tl.page:
            _tl.page.close()
            _tl.ctx.close()
            _tl.browser.close()
            _tl.pw.stop()
            _tl.page = None
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Scrape one product page
# ---------------------------------------------------------------------------

def scrape_asin(asin: str, url: str, save_raw: bool = True) -> dict:
    """
    Scrape one Amazon product page and return extracted fields.

    Returns dict with keys: title, description, brand_scraped, success, error
    """
    page = get_page()

    for attempt in range(MAX_RETRIES):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)

            # Primary: wait for feature bullets
            title       = ""
            description = ""
            brand_scraped = ""

            try:
                page.wait_for_selector("#feature-bullets", timeout=SELECTOR_WAIT)
            except Exception:
                # Fallback: wait for product title at minimum
                try:
                    page.wait_for_selector("#productTitle", timeout=SELECTOR_WAIT)
                except Exception:
                    pass

            # ── Title ────────────────────────────────────────────────────────
            try:
                title = (
                    page.locator("span#productTitle")
                    .first
                    .inner_text(timeout=5000)
                    .strip()
                )
            except Exception:
                pass

            # ── Feature bullets (primary description source) ─────────────────
            bullets_text = ""
            try:
                bullets_text = (
                    page.locator("#feature-bullets")
                    .inner_text(timeout=5000)
                    .strip()
                    .replace("› See more product details", "")
                    .strip()
                )
            except Exception:
                pass

            # ── Fallback: product description section ─────────────────────────
            desc_text = ""
            if not bullets_text:
                try:
                    desc_text = (
                        page.locator("#productDescription")
                        .inner_text(timeout=5000)
                        .strip()
                    )
                except Exception:
                    pass

            # ── Fallback: feature table (tech specs) ─────────────────────────
            table_text = ""
            if not bullets_text and not desc_text:
                try:
                    table_text = (
                        page.locator("#prodDetails")
                        .inner_text(timeout=3000)
                        .strip()[:400]
                    )
                except Exception:
                    pass

            description = bullets_text or desc_text or table_text

            # ── Brand (from byline or tech details) ──────────────────────────
            try:
                brand_scraped = (
                    page.locator("#bylineInfo")
                    .first
                    .inner_text(timeout=3000)
                    .strip()
                    .replace("Brand: ", "")
                    .replace("Visit the ", "")
                    .replace(" Store", "")
                    .strip()
                )
            except Exception:
                pass

            # ── Save raw HTML ─────────────────────────────────────────────────
            if save_raw:
                try:
                    RAW_DIR.mkdir(parents=True, exist_ok=True)
                    raw_path = RAW_DIR / f"{asin}.html"
                    if not raw_path.exists():  # don't re-write on retry
                        raw_path.write_text(page.content(), encoding="utf-8")
                except Exception:
                    pass

            # ── Validate ──────────────────────────────────────────────────────
            if len(title) > 10:
                return {
                    "title":         title,
                    "description":   description,
                    "brand_scraped": brand_scraped,
                    "success":       True,
                    "error":         "",
                }

            # Title too short — treat as soft failure and retry
            raise ValueError(f"Title too short ({len(title)} chars) — possible block/captcha")

        except Exception as exc:
            err = str(exc)
            if attempt < MAX_RETRIES - 1:
                wait = BASE_BACKOFF ** (attempt + 1)
                time.sleep(wait)
                # Try to recreate the page on repeated failures
                try:
                    _tl.page.close()
                    _tl.page = _tl.ctx.new_page()
                except Exception:
                    pass
            else:
                return {
                    "title":         "",
                    "description":   "",
                    "brand_scraped": "",
                    "success":       False,
                    "error":         err,
                }

    return {"title": "", "description": "", "brand_scraped": "", "success": False,
            "error": "max retries exceeded"}


# ---------------------------------------------------------------------------
# Build one catalog Product dict from a row + scrape result
# ---------------------------------------------------------------------------

def build_product(row: dict, scrape: dict) -> dict:
    """Assemble a Product-schema dict from CSV row and scrape output."""
    asin        = str(row["asin"]).strip()
    major       = str(row["major_category"]).strip()
    subcat      = str(row["subcategory"]).strip()
    cat_lower   = major.lower()
    brand_csv   = str(row.get("brand", "")).strip()

    # Title: scraped > CSV (title column)
    title = scrape.get("title", "").strip() or str(row.get("title", "")).strip()

    # Brand: scraped > CSV extracted brand
    brand_raw = scrape.get("brand_scraped", "").strip() or brand_csv
    # Clean brand: take first meaningful token
    brand = re.sub(r"[^A-Za-z0-9& '\-]", "", brand_raw).strip()[:40]

    # Description
    description = scrape.get("description", "").strip()
    if not description:
        # Fallback: synthesise from title + subcategory
        description = f"{title} — {subcat.replace('_', ' ').title()} product."

    # Price
    try:
        price = float(str(row.get("price_numeric", 0)).strip() or 0)
    except ValueError:
        price = 0.0

    # Rating
    try:
        rating = float(str(row.get("stars", 0)).strip() or 0)
        rating = round(min(5.0, max(0.0, rating)), 1)
    except ValueError:
        rating = 0.0

    # Review count
    try:
        review_count = int(float(str(row.get("reviews", 0)).strip() or 0))
    except ValueError:
        review_count = 0

    # Delivery ETA
    eta = ETA_BY_CATEGORY.get(cat_lower, 1440)

    # Tags
    tags = generate_tags(title, major, subcat, brand)

    # Requires / provides
    requires, provides = infer_requires_provides(subcat, title)

    # Attributes
    bestseller = str(row.get("isBestSeller", "")).strip().lower() == "true"
    try:
        bought = int(float(str(row.get("boughtInLastMonth", 0)).strip() or 0))
    except ValueError:
        bought = 0
    source_cat = str(row.get("category_name", "")).strip()

    attributes: dict = {
        "brand":              brand,
        "price_tier":         str(row.get("price_tier", "")).strip(),
        "bestseller":         bestseller,
        "bought_last_month":  bought,
        "source_category":    source_cat,
    }
    if bought > 0:
        attributes["bought_last_month"] = bought

    return {
        "id":               f"asin_{asin}",
        "title":            title,
        "category":         cat_lower,
        "subcategory":      subcat,
        "price":            round(price, 2),
        "rating":           rating,
        "review_count":     review_count,
        "availability":     "in_stock",
        "delivery_eta_min": eta,
        "attributes":       attributes,
        "dietary_flags":    [],
        "provides":         provides,
        "requires":         requires,
        "tags":             tags,
        "sponsored":        False,
        "image_url":        None,
        "description":      description[:1500],  # cap to avoid bloat
    }


# ---------------------------------------------------------------------------
# Build from CSV only (dry-run / fallback)
# ---------------------------------------------------------------------------

def build_product_dry(row: dict) -> dict:
    """Build a product dict using only CSV data — no scraping."""
    scrape = {
        "title":         str(row.get("title", "")).strip(),
        "description":   "",
        "brand_scraped": "",
        "success":       True,
        "error":         "",
    }
    return build_product(row, scrape)


# ---------------------------------------------------------------------------
# Worker function (runs in thread)
# ---------------------------------------------------------------------------

def process_product(
    row: dict,
    dry_run: bool,
    save_raw: bool,
) -> tuple[dict, bool, str]:
    """
    Process one product row.
    Returns (product_dict, success, error_msg).
    """
    asin = str(row["asin"]).strip()
    url  = str(row.get("productURL", "")).strip()
    if not url:
        url = f"https://www.amazon.com/dp/{asin}"

    if dry_run:
        product = build_product_dry(row)
        return product, True, ""

    scrape = scrape_asin(asin, url, save_raw=save_raw)
    product = build_product(row, scrape)
    return product, scrape["success"], scrape["error"]


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Amazon catalog")
    parser.add_argument("--workers", type=int, default=N_WORKERS)
    parser.add_argument("--dry-run", action="store_true",
                        help="Build catalog from CSV data only, no scraping")
    parser.add_argument("--limit",   type=int, default=0,
                        help="Process only first N products (0 = all)")
    parser.add_argument("--no-save-raw", action="store_true",
                        help="Skip saving raw HTML (faster, less disk)")
    args = parser.parse_args()

    print("=" * 60)
    print("scrape_catalog.py")
    print("=" * 60)
    mode = "DRY-RUN (CSV only)" if args.dry_run else f"SCRAPING ({args.workers} workers)"
    print(f"Mode   : {mode}")
    if args.limit:
        print(f"Limit  : {args.limit} products")

    # 1. Load selected products
    print(f"\n[1] Loading {SELECTED_CSV} …")
    df = pd.read_csv(SELECTED_CSV, dtype=str, low_memory=False)
    df = df.fillna("")
    rows = df.to_dict(orient="records")
    if args.limit:
        rows = rows[:args.limit]
    total = len(rows)
    print(f"    {total:,} products to process")

    # 2. Create output dirs
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)

    # 3. Process products
    print(f"\n[2] Processing products …")
    t0 = time.time()

    catalog: list[dict] = []
    failed: list[dict] = []
    n_scraped_ok = 0
    n_scraped_fail = 0

    save_raw = not args.no_save_raw

    if args.dry_run or args.workers == 1:
        # Single-threaded path
        for i, row in enumerate(rows, 1):
            product, ok, err = process_product(row, args.dry_run, save_raw)
            catalog.append(product)
            if ok:
                n_scraped_ok += 1
            else:
                n_scraped_fail += 1
                failed.append({
                    "asin":        row.get("asin", ""),
                    "url":         row.get("productURL", ""),
                    "subcategory": row.get("subcategory", ""),
                    "error":       err,
                })
            if i % PROGRESS_EVERY == 0 or i == total:
                elapsed = time.time() - t0
                rate = i / elapsed if elapsed > 0 else 0
                eta_s = (total - i) / rate if rate > 0 else 0
                print(f"    {i:>5}/{total}  ok={n_scraped_ok}  fail={n_scraped_fail}"
                      f"  {rate:.1f}/s  ETA {eta_s/60:.1f}m")
    else:
        # Multi-threaded path
        from concurrent.futures import ThreadPoolExecutor, as_completed
        futures = {}
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            for row in rows:
                f = executor.submit(process_product, row, args.dry_run, save_raw)
                futures[f] = row

            done = 0
            for future in as_completed(futures):
                row = futures[future]
                done += 1
                try:
                    product, ok, err = future.result()
                    catalog.append(product)
                    if ok:
                        n_scraped_ok += 1
                    else:
                        n_scraped_fail += 1
                        failed.append({
                            "asin":        row.get("asin", ""),
                            "url":         row.get("productURL", ""),
                            "subcategory": row.get("subcategory", ""),
                            "error":       err,
                        })
                except Exception as exc:
                    n_scraped_fail += 1
                    failed.append({
                        "asin":        row.get("asin", ""),
                        "url":         row.get("productURL", ""),
                        "subcategory": row.get("subcategory", ""),
                        "error":       str(exc),
                    })
                    catalog.append(build_product_dry(row))

                if done % PROGRESS_EVERY == 0 or done == total:
                    elapsed = time.time() - t0
                    rate = done / elapsed if elapsed > 0 else 0
                    eta_s = (total - done) / rate if rate > 0 else 0
                    print(f"    {done:>5}/{total}  ok={n_scraped_ok}  fail={n_scraped_fail}"
                          f"  {rate:.1f}/s  ETA {eta_s/60:.1f}m")

    elapsed_total = time.time() - t0
    print(f"\n    Finished in {elapsed_total:.1f}s  "
          f"({n_scraped_ok} ok / {n_scraped_fail} failed)")

    # 4. Write catalog.json
    print(f"\n[3] Writing {CATALOG_JSON} …")
    with open(CATALOG_JSON, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)
    print(f"    {len(catalog):,} products → {CATALOG_JSON}")

    # 5. Write failed_urls.csv
    print(f"\n[4] Writing {FAILED_CSV} …")
    with open(FAILED_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["asin", "url", "subcategory", "error"])
        writer.writeheader()
        writer.writerows(failed)
    print(f"    {len(failed)} failed URLs → {FAILED_CSV}")

    # 6. Compute stats
    print(f"\n[5] Computing stats …")
    stats = _compute_stats(catalog, n_scraped_ok, n_scraped_fail, elapsed_total)
    with open(STATS_JSON, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print(f"    Stats → {STATS_JSON}")

    # 7. Write report
    print(f"\n[6] Writing report …")
    _write_report(catalog, stats, failed)
    print(f"    Report → {REPORT_MD}")

    print("\nDone.")


# ---------------------------------------------------------------------------
# Stats + report helpers
# ---------------------------------------------------------------------------

def _compute_stats(
    catalog: list[dict],
    n_ok: int,
    n_fail: int,
    elapsed: float,
) -> dict:
    from collections import Counter
    cats     = Counter(p["category"] for p in catalog)
    subcats  = Counter(p["subcategory"] for p in catalog)
    brands   = Counter(
        str(p.get("attributes", {}).get("brand", "Unknown"))
        .strip().split()[0].lower()
        for p in catalog
    )
    desc_lens = [len(p.get("description", "")) for p in catalog]
    return {
        "total_products":        len(catalog),
        "scrape_success":        n_ok,
        "scrape_failed":         n_fail,
        "scrape_success_rate":   round(n_ok / max(1, n_ok + n_fail) * 100, 1),
        "elapsed_seconds":       round(elapsed, 1),
        "avg_description_len":   round(sum(desc_lens) / max(1, len(desc_lens)), 0),
        "products_by_category":  dict(cats.most_common()),
        "products_by_subcategory": dict(subcats.most_common()),
        "top_50_brands":         dict(brands.most_common(50)),
    }


def _write_report(
    catalog: list[dict],
    stats:   dict,
    failed:  list[dict],
) -> None:
    from collections import Counter
    lines: list[str] = []
    def w(s=""): lines.append(s)

    w("# Final Catalog Report")
    w()
    w("## Summary")
    w()
    w(f"| Metric | Value |")
    w(f"|--------|-------|")
    w(f"| Total products | **{stats['total_products']:,}** |")
    w(f"| Scrape success | **{stats['scrape_success']:,}** ({stats['scrape_success_rate']}%) |")
    w(f"| Scrape failed | **{stats['scrape_failed']:,}** |")
    w(f"| Avg description length | **{int(stats['avg_description_len'])} chars** |")
    w(f"| Elapsed time | **{stats['elapsed_seconds']}s** |")
    w()

    # Per category
    w("## Products per Major Category")
    w()
    w("| Category | Products |")
    w("|----------|----------|")
    for cat, cnt in sorted(stats["products_by_category"].items(),
                            key=lambda x: -x[1]):
        w(f"| {cat} | {cnt} |")
    w()

    # Per subcategory
    w("## Products per Subcategory")
    w()
    w("| Subcategory | Products |")
    w("|-------------|----------|")
    for sub, cnt in sorted(stats["products_by_subcategory"].items(),
                            key=lambda x: -x[1]):
        w(f"| {sub} | {cnt} |")
    w()

    # Brands
    w("## Top 30 Brands")
    w()
    w("| Brand | Products |")
    w("|-------|----------|")
    for brand, cnt in list(stats["top_50_brands"].items())[:30]:
        w(f"| {brand} | {cnt} |")
    w()

    # Quality stats
    descs = [len(p.get("description","")) for p in catalog]
    descs.sort()
    n = len(descs)
    w("## Description Length Distribution")
    w()
    w(f"| Stat | Value |")
    w(f"|------|-------|")
    w(f"| Min | {descs[0] if descs else 0} chars |")
    w(f"| p25 | {descs[int(n*0.25)] if descs else 0} chars |")
    w(f"| Median | {descs[int(n*0.5)] if descs else 0} chars |")
    w(f"| p75 | {descs[int(n*0.75)] if descs else 0} chars |")
    w(f"| Max | {descs[-1] if descs else 0} chars |")
    w(f"| Empty (0 chars) | {sum(1 for d in descs if d == 0)} products |")
    w()

    # Examples per category
    w("## Example Products per Category")
    w()
    by_cat: dict[str, list[dict]] = {}
    for p in catalog:
        by_cat.setdefault(p["category"], []).append(p)

    for cat in sorted(by_cat.keys()):
        sample = by_cat[cat][:3]
        w(f"### {cat}")
        for p in sample:
            desc_preview = (p.get("description","") or "")[:120].replace("\n", " ")
            w(f"- **{p['title'][:70]}**  ")
            w(f"  `{p['subcategory']}` | ${p['price']} | ★{p['rating']} | {p['review_count']} reviews")
            w(f"  *{desc_preview}…*")
        w()

    # Failed
    if failed:
        w("## Failed URLs")
        w()
        w(f"| ASIN | Subcategory | Error |")
        w(f"|------|-------------|-------|")
        for row in failed[:50]:
            err = str(row.get("error",""))[:100].replace("|","\\|")
            w(f"| {row.get('asin','')} | {row.get('subcategory','')} | {err} |")
        if len(failed) > 50:
            w(f"\n*…and {len(failed)-50} more. See generated/failed_urls.csv.*")

    w()
    w("---")
    w("*Report generated by scrape_catalog.py*")

    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
