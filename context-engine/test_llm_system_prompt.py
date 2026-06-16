import httpx

payload = {
    "model": "qwen3:1.7b",
    "system": "You are extracting shopping intent from a browser page. Return ONLY JSON.",
    "prompt": "Context:\nPage Title: How To Make Paneer Butter Masala\nPage URL: https://youtube.com/watch?v=abc",
    "stream": False,
    "options": {"temperature": 0.1}
}
with httpx.Client(timeout=120) as client:
    response = client.post("http://localhost:11434/api/generate", json=payload)
    print("RESPONSE:", repr(response.json()["response"]))
