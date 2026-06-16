import asyncio
from api.services.extraction.browser_extractor import build_browser_prompt
from api.schemas.request import BrowserContextRequest
from api.services.llm.provider_factory import get_provider

async def main():
    req = BrowserContextRequest(title="How To Make Paneer Butter Masala", url="https://youtube.com/watch?v=abc")
    prompt = build_browser_prompt(req)
    provider = get_provider()
    raw_output = provider.extract_intent(prompt)
    print("RAW OUTPUT:")
    print(repr(raw_output))

if __name__ == "__main__":
    asyncio.run(main())
