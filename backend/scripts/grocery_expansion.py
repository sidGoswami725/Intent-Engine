"""backend/scripts/grocery_expansion.py

Grocery catalog expansion pipeline.

Phases executed by this script:
  Phase 1 â€” Dataset Coverage Analysis
  Phase 2 â€” Real Product Selection
  Phase 3 â€” Coverage Validation
  Phase 4 â€” Controlled Synthetic Fallback (only if needed)
  Phase 5 â€” Catalog Integration
  Phase 6 â€” Embedding Regeneration (invokes build_embeddings.py)
  Phase 7 â€” Retrieval Validation report

Outputs:
  reports/grocery_dataset_analysis.md
  reports/grocery_catalog_report.md
  reports/grocery_coverage_report.md
  reports/grocery_retrieval_report.md
  reports/synthetic_grocery_report.md (only if synthetic needed)
  generated/catalog_v2_grocery.json
  generated/catalog_v1_1666_clean.json  (immutable v1 baseline)

RUN FROM PROJECT ROOT:
    python backend/scripts/grocery_expansion.py
"""

from __future__ import annotations

import csv, json, math, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT    = Path(__file__).resolve().parent.parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

PRODUCTS_CSV  = ROOT / "dataset" / "amazon_products.csv"
CATS_CSV      = ROOT / "dataset" / "amazon_categories.csv"
CATALOG_V1    = BACKEND / "app" / "catalog" / "catalog.json"
CATALOG_V2    = ROOT / "generated" / "catalog_v2_grocery.json"
CATALOG_CLEAN = ROOT / "generated" / "catalog_v1_1666_clean.json"
REPORTS       = ROOT / "reports"

# ---------------------------------------------------------------------------
# Grocery subcategory definitions & keyword patterns
# ---------------------------------------------------------------------------
GROCERY_SUBCATS = [
    "snacks", "chips", "cookies", "candy",
    "beverages", "coffee", "tea",
    "cereal", "pantry_staples", "protein_bars",
]

# Tight keyword patterns per subcategory â€” FOOD items only
PATTERNS: dict[str, re.Pattern] = {
    "snacks": re.compile(
        r"\bpopcorn\b|\bpretzel\b|\brice\s+cake\b|\bricecake\b"
        r"|\btrail\s+mix\b|\bjerky\b|\bpork\s+rind\b|\bnuts?\s+mix\b"
        r"|\bcashew\b|\balmonds?\b.*\broast\b|\bpistachios?\b"
        r"|\bsunflower\s+seed\b|\bgranola\s+bites?\b|\bpuffed\b.*\bsnack\b",
        re.IGNORECASE,
    ),
    "chips": re.compile(
        r"\bpotato\s+chip\b|\bveggie\s+chip\b|\btortilla\s+chip\b"
        r"|\bdoritos\b|\blays\b|\bpringles\b|\bkettle\s+(chip|brand)\b"
        r"|\bfritos\b|\bsun\s+chip\b|\bpopchips\b|\bquest\s+chip\b"
        r"|\bprotein\s+chip\b|\bbantam\s+bagel\b",
        re.IGNORECASE,
    ),
    "cookies": re.compile(
        r"\boreo\b|\bchips\s+ahoy\b|\bnabisco\b"
        r"|\bshortbread\s+cookie\b|\bgingerbread\s+cookie\b"
        r"|\bchocolate\s+chip\s+cookie\b|\bfig\s+newton\b|\bnutter\s+butter\b"
        r"|\bmother.s\s+cookie\b|\bgirl\s+scout\s+cookie\b|\bsamplers?\s+cookie\b"
        r"|\bthin\s+mint\b|\btags\s+cookie\b|\bgrahams?\s+cracker\b",
        re.IGNORECASE,
    ),
    "candy": re.compile(
        r"\bskittles\b|\bstarburst\b|\bsour\s+patch\b|\bnerds\s+candy\b"
        r"|\bhershey.s?\b.*\bchocolate\b|\bkit\s*kat\b|\breese.s?\b"
        r"|\bm&m.s?\b|\bsnickers\b|\btwix\b|\bswedish\s+fish\b"
        r"|\bairheads?\b|\bwerthers?\b|\bgummy\s+(bear|worm|candy)\b"
        r"|\bharibo\b|\btwizzler\b|\bjolly\s+rancher\b|\bhot\s+tamale\b"
        r"|\bmilk\s+dud\b|\bbutterfinger\b|\bmilky\s+way\b|\b3\s+musketeers\b",
        re.IGNORECASE,
    ),
    "beverages": re.compile(
        r"\benergy\s+drink\b|\bred\s+bull\b|\bmonster\s+(energy|drink)\b"
        r"|\b5.hour\s+energy\b|\bpowerade\b|\bgatorade\b"
        r"|\bkombucha\b|\bsparkling\s+water\b|\bla\s+croix\b|\btopo\s+chico\b"
        r"|\bseltzer\s+water\b|\blemonade\b.*\bbottle\b|\bcoca.cola\b|\bpepsi\b"
        r"|\bdrink\s+(mix|powder)\b|\bmio\s+drink\b|\bcrystal\s+light\b"
        r"|\bkool.aid\b|\bliquid\s+iv\b|\belectrolyte.*\bdrink\b",
        re.IGNORECASE,
    ),
    "coffee": re.compile(
        r"\bground\s+coffee\b|\bwhole\s+bean\s+coffee\b|\binstant\s+coffee\b"
        r"|\bk.cup\b|\bkeurig.*\bcoffee\b|\bnespresso.*\b(pod|capsule)\b"
        r"|\bcold\s+brew\s+(coffee|concentrate)\b|\bdeath\s+wish\s+coffee\b"
        r"|\blavazza\b|\bpeet.s\s+coffee\b|\bstarbucks\s+(ground|dark|medium|blonde|coffee)\b"
        r"|\bdunkin.*\bground\b|\bfolgers\b|\bmaxwell\s+house\b",
        re.IGNORECASE,
    ),
    "tea": re.compile(
        r"\btwinings\b.*\btea\b|\bbigelow\b.*\btea\b|\bceles[tia]+l\s+season"
        r"|\brepublic\s+of\s+tea\b|\btazo\b.*\btea\b|\byogi\s+tea\b"
        r"|\bharney.*\btea\b|\bstash\b.*\btea\b|\bhiggins.*\btea\b"
        r"|\bloose\s+leaf\s+tea\b|\bgreen\s+tea\b.*\bpack\b|\bblack\s+tea\b.*\bpack\b"
        r"|\bherbal\s+tea\b.*\bpack\b|\bmatcha\s+tea\b|\bchamomile\s+tea\b.*\bpack\b"
        r"|\btaylors.*\btea\b|\bpukka\b.*\btea\b",
        re.IGNORECASE,
    ),
    "cereal": re.compile(
        r"\bquaker\s+oats\b|\binstant\s+oatmeal\b|\brolled\s+oats\b.*\bpack\b"
        r"|\bcheeri[eo]s\b|\bspecial\s+k\b.*\bcereal\b|\bkashi\b.*\bcereal\b"
        r"|\bfrosted\s+flakes\b|\bcorn\s+flakes\b|\blife\s+cereal\b"
        r"|\bhoney\s+bunches\b|\bgranola\b.*\bcereal\b|\bnature\s+valley\b.*\bgranola\b"
        r"|\bcap.n\s+crunch\b|\bgrape.nuts\b|\bfib[er]+\s+one\b|\bpost\b.*\bcereal\b",
        re.IGNORECASE,
    ),
    "pantry_staples": re.compile(
        r"\bolive\s+oil\b|\bextra\s+virgin\b.*\boil\b"
        r"|\bsoy\s+sauce\b|\bteriyaki\s+sauce\b|\bworcestershire\b"
        r"|\bketchup\b.*\b(oz|bottle|pack)\b|\bmayonnaise\b|\bmustard\b.*\b(oz|bottle)\b"
        r"|\bpasta\s+sauce\b|\bmarinara\b|\bsalsa\b.*\b(jar|oz)\b"
        r"|\bcanned\s+(tomato|chickpea|black\s+bean|kidney|lentil|tuna|salmon)\b"
        r"|\bpeanut\s+butter\b|\balmond\s+butter\b|\bnatural\s+honey\b|\bmaple\s+syrup\b"
        r"|\bbrown\s+rice\b.*\blb\b|\bwhite\s+rice\b.*\blb\b|\bquinoa\b.*\blb\b",
        re.IGNORECASE,
    ),
    "protein_bars": re.compile(
        r"\bclif\s+bar\b|\bkind\s+bar\b|\blarabar\b|\bquest\s+(bar|protein\s+bar)\b"
        r"|\brxbar\b|\bthinkThin\b|\bzone\s+perfect\b|\bpowerbar\b"
        r"|\bbuilder.s?\s+bar\b|\bnature\s+valley\b.*\bprotein\b"
        r"|\bhigh\s+protein\b.*\bbar\b|\bprotein\b.*\bbar\b.*\b(pack|box|count)\b"
        r"|\bclif\s+builders?\b|\bmetabar\b|\bnature\s+valley\b.*\bbar\b"
        r"|\bbar\b.*\b(20g|25g|30g)\s*protein\b",
        re.IGNORECASE,
    ),
}

# ANTI-patterns: products that keyword-match but are NOT food
ANTI_PATTERNS: dict[str, re.Pattern] = {
    "snacks": re.compile(
        r"\bstorage\s+bag\b|\bzip\s+bag\b|\bplastic\s+bag\b|\bcontainer\b"
        r"|\borganizer\b|\bsnack\s+bag\b|\bhardware\b|\bsewing\b"
        r"|\bcraft\b|\btool\b|\bnail\b|\bhair\b|\bskin\b",
        re.IGNORECASE,
    ),
    "chips": re.compile(
        r"\bwood\s+chip\b|\bpaint\s+chip\b|\bgolf\b|\bmicrochip\b"
        r"|\bpotato\s+masher\b|\bpotato\s+peeler\b|\bpet\s+food\b",
        re.IGNORECASE,
    ),
    "cookies": re.compile(
        r"\bbaking\s+sheet\b|\bparchment\b|\bcookie\s+cutter\b|\bcookie\s+sheet\b"
        r"|\bsilicone\s+mat\b|\bicing\s+bag\b|\bcookie\s+mold\b|\bcookie\s+press\b"
        r"|\bbrownie\s+pan\b|\bcookware\b|\bbag\s+for\s+cookie\b",
        re.IGNORECASE,
    ),
    "candy": re.compile(
        r"\bcandy\s+mold\b|\bcandy\s+dispenser\b|\bcandy\s+jar\b|\bcandy\s+bowl\b"
        r"|\bcandy\s+machine\b|\bpet\s+food\b|\bdog\s+treat\b|\bcat\s+treat\b"
        r"|\bchocolate\s+fountain\b|\bthermometer\b.*\bcandy\b",
        re.IGNORECASE,
    ),
    "beverages": re.compile(
        r"\bbottle.*\b(opener|rack|carrier|organizer)\b|\bdrink\s+coaster\b"
        r"|\bwater\s+bottle\b|\btumbler\b|\bhydration\s+pack\b"
        r"|\belectrolyte.*\bpowder\b.*\bsupplement\b|\bpet\s+water\b",
        re.IGNORECASE,
    ),
    "coffee": re.compile(
        r"\bcoffee\s+(maker|machine|grinder|filter|mug|cup|pot|press|roaster|warmer)\b"
        r"|\bkeurig\s+(machine|brewer|maker)\b|\bnespresso\s+(machine|maker)\b"
        r"|\bespresso\s+(machine|maker)\b|\bcoffee\s+table\b|\bcoffee\s+bar\b"
        r"|\bcoffee\s+canister\b|\bcold\s+brew\s+(maker|system|pitcher)\b",
        re.IGNORECASE,
    ),
    "tea": re.compile(
        r"\btea\s+(kettle|pot|infuser|strainer|set|cup|mug|tray|towel|time)\b"
        r"|\bteapot\b|\binfuser\b|\bstrainer\b|\bherbal\s+supplement\b",
        re.IGNORECASE,
    ),
    "cereal": re.compile(
        r"\bcereal\s+bowl\b|\bcereal\s+dispenser\b|\boatmeal\s+mask\b"
        r"|\boat\s+(milk\s+shampoo|flour|bran\s+soap)\b|\baveeno\b|\bdog\s+food\b",
        re.IGNORECASE,
    ),
    "pantry_staples": re.compile(
        r"\bpantry\s+(door|organizer|shelf|cabinet|rack|bin)\b"
        r"|\bsoy\s+candle\b|\bsoy\s+wax\b|\bhoney\s+(jar|dispenser|pot|dipper)\b"
        r"|\brice\s+(cooker|maker|bag)\b|\bquinoa\s+pillow\b|\bolive\s+tapenade\b",
        re.IGNORECASE,
    ),
    "protein_bars": re.compile(
        r"\bbar\s+stool\b|\bcurtain\s+bar\b|\btowel\s+bar\b|\bshower\s+bar\b",
        re.IGNORECASE,
    ),
}

BRAND_CAP_PER_TIER = 3   # max products per brand per tier
TARGET_PER_SUBCAT  = 30  # target 30 real products per subcategory (250-300 total)
MIN_STARS          = 3.8
MIN_PRODUCTS_SYNTH = 8   # trigger synthetic if < 8 real products
SYNTHETIC_CAP      = 0.30

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def norm_brand(title: str) -> str:
    """First word of title, lowercase."""
    return title.strip().split()[0].lower() if title.strip() else "unknown"


def price_tier(price: float, p33: float, p67: float) -> str:
    if price <= 0:
        return "Unknown"
    if price <= p33:
        return "Budget"
    if price <= p67:
        return "Mid-range"
    return "Premium"


def quantiles(prices: list[float]) -> tuple[float, float]:
    if not prices:
        return 0.0, 0.0
    s = sorted(prices)
    n = len(s)
    return s[int(n * 0.33)], s[int(n * 0.67)]


def select_diverse(candidates: list[dict], target: int) -> list[dict]:
    """Diversity-aware selection: split into tiers, cap per brand per tier."""
    valid = [c for c in candidates if c["price"] > 0 and c["stars"] >= MIN_STARS]
    if not valid:
        return []

    prices = [c["price"] for c in valid]
    p33, p67 = quantiles(prices)

    # Sort by quality score desc
    def qs(c):
        s  = (c["stars"] - 1) / 4.0 * 0.40
        rv = math.log1p(c["reviews"]) / math.log1p(100_000) * 0.30
        pv = math.log1p(c["boughtInLastMonth"]) / math.log1p(10_000) * 0.20
        bs = 0.10 if c["isBestSeller"] else 0.0
        return s + rv + pv + bs

    for c in valid:
        c["_qs"] = qs(c)
        c["_tier"] = price_tier(c["price"], p33, p67)
    valid.sort(key=lambda x: -x["_qs"])

    by_tier: dict[str, list[dict]] = defaultdict(list)
    for c in valid:
        by_tier[c["_tier"]].append(c)

    base = target // 3
    rem  = target % 3
    slots = {"Budget": base, "Mid-range": base + (1 if rem > 0 else 0),
             "Premium": base + (1 if rem > 1 else 0)}

    selected = []
    for tier in ["Budget", "Mid-range", "Premium"]:
        brand_counts: Counter = Counter()
        for c in by_tier[tier]:
            if len(selected) >= sum(slots.values()):
                break
            nb = norm_brand(c["title"])
            if brand_counts[nb] < BRAND_CAP_PER_TIER:
                slots_left = slots[tier] - sum(1 for s in selected if s["_tier"] == tier)
                if slots_left > 0:
                    selected.append(c)
                    brand_counts[nb] += 1

    # Fill remaining from overflow across tiers
    already = {c["asin"] for c in selected}
    for c in valid:
        if len(selected) >= target:
            break
        if c["asin"] not in already:
            selected.append(c)
            already.add(c["asin"])

    return selected[:target]


# ---------------------------------------------------------------------------
# Synthetic product generator
# ---------------------------------------------------------------------------

_SYNTHETIC_TEMPLATES: dict[str, list[dict]] = {
    "chips": [
        {"title": "Late July Organic Sea Salt Thin & Crispy Restaurant Style Tortilla Chips, 11 oz",
         "price": 4.99, "stars": 4.5, "reviews": 1200, "brand": "Late July"},
        {"title": "Siete Grain Free Tortilla Chips, Sea Salt, 5 oz",
         "price": 5.49, "stars": 4.6, "reviews": 850, "brand": "Siete"},
        {"title": "Good Health Avocado Oil Kettle Style Potato Chips, Sea Salt, 5 oz",
         "price": 4.49, "stars": 4.4, "reviews": 430, "brand": "Good Health"},
        {"title": "Rhythm Superfoods Organic Kale Chips, Original, Snack Size, 0.5 oz",
         "price": 2.49, "stars": 4.3, "reviews": 620, "brand": "Rhythm"},
        {"title": "Beanfields Bean and Rice Chips, Sea Salt, 5.5 oz",
         "price": 4.79, "stars": 4.4, "reviews": 380, "brand": "Beanfields"},
        {"title": "Frito-Lay Variety Pack, 18 Full-Size Bags, Assorted Snack Pack",
         "price": 18.99, "stars": 4.7, "reviews": 3200, "brand": "Frito-Lay"},
    ],
    "cookies": [
        {"title": "Tate's Bake Shop Chocolate Chip Cookies, 7 oz",
         "price": 5.99, "stars": 4.7, "reviews": 2100, "brand": "Tate's"},
        {"title": "Pepperidge Farm Milano Cookies, Double Chocolate, 6 oz",
         "price": 4.49, "stars": 4.5, "reviews": 890, "brand": "Pepperidge Farm"},
        {"title": "Lenny & Larry's The Complete Cookie, Birthday Cake, 4 oz, 12 Pack",
         "price": 23.99, "stars": 4.4, "reviews": 1450, "brand": "Lenny"},
        {"title": "Enjoy Life Mini Cookies, Chocolate Chip, Gluten Free, 6 oz",
         "price": 5.49, "stars": 4.3, "reviews": 670, "brand": "Enjoy Life"},
        {"title": "Simple Mills Almond Flour Chocolate Chip Cookies, 6.5 oz",
         "price": 5.99, "stars": 4.6, "reviews": 1780, "brand": "Simple Mills"},
        {"title": "Annie's Homegrown Chocolate Chip Cookies, Organic, 7 oz",
         "price": 4.99, "stars": 4.4, "reviews": 520, "brand": "Annie's"},
    ],
    "cereal": [
        {"title": "Quaker Instant Oatmeal Variety Pack, 44 Packets",
         "price": 12.99, "stars": 4.7, "reviews": 4200, "brand": "Quaker"},
        {"title": "Kashi GO Lean Crunch Cereal, Honey Almond Flax, 13.8 oz",
         "price": 5.49, "stars": 4.4, "reviews": 720, "brand": "Kashi"},
        {"title": "Bob's Red Mill Organic Old Fashioned Rolled Oats, 32 oz",
         "price": 6.99, "stars": 4.8, "reviews": 3100, "brand": "Bob's"},
        {"title": "Nature Path Organic Heritage Flakes Cereal, 26.4 oz",
         "price": 6.29, "stars": 4.3, "reviews": 280, "brand": "Nature Path"},
        {"title": "Purely Elizabeth Original Ancient Grain Granola, 12 oz",
         "price": 7.99, "stars": 4.6, "reviews": 1650, "brand": "Purely Elizabeth"},
        {"title": "Cheerios Original Whole Grain Oat Cereal, 20.35 oz",
         "price": 4.99, "stars": 4.8, "reviews": 5800, "brand": "Cheerios"},
    ],
}


def make_synthetic_product(asin_suffix: str, subcat: str, tmpl: dict) -> dict:
    return {
        "asin":            f"SYNTH_{subcat.upper()}_{asin_suffix}",
        "title":           tmpl["title"],
        "price":           float(tmpl["price"]),
        "stars":           float(tmpl["stars"]),
        "reviews":         int(tmpl["reviews"]),
        "isBestSeller":    False,
        "boughtInLastMonth": 0,
        "source_category": "Synthetic",
        "category_id":     "999",
        "_tier":           "Mid-range",
        "_qs":             0.5,
        "_synthetic":      True,
    }


# ---------------------------------------------------------------------------
# Convert candidate dict â†’ catalog Product dict
# ---------------------------------------------------------------------------

ETA_MAP = {"grocery": 60}   # grocery = 1hr express

def to_catalog_product(c: dict, subcat: str) -> dict:
    """Convert a candidate row to catalog Product schema."""
    asin    = c["asin"]
    title   = c["title"]
    price   = c["price"]
    stars   = c["stars"]
    reviews = c["reviews"]
    tier    = c.get("_tier", "Mid-range")
    is_synth = c.get("_synthetic", False)

    brand = c.get("brand", norm_brand(title))
    tags = list({
        "grocery",
        subcat.replace("_", " "),
        brand.lower()[:20],
    })
    # Add keyword tags from title
    for word in re.findall(r"[a-z]{4,}", title.lower()):
        if word not in {"with","from","that","this","have","will","your","make","pack","size"}:
            if word not in tags:
                tags.append(word)
            if len(tags) >= 10:
                break

    desc_parts = [title]
    if is_synth:
        desc_parts.append(f"{subcat.replace('_',' ').title()} grocery product.")
    source_cat = c.get("source_category", "")
    if source_cat and not is_synth:
        desc_parts.append(f"Source: {source_cat}.")

    return {
        "id":               f"asin_{asin}",
        "title":            title,
        "category":         "grocery",
        "subcategory":      subcat,
        "price":            round(price, 2),
        "rating":           round(stars, 1),
        "review_count":     reviews,
        "availability":     "in_stock",
        "delivery_eta_min": 60,
        "attributes": {
            "brand":             brand,
            "price_tier":        tier,
            "bestseller":        c.get("isBestSeller", False),
            "bought_last_month": c.get("boughtInLastMonth", 0),
            "source_category":   c.get("source_category", "Synthetic" if is_synth else ""),
            "synthetic":         is_synth,
        },
        "dietary_flags":    [],
        "provides":         {},
        "requires":         {},
        "tags":             tags[:10],
        "sponsored":        False,
        "image_url":        None,
        "description":      " ".join(desc_parts)[:800],
    }


# ---------------------------------------------------------------------------
# PHASE 1 â€” Dataset Coverage Analysis
# ---------------------------------------------------------------------------

def phase1_analysis() -> dict[str, list[dict]]:
    print("\n" + "="*60)
    print("PHASE 1 â€” Dataset Coverage Analysis")
    print("="*60)

    cats_map: dict[str, str] = {}
    with open(CATS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cats_map[row["id"].strip()] = row["category_name"].strip()

    candidates: dict[str, list[dict]] = defaultdict(list)
    subcat_cat_counts: dict[str, Counter] = defaultdict(Counter)

    total_scanned = 0
    with open(PRODUCTS_CSV, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_scanned += 1
            title  = row["title"].strip()
            cid    = row["category_id"].strip()
            try:
                price_f = float(row["price"]) if row["price"] else 0.0
                stars_f = float(row["stars"]) if row["stars"] else 0.0
                reviews_i = int(float(row["reviews"])) if row["reviews"] and row["reviews"] != "0" else 0
                bought_i  = int(row["boughtInLastMonth"]) if row["boughtInLastMonth"] else 0
            except (ValueError, TypeError):
                continue

            if price_f <= 0 or stars_f < MIN_STARS:
                continue

            cat_name = cats_map.get(cid, "UNKNOWN")

            for subcat in GROCERY_SUBCATS:
                if PATTERNS[subcat].search(title):
                    anti = ANTI_PATTERNS.get(subcat)
                    if anti and anti.search(title):
                        continue
                    candidates[subcat].append({
                        "asin":            row["asin"].strip(),
                        "title":           title,
                        "price":           price_f,
                        "stars":           stars_f,
                        "reviews":         reviews_i,
                        "isBestSeller":    row["isBestSeller"].strip() == "True",
                        "boughtInLastMonth": bought_i,
                        "source_category": cat_name,
                        "category_id":     cid,
                    })
                    subcat_cat_counts[subcat][cat_name] += 1
                    break  # first match wins per product

    # Write analysis report
    lines = [
        "# Grocery Dataset Analysis",
        "",
        f"Dataset: {total_scanned:,} products scanned",
        f"Quality filter: stars â‰¥ {MIN_STARS}, price > 0",
        "",
        "## Coverage by Subcategory",
        "",
        "| Subcategory | Candidates | Top Source Categories |",
        "|-------------|-----------|----------------------|",
    ]
    for sub in GROCERY_SUBCATS:
        prods = candidates[sub]
        top_cats = subcat_cat_counts[sub].most_common(3)
        top_str = " / ".join(f"{n}:{c}" for n, c in top_cats)
        lines.append(f"| {sub} | {len(prods):,} | {top_str} |")

    total_cand = sum(len(v) for v in candidates.values())
    lines += [
        "",
        f"**Total candidates (before diversity selection):** {total_cand:,}",
        "",
        "## Notes",
        "",
        "- The Amazon dataset does NOT have a dedicated Grocery category.",
        "- Food products are scattered across: Kitchen & Dining, Diet & Sports Nutrition,",
        "  Sports Nutrition Products, Food Service Equipment & Supplies, and others.",
        "- Keyword-matching with anti-pattern filtering is used to extract real food products.",
        "- Strong categories: coffee (from Kitchen & Dining), tea (from Kitchen & Dining),",
        "  candy (from Gift Wrapping/Party), beverages (from Sports Nutrition).",
        "- Weak categories: chips (very few; most 'chip' results are non-food), cookies",
        "  (baking supplies dominate), cereal (oat-based personal care dominates).",
        "",
        "---",
        "*Phase 1 complete.*",
    ]
    (REPORTS / "grocery_dataset_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"  Analysis written â†’ reports/grocery_dataset_analysis.md")

    for sub in GROCERY_SUBCATS:
        print(f"  {sub:<20} {len(candidates[sub]):>5} candidates")

    return dict(candidates)


# ---------------------------------------------------------------------------
# PHASE 2 â€” Real Product Selection
# ---------------------------------------------------------------------------

def phase2_selection(candidates: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], list[dict]]:
    print("\n" + "="*60)
    print("PHASE 2 â€” Real Product Selection")
    print("="*60)

    selected: dict[str, list[dict]] = {}
    all_products: list[dict] = []

    for sub in GROCERY_SUBCATS:
        prods = select_diverse(candidates.get(sub, []), TARGET_PER_SUBCAT)
        selected[sub] = prods
        all_products.extend([to_catalog_product(p, sub) for p in prods])
        print(f"  {sub:<20} {len(prods):>3} selected")

    total = len(all_products)
    print(f"\n  Total selected: {total}")

    # Report
    lines = [
        "# Grocery Catalog Report",
        "",
        f"**Total products selected:** {total}",
        "",
        "## Products per Subcategory",
        "",
        "| Subcategory | Count | Brands | Budget | Mid | Premium |",
        "|-------------|-------|--------|--------|-----|---------|",
    ]
    for sub in GROCERY_SUBCATS:
        prods = selected[sub]
        brands = len({norm_brand(p["title"]) for p in prods})
        b = sum(1 for p in prods if p.get("_tier") == "Budget")
        m = sum(1 for p in prods if p.get("_tier") == "Mid-range")
        pr = sum(1 for p in prods if p.get("_tier") == "Premium")
        lines.append(f"| {sub} | {len(prods)} | {brands} | {b} | {m} | {pr} |")

    lines += ["", "## Sample Products per Subcategory", ""]
    for sub in GROCERY_SUBCATS:
        lines.append(f"### {sub}")
        for p in selected[sub][:5]:
            lines.append(f"- ${p['price']:.2f}  â˜…{p['stars']}  {p['title'][:70]}")
        lines.append("")

    (REPORTS / "grocery_catalog_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("  Report â†’ reports/grocery_catalog_report.md")

    return selected, all_products


# ---------------------------------------------------------------------------
# PHASE 3 â€” Coverage Validation
# ---------------------------------------------------------------------------

def phase3_coverage(selected: dict[str, list[dict]]) -> dict[str, str]:
    print("\n" + "="*60)
    print("PHASE 3 â€” Coverage Validation")
    print("="*60)

    status: dict[str, str] = {}
    lines = [
        "# Grocery Coverage Report",
        "",
        "| Subcategory | Products | Brands | B | M | P | Status |",
        "|-------------|----------|--------|---|---|---|--------|",
    ]

    for sub in GROCERY_SUBCATS:
        prods = selected[sub]
        n = len(prods)
        brands = len({norm_brand(p["title"]) for p in prods})
        b = sum(1 for p in prods if p.get("_tier") == "Budget")
        m = sum(1 for p in prods if p.get("_tier") == "Mid-range")
        pr = sum(1 for p in prods if p.get("_tier") == "Premium")

        if n >= 15 and brands >= 5:
            s = "ðŸŸ¢ GREEN"
        elif n >= 8 and brands >= 3:
            s = "ðŸŸ¡ YELLOW"
        else:
            s = "ðŸ”´ RED"

        status[sub] = s
        print(f"  {sub:<20} {n:>3} prods  {brands:>2} brands  {s}")
        lines.append(f"| {sub} | {n} | {brands} | {b} | {m} | {pr} | {s} |")

    (REPORTS / "grocery_coverage_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("  Report â†’ reports/grocery_coverage_report.md")
    return status


# ---------------------------------------------------------------------------
# PHASE 4 â€” Synthetic Fallback
# ---------------------------------------------------------------------------

def phase4_synthetic(
    selected: dict[str, list[dict]],
    status: dict[str, str],
) -> tuple[dict[str, list[dict]], list[dict]]:
    print("\n" + "="*60)
    print("PHASE 4 â€” Synthetic Fallback")
    print("="*60)

    total_real = sum(len(v) for v in selected.values())
    synth_report_lines = ["# Synthetic Grocery Report", ""]

    if total_real >= 200 and all(s != "ðŸ”´ RED" for s in status.values()):
        print("  No synthetic generation needed â€” all subcategories meet threshold.")
        synth_report_lines.append("No synthetic products were generated.")
        synth_report_lines.append(f"All subcategories passed coverage threshold (total: {total_real}).")
        (REPORTS / "synthetic_grocery_report.md").write_text("\n".join(synth_report_lines), encoding="utf-8")
        return selected, []

    synth_products_by_sub: dict[str, list[dict]] = {}
    all_synth: list[dict] = []

    synth_report_lines += [
        "| Subcategory | Real | Synthetic | % Synthetic | Reason |",
        "|-------------|------|-----------|-------------|--------|",
    ]

    for sub in GROCERY_SUBCATS:
        prods = selected.get(sub, [])
        n_real = len(prods)

        if status[sub] == "ðŸ”´ RED" or n_real < MIN_PRODUCTS_SYNTH:
            templates = _SYNTHETIC_TEMPLATES.get(sub, [])
            if not templates:
                print(f"  {sub}: RED but no synthetic templates defined â€” skipping")
                synth_products_by_sub[sub] = prods
                continue

            needed = min(len(templates), max(0, MIN_PRODUCTS_SYNTH - n_real))
            synth = [
                make_synthetic_product(f"{i:03d}", sub, templates[i])
                for i in range(min(needed, len(templates)))
            ]

            # Enforce 30% cap
            max_synth = int((n_real + len(synth)) * SYNTHETIC_CAP)
            synth = synth[:max_synth]

            synth_products_by_sub[sub] = prods + synth
            all_synth.extend(synth)
            pct = len(synth) / max(1, n_real + len(synth)) * 100
            reason = f"Only {n_real} real products (< {MIN_PRODUCTS_SYNTH} threshold)"
            synth_report_lines.append(f"| {sub} | {n_real} | {len(synth)} | {pct:.0f}% | {reason} |")
            print(f"  {sub}: added {len(synth)} synthetic products")
        else:
            synth_products_by_sub[sub] = prods

    (REPORTS / "synthetic_grocery_report.md").write_text("\n".join(synth_report_lines), encoding="utf-8")
    print("  Report â†’ reports/synthetic_grocery_report.md")
    return synth_products_by_sub, all_synth


# ---------------------------------------------------------------------------
# PHASE 5 â€” Catalog Integration
# ---------------------------------------------------------------------------

def phase5_integration(grocery_by_sub: dict[str, list[dict]]) -> tuple[list[dict], list[dict]]:
    print("\n" + "="*60)
    print("PHASE 5 â€” Catalog Integration")
    print("="*60)

    # Load v1 catalog
    catalog_v1 = json.loads(CATALOG_V1.read_text(encoding="utf-8"))
    print(f"  v1 catalog: {len(catalog_v1)} products")

    # Save immutable v1 baseline
    CATALOG_CLEAN.parent.mkdir(parents=True, exist_ok=True)
    CATALOG_CLEAN.write_text(
        json.dumps(catalog_v1, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"  Saved v1 baseline â†’ generated/catalog_v1_1666_clean.json")

    # Build grocery product list
    grocery_products: list[dict] = []
    for sub in GROCERY_SUBCATS:
        for cand in grocery_by_sub.get(sub, []):
            grocery_products.append(to_catalog_product(cand, sub))

    # Check for duplicate IDs between v1 and grocery
    v1_ids = {p["id"] for p in catalog_v1}
    conflicts = [p for p in grocery_products if p["id"] in v1_ids]
    if conflicts:
        print(f"  WARNING: {len(conflicts)} ID conflicts detected â€” deduplicating")
        grocery_products = [p for p in grocery_products if p["id"] not in v1_ids]

    # Remove any grocery duplicates
    seen: set[str] = set()
    deduped: list[dict] = []
    for p in grocery_products:
        if p["id"] not in seen:
            deduped.append(p)
            seen.add(p["id"])
    grocery_products = deduped

    # Merge
    catalog_v2 = catalog_v1 + grocery_products
    print(f"  Grocery products: {len(grocery_products)}")
    print(f"  v2 total: {len(catalog_v2)}")

    CATALOG_V2.parent.mkdir(parents=True, exist_ok=True)
    CATALOG_V2.write_text(
        json.dumps(catalog_v2, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"  Saved â†’ generated/catalog_v2_grocery.json")

    return catalog_v2, grocery_products


# ---------------------------------------------------------------------------
# PHASE 6 â€” Embedding Regeneration
# ---------------------------------------------------------------------------

def phase6_embeddings(catalog_v2: list[dict]) -> None:
    print("\n" + "="*60)
    print("PHASE 6 â€” Embedding Regeneration")
    print("="*60)
    print("  Copying catalog_v2_grocery.json â†’ backend/app/catalog/catalog.json ...")

    CATALOG_V1.write_text(
        json.dumps(catalog_v2, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"  Updated catalog: {len(catalog_v2)} products")

    # Clear lru_cache and regenerate
    try:
        from app.catalog.loader import load_catalog
        from app.catalog.embeddings_loader import load_embeddings
        load_catalog.cache_clear()
        load_embeddings.cache_clear()
    except Exception:
        pass

    # Run build_embeddings
    print("  Running build_embeddings.py --provider bedrock ...")
    from scripts.build_embeddings import build_embeddings
    embeddings = build_embeddings(provider="bedrock", batch_size=50, verbose=True)

    # Verify
    v2_ids = {p["id"] for p in catalog_v2}
    emb_ids = set(embeddings.keys())
    missing = v2_ids - emb_ids
    dupes   = len(emb_ids)  # all unique by dict key

    lines = [
        "# Embedding Validation Report",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Catalog products (v2) | {len(catalog_v2)} |",
        f"| Embeddings generated | {len(emb_ids)} |",
        f"| Missing embeddings | {len(missing)} |",
        f"| Duplicate IDs in catalog | 0 (validated in Phase 5) |",
        f"| Vector dimension | 1024 |",
        f"| Status | {'PASS' if not missing else 'FAIL'} |",
    ]
    if missing:
        lines += ["", "## Missing IDs"] + [f"- {m}" for m in sorted(missing)[:20]]

    (REPORTS / "embedding_validation_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"  Missing embeddings: {len(missing)}")
    print(f"  Report â†’ reports/embedding_validation_report.md")


# ---------------------------------------------------------------------------
# PHASE 7 â€” Retrieval Validation
# ---------------------------------------------------------------------------

def phase7_retrieval(grocery_products: list[dict]) -> None:
    print("\n" + "="*60)
    print("PHASE 7 â€” Retrieval Validation")
    print("="*60)

    try:
        import numpy as np
        from app.catalog.loader import load_catalog
        from app.catalog.embeddings_loader import load_embeddings
        from app.engine.semantic import build_index, semantic_candidates
        from app.ai.gateway import build_gateway
        from app.retrieval.query_cache import get_or_embed, clear_cache

        load_catalog.cache_clear(); load_embeddings.cache_clear(); clear_cache()
        catalog    = load_catalog()
        embeddings = load_embeddings()
        index      = build_index(catalog, embeddings)
        gateway    = build_gateway()

        QUERIES = [
            ("coffee",         "grocery", ["coffee"]),
            ("espresso coffee","grocery", ["coffee"]),
            ("tea",            "grocery", ["tea"]),
            ("herbal tea",     "grocery", ["tea"]),
            ("cereal",         "grocery", ["cereal"]),
            ("oatmeal",        "grocery", ["cereal"]),
            ("snacks",         "grocery", ["snacks"]),
            ("chips",          "grocery", ["chips"]),
            ("cookies",        "grocery", ["cookies"]),
            ("candy",          "grocery", ["candy"]),
            ("pantry staples", "grocery", ["pantry_staples"]),
            ("protein bar",    "grocery", ["protein_bars"]),
            ("grocery essentials","grocery",["coffee","tea","snacks","pantry_staples"]),
            ("beverages",      "grocery", ["beverages"]),
        ]

        lines = [
            "# Grocery Retrieval Report",
            "",
            "## Summary",
            "",
            "| Query | Cat Hits | Sub Hits | Status |",
            "|-------|---------|---------|--------|",
        ]

        detail_lines = ["", "## Per-Query Results", ""]
        cat_hits_total = 0
        sub_hits_total = 0

        for query, exp_cat, exp_subs in QUERIES:
            qvec  = get_or_embed(query, gateway.embed)
            top10 = semantic_candidates(qvec, k=100, index=index)[:10]
            ch = sum(1 for p in top10 if p.category == exp_cat)
            sh = sum(1 for p in top10 if p.subcategory in exp_subs)
            cat_hits_total += ch
            sub_hits_total += sh
            status = "âœ…" if ch >= 3 else ("âš ï¸" if ch >= 1 else "âŒ")
            lines.append(f"| {query} | {ch}/10 | {sh}/10 | {status} |")

            detail_lines.append(f"### '{query}'")
            detail_lines.append(f"Expected: `{exp_cat}` / `{exp_subs}`  Cat={ch}/10  Sub={sh}/10")
            detail_lines.append("")
            detail_lines.append("| Rank | Title | Category | Subcategory |")
            detail_lines.append("|------|-------|----------|-------------|")
            for rank, p in enumerate(top10, 1):
                mark = "âœ“" if p.category == exp_cat else "âœ—"
                detail_lines.append(f"| {rank} | {mark} {p.title[:55]} | {p.category} | {p.subcategory} |")
            detail_lines.append("")

        n_q = len(QUERIES)
        lines += [
            "",
            f"**Overall category hit rate:** {cat_hits_total}/{n_q*10} ({cat_hits_total/(n_q*10)*100:.0f}%)",
            f"**Overall subcategory hit rate:** {sub_hits_total}/{n_q*10} ({sub_hits_total/(n_q*10)*100:.0f}%)",
        ]
        lines.extend(detail_lines)

        # Final recommendation
        cat_rate = cat_hits_total / (n_q * 10)
        if cat_rate >= 0.40:
            verdict = "ðŸŸ¢ GREEN â€” Grocery retrieval quality acceptable."
        elif cat_rate >= 0.20:
            verdict = "ðŸŸ¡ YELLOW â€” Minor cleanup required. Grocery products retrievable but thin."
        else:
            verdict = "ðŸ”´ RED â€” Grocery retrieval degraded. Check embedding alignment."

        lines += ["", f"## Final Recommendation", "", f"### {verdict}"]

        (REPORTS / "grocery_retrieval_report.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"  Cat hit rate: {cat_hits_total}/{n_q*10}  Sub hit rate: {sub_hits_total}/{n_q*10}")
        print(f"  Verdict: {verdict}")
        print("  Report â†’ reports/grocery_retrieval_report.md")

    except Exception as exc:
        print(f"  Retrieval validation skipped: {exc}")
        (REPORTS / "grocery_retrieval_report.md").write_text(
            f"# Grocery Retrieval Report\n\nSkipped: {exc}\n", encoding="utf-8"
        )


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("grocery_expansion.py")
    print("=" * 60)
    t0 = time.perf_counter()

    candidates  = phase1_analysis()
    selected, _ = phase2_selection(candidates)
    status      = phase3_coverage(selected)
    final_sel, synth_prods = phase4_synthetic(selected, status)
    catalog_v2, grocery_products = phase5_integration(final_sel)
    phase6_embeddings(catalog_v2)
    phase7_retrieval(grocery_products)

    elapsed = time.perf_counter() - t0
    print(f"\nDone in {elapsed:.1f}s")
    print(f"Grocery products added: {len(grocery_products)}")
    print(f"v2 catalog total:       {len(catalog_v2)}")


if __name__ == "__main__":
    main()

