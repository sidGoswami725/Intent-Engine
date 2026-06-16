"""scripts/catalog_audit.py — catalog deep-dive for intent audit."""
import json
from pathlib import Path
from collections import Counter, defaultdict

cat = json.loads(Path("app/catalog/catalog.json").read_text(encoding="utf-8"))
print(f"Total products: {len(cat)}\n")

# ── Running-specific items
running = [p for p in cat if "running" in p.get("title","").lower() or "running" in p.get("subcategory","")]
print("=== Products with 'running' in title/subcategory ===")
for p in running[:15]:
    print(f"  {p['id'][:40]:40s} | {p['category']:20s} | {p['subcategory']:20s} | {p['title'][:50]}")

print()
# ── outdoor_sports subcategories
outdoor = [p for p in cat if p["category"] == "outdoor_sports"]
print("outdoor_sports subcategories:", sorted(set(p["subcategory"] for p in outdoor)))

print()
# ── content_creation items
cc = [p for p in cat if p["category"] == "content_creation"]
print("content_creation subcategories:", sorted(set(p["subcategory"] for p in cc)))
ring_lights = [p for p in cc if p["subcategory"] == "ring_light"]
print(f"  ring_lights: {len(ring_lights)}")
for p in ring_lights[:3]:
    print(f"    {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── meal prep: what's available in kitchen for prep
kitchen = [p for p in cat if p["category"] == "kitchen"]
print("kitchen subcategories:", sorted(set(p["subcategory"] for p in kitchen)))
storage = [p for p in cat if p["subcategory"] == "food_storage_wrap"]
print(f"  food_storage_wrap items: {len(storage)}")
for p in storage[:3]:
    print(f"    {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── Check for bags that might pollute fashion searches
bags = [p for p in cat if "bag" in p.get("title","").lower()]
print(f"Products with 'bag' in title: {len(bags)}")
bag_cats = Counter((p["category"], p["subcategory"]) for p in bags)
for (c, s), n in sorted(bag_cats.items(), key=lambda x: -x[1])[:10]:
    print(f"  {c:25s} | {s:20s} | {n}")

print()
# ── podcast / audio items
mic_items = [p for p in cat if p["subcategory"] == "microphone"]
print(f"=== Microphone items ({len(mic_items)}) ===")
for p in mic_items[:8]:
    print(f"  {p['id'][:40]:40s} | {p['title'][:55]}")

audio_int = [p for p in cat if p["subcategory"] == "audio_interface"]
print(f"\n=== Audio interface items ({len(audio_int)}) ===")
for p in audio_int[:5]:
    print(f"  {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── YouTuber / streaming
cables = [p for p in cat if p["subcategory"] == "cable_adapter"]
print(f"=== Cable/adapter items ({len(cables)}) — top retrieval risk ===")
for p in cables[:5]:
    print(f"  {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── fashion bag issue — what ranks for ring_light searches?
camera_bags = [p for p in cat if p["subcategory"] == "camera_bag"]
print(f"=== Camera bag items ({len(camera_bags)}) ===")
for p in camera_bags[:3]:
    print(f"  {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── puppy / pet_care
pets = [p for p in cat if p["category"] == "pet_care"]
print("pet_care subcategories:", sorted(set(p["subcategory"] for p in pets)))

print()
# ── birthday party / toys_kids_play
party = [p for p in cat if p["subcategory"] == "kids_party_supply"]
print(f"=== Party supply items ({len(party)}) ===")
for p in party[:5]:
    print(f"  {p['id'][:40]:40s} | {p['title'][:55]}")

print()
# ── hostel room / home_living
living = [p for p in cat if p["category"] == "home_living"]
print("home_living subcategories:", sorted(set(p["subcategory"] for p in living)))
