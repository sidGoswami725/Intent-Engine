import httpx
import json

payload = {
    "model": "qwen3:1.7b",
    "prompt": "You are extracting shopping intent from a browser page.\n\nContext:\nPage Title: How To Make Paneer Butter Masala\nPage URL: https://youtube.com/watch?v=abc\n\nReturn ONLY a JSON object with keys: source, intent, entities, event_type, people_count, confidence.",
    "stream": False,
    "options": {
        "temperature": 0.1,
        "num_predict": 512
    }
}
with httpx.Client(timeout=120) as client:
    response = client.post("http://localhost:11434/api/generate", json=payload)
    print("RESPONSE:", response.json()["response"])
