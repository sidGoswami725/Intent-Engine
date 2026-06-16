"""scripts/test_live.py — fire the four Prompt 6 test queries at the running server."""

import json
import sys
import urllib.request

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000

QUERIES = [
    "I need a home office setup",
    "I want to host a movie night",
    "I am going camping next weekend",
    "I am moving into a new apartment",
]

results = []

for q in QUERIES:
    print(f"\n{'='*60}")
    print(f"QUERY: {q}")
    print("="*60)
    payload = json.dumps({"source": "typed", "raw_input": q}).encode()
    req = urllib.request.Request(
        f"http://localhost:{PORT}/intent",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
            spec   = data.get("intent_spec", {})
            bundle = data.get("bundle", {})
            trace  = bundle.get("trace", {})
            items  = bundle.get("items", [])
            selected = trace.get("selected", [])
            rejected = trace.get("rejected", [])
            expl   = bundle.get("explanation") or ""

            status = "PASS" if items else "WARN (no items)"
            results.append((q, status))

            print(f"  status       : {status}")
            print(f"  goal_type    : {spec.get('goal_type')}")
            print(f"  category     : {spec.get('category')}")
            print(f"  items        : {len(items)}")
            print(f"  total_price  : {bundle.get('total_price')}")
            print(f"  selected     : {len(selected)}")
            print(f"  rejected     : {len(rejected)} (trace only, not sent to model)")
            print(f"  constraints  : {trace.get('constraints_satisfied')}")
            print(f"  explanation  : {expl[:150] if expl else '(empty)'}")
            if items:
                print("  sample items :")
                for it in items[:5]:
                    print(f"    - {it['title'][:60]:60s}  ${it.get('price',0):.2f}")
            else:
                print("  WARNING: no items in bundle")
                print("  selected slots:", [s.get("slot") for s in selected])
    except Exception as e:
        print(f"  ERROR: {e}")
        results.append((q, f"ERROR: {e}"))

print("\n" + "="*60)
print("SUMMARY")
print("="*60)
for q, status in results:
    mark = "✔" if "PASS" in status else "✘"
    print(f"  {mark}  {status:<20}  {q}")
