"""scripts/debug_live.py — debug a single query with full slot/retrieval detail."""

import json
import sys
import urllib.request

PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8001
QUERY = sys.argv[1] if len(sys.argv) > 1 else "I am going camping next weekend"

print(f"Query: {QUERY}")
print(f"Port:  {PORT}")

payload = json.dumps({"source": "typed", "raw_input": QUERY}).encode()
req = urllib.request.Request(
    f"http://localhost:{PORT}/intent",
    data=payload,
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=120) as r:
    data = json.loads(r.read())

spec   = data.get("intent_spec", {})
bundle = data.get("bundle", {})
trace  = bundle.get("trace", {})

print(f"\nIntentSpec:")
print(f"  goal_type : {spec.get('goal_type')}")
print(f"  category  : {spec.get('category')}")
print(f"  attributes: {spec.get('attributes')}")

print(f"\nSelected slots ({len(trace.get('selected',[]))}):")
for s in trace.get("selected", []):
    print(f"  {s['slot']:20s}  {s['sku']}")

# Group rejected by slot and reason pattern
from collections import Counter
rejected = trace.get("rejected", [])
by_slot: dict = {}
for r in rejected:
    slot = r.get("slot", "?")
    reason = r.get("reason", "")
    if slot not in by_slot:
        by_slot[slot] = Counter()
    # Bucket the reason
    if "category mismatch" in reason:
        bucket = "category_mismatch"
    elif "subcategory mismatch" in reason:
        bucket = "subcategory_mismatch"
    elif "not in stock" in reason:
        bucket = "oos"
    elif "watt" in reason:
        bucket = "wattage"
    else:
        bucket = reason[:50]
    by_slot[slot][bucket] += 1

print(f"\nRejection summary by slot (total={len(rejected)}):")
for slot, counts in by_slot.items():
    print(f"  slot={slot}:")
    for reason, n in counts.most_common():
        print(f"    {n:4d}x  {reason}")
