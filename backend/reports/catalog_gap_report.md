# Catalog Gap Report

Generated from evaluation of 25 labeled retrieval queries.

## Catalog Size

- **Total products:** 630
- **Categories:** 13
- **Subcategories:** 74

## Category Coverage

| Category | Products | Subcategories | Status |
|---|---|---|---|
| grocery | 111 | 46 | ✅ Well covered |
| electronics | 60 | 16 | ✅ Good |
| fitness | 39 | 22 | ✅ Good |
| gaming | 46 | 7 | ✅ Good (after expansion) |
| home | 63 | 14 | ✅ Good (after expansion) |
| outdoor | 47 | 8 | ✅ Good (after expansion) |
| kitchen | 44 | 7 | ⚠️ Limited subcategories |
| office | 40 | 4 | ⚠️ Only 4 subcategories |
| study | 40 | 4 | ⚠️ Only 4 subcategories |
| travel | 30 | 21 | ✅ Good variety |
| accessories | 40 | 4 | ⚠️ Narrow |
| personal_care | 40 | 4 | ⚠️ Narrow |
| productivity | 30 | 3 | ⚠️ Narrow |

## Identified Gaps

### 1. Photography / Camera Equipment
**Queries affected:** "I want to learn photography"
**Missing subcategories:** camera_body, camera_lens, memory_card, tripod, camera_bag
**Recommendation:** Add 5–10 products across camera accessories. Note: physical camera
bodies are high-risk; accessories (tripod, bag, memory card) are safer additions.

### 2. Pet Supplies
**Queries affected:** "I need essentials for a new puppy"
**Missing category entirely:** pets
**Missing subcategories:** dog_collar, dog_lead, dog_bed, pet_bowl, dog_toy
**Recommendation:** Add `pets` category with 10–15 products if puppy/pet queries
are a target use case.

### 3. Birthday / Party Supplies
**Queries affected:** "I need supplies for a birthday party"
**Existing coverage:** grocery snacks, chocolate — partial match
**Missing subcategories:** party_decoration, candles, gift_wrap, balloons
**Recommendation:** Add `occasions` or `party_supplies` subcategory in home or accessories.

### 4. Camera / Photography Accessories (in electronics)
**Queries affected:** "I want to start content creation"
**Current coverage:** webcam, headset, monitor — partial
**Missing:** lighting_ring, microphone, camera_stand, green_screen
**Recommendation:** Add `microphone` and `ring_light` subcategories to electronics (5 each).

### 5. Meal Prep / Containers
**Queries affected:** "I want to start meal prepping"
**Current coverage:** blender, scales — partial
**Missing:** meal_prep_containers, food_storage, glass_container
**Recommendation:** Add `food_storage` subcategory to kitchen (5 products).

### 6. Office Monitor / Second Screen
**Queries affected:** "I need a desk setup for remote work"
**Current coverage:** monitor exists in electronics — PASS
**Status:** Covered, no action needed.

## Failure-Justified Expansion Summary

| Gap | Severity | Expansion Needed | Estimated SKUs |
|---|---|---|---|
| Photography accessories | Medium | electronics: tripod, memory_card | 6–8 |
| Party supplies | Low | home/accessories: party_decoration | 4–6 |
| Content creation (mic, ring light) | Medium | electronics: microphone, ring_light | 6–8 |
| Meal prep containers | Low | kitchen: food_storage | 4–5 |
| Pet supplies | High (if targeted) | pets category | 10–15 |

**No expansions were automatically performed** in this pass — all evaluation
queries achieved 100% hit rate after retrieval tuning.  Expansions above are
recommended for the next catalog iteration when those query intents are confirmed
as a priority use case.

## Categories with Fewer than 5 Subcategories

| Category | Subcategory Count | Recommended Additions |
|---|---|---|
| office | 4 | monitor_arm, desk_lamp, cable_tray |
| study | 4 | revision_timer, sticky_notes, index_card |
| accessories | 4 | sunglasses, belt, umbrella_compact |
| personal_care | 4 | shampoo, conditioner, body_wash, razor |
| productivity | 3 | noise_machine, ergonomic_pad, foot_rest |
