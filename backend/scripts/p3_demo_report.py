"""scripts/p3_demo_report.py — P3 personalization demo report.

Run: python scripts/p3_demo_report.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.catalog.loader import load_catalog, load_templates
from app.contracts.models import (
    IntentSpec, Constraints, BundleTemplate, Slot, PreferenceProfile
)
from app.engine.assembler import assemble
from app.engine.profile import derive_profile
from app.engine.scoring import score_product, PERSONALIZATION_CAP
from app.identity.store import OrderStore

catalog  = load_catalog()
templates = load_templates()

# -----------------------------------------------------------------------
# Build a home-office runtime template
# -----------------------------------------------------------------------
home_office_template = BundleTemplate(
    template_id="kit_home_office_runtime",
    type="kit",
    slots=[
        Slot(role="desk",     subcategory="desk",     category="office",      required=True),
        Slot(role="chair",    subcategory="chair",    category="office",      required=True),
        Slot(role="monitor",  subcategory="monitor",  category="electronics", required=True),
        Slot(role="webcam",   subcategory="webcam",   category="electronics", required=False),
        Slot(role="keyboard", subcategory="keyboard", category="electronics", required=False),
        Slot(role="mouse",    subcategory="mouse",    category="electronics", required=False),
    ],
)

spec = IntentSpec(
    source="typed",
    raw_input="I need a home office setup",
    goal_type="kit",
    category="office",
    constraints=Constraints(budget_total=2000.0),
)

users = [
    ("user_a", "Alex  (Premium)"),
    ("user_b", "Blake (Budget) "),
    ("user_c", "Charlie (Cold-Start)"),
]

DIV = "=" * 72
THIN = "-" * 72
slot_map = {p.id: p for p in catalog}

for uid, label in users:
    profile = derive_profile(OrderStore.get_order_history(uid))
    bundle  = assemble(
        spec, catalog, templates,
        runtime_template=home_office_template,
        profile=profile,
    )

    print(DIV)
    print(f"USER : {label}  ({uid})")
    print(DIV)

    # Profile summary
    print("PROFILE SUMMARY")
    print(f"  is_neutral : {profile.is_neutral}")
    if not profile.is_neutral:
        top_brands = sorted(
            profile.brand_affinity.items(), key=lambda x: -x[1]
        )[:5]
        print(f"  brand_affinity (top 5) : {[(b, round(w, 3)) for b, w in top_brands]}")
        top_cats = sorted(
            profile.category_affinity.items(), key=lambda x: -x[1]
        )
        print(f"  category_affinity      : {[(c, round(w, 3)) for c, w in top_cats]}")
        pr = profile.price_range
        rr = profile.rating_range
        if pr:
            print(f"  price_range            : min=${pr.min:.2f}  preferred=${pr.preferred:.2f}  max=${pr.max:.2f}")
        if rr:
            print(f"  rating_range           : min={rr.min}  preferred={rr.preferred}  max={rr.max}")
        print(f"  avg_spend (per item)   : ${profile.avg_spend:.2f}")

    print()
    print(f"BUNDLE  total=${bundle.total_price:.2f}  items={len(bundle.items)}")
    print(THIN)

    for si in bundle.trace.selected:
        prod = slot_map.get(si.sku)
        if not prod:
            continue
        slot_obj = next(
            (s for s in home_office_template.slots if s.role == si.slot), None
        )
        if slot_obj is None:
            continue
        scored = score_product(prod, slot_obj, spec, profile)
        base_score = round(si.score - scored.personalization_bonus, 4)

        print(f"  SLOT     : {si.slot}")
        print(f"  Product  : {prod.title}")
        print(f"  Price    : ${prod.price:.2f}   Rating: {prod.rating}   Reviews: {prod.review_count}")
        print(f"  Score    : {si.score:.4f}  =  base {base_score:.4f}  +  bonus {scored.personalization_bonus:.4f}  (cap={PERSONALIZATION_CAP})")
        print(f"  Base reasons    : {si.reasons}")
        p_reasons = si.personalization_reasons
        print(f"  Persona reasons : {p_reasons if p_reasons else '(none)'}")
        print()

    # Budget swaps
    swaps = [r for r in bundle.trace.rejected
             if "swap" in r.reason.lower() or "over budget" in r.reason.lower()]
    if swaps:
        print("  [Budget swaps]")
        for r in swaps:
            print(f"    slot={r.slot}  sku={r.sku}  reason={r.reason}")
        print()

print(DIV)
print(f"PERSONALIZATION_CAP = {PERSONALIZATION_CAP}")
print(DIV)
