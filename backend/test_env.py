import urllib.request, json
payload = json.dumps({"source": "typed", "raw_input": "I want to learn boxing"}).encode()
req = urllib.request.Request("http://localhost:8000/intent", data=payload,
                              headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req) as r:
    print(json.dumps(json.loads(r.read()), indent=2))
