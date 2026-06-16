"""
tests/test_browser.py

Unit tests for the browser extraction pipeline.

Tests are structured in three layers:
  1. Prompt building (extractor)
  2. JSON validation (json_validator)
  3. Schema validation (schema_validator)
  4. Full pipeline (mocked provider)
"""

import pytest
from unittest.mock import MagicMock, patch

from api.schemas.request import BrowserContextRequest
from api.schemas.response import IntentResponse
from api.schemas.enums import ContextSource, ShoppingIntent
from api.services.extraction.browser_extractor import build_browser_prompt
from api.services.validation.json_validator import parse_model_output, JSONParseError
from api.services.validation.schema_validator import validate_intent_response


# ── Prompt Builder Tests ───────────────────────────────────────────────────────

class TestBrowserExtractor:
    def test_prompt_contains_title(self):
        req = BrowserContextRequest(title="How To Make Paneer Butter Masala")
        prompt = build_browser_prompt(req)
        assert "How To Make Paneer Butter Masala" in prompt

    def test_prompt_contains_url_when_provided(self):
        req = BrowserContextRequest(
            title="Trek to Kedarnath",
            url="https://example.com/trek-guide",
        )
        prompt = build_browser_prompt(req)
        assert "https://example.com/trek-guide" in prompt

    def test_prompt_handles_missing_url(self):
        req = BrowserContextRequest(title="Movie Night Ideas")
        prompt = build_browser_prompt(req)
        assert "not provided" in prompt

    def test_prompt_is_non_empty(self):
        req = BrowserContextRequest(title="Chicken Biryani Recipe")
        prompt = build_browser_prompt(req)
        assert len(prompt) > 50


# ── JSON Validator Tests ───────────────────────────────────────────────────────

class TestJSONValidator:
    VALID_JSON = '{"source":"browser","intent":"recipe","entities":["paneer"],"event_type":null,"people_count":null,"confidence":0.95}'

    def test_parses_clean_json(self):
        result = parse_model_output(self.VALID_JSON)
        assert result["intent"] == "recipe"
        assert result["confidence"] == 0.95

    def test_strips_markdown_fences(self):
        wrapped = f"```json\n{self.VALID_JSON}\n```"
        result = parse_model_output(wrapped)
        assert result["source"] == "browser"

    def test_extracts_json_from_prose(self):
        prose = f"Sure, here is the JSON: {self.VALID_JSON} Hope that helps!"
        result = parse_model_output(prose)
        assert result["intent"] == "recipe"

    def test_raises_on_empty_output(self):
        with pytest.raises(JSONParseError):
            parse_model_output("")

    def test_raises_on_garbage(self):
        with pytest.raises(JSONParseError):
            parse_model_output("This is not JSON at all!!!")


# ── Schema Validator Tests ─────────────────────────────────────────────────────

class TestSchemaValidator:
    def _base_data(self) -> dict:
        return {
            "source": "browser",
            "intent": "recipe",
            "entities": ["paneer", "butter"],
            "event_type": None,
            "people_count": None,
            "confidence": 0.95,
        }

    def test_valid_data_returns_intent_response(self):
        result = validate_intent_response(self._base_data())
        assert isinstance(result, IntentResponse)
        assert result.intent == ShoppingIntent.RECIPE

    def test_unknown_intent_is_coerced(self):
        data = self._base_data()
        data["intent"] = "something_random_xyz"
        result = validate_intent_response(data)
        assert result.intent == ShoppingIntent.UNKNOWN

    def test_low_confidence_overrides_intent_to_unknown(self):
        data = self._base_data()
        data["confidence"] = 0.1  # Below MIN_CONFIDENCE_THRESHOLD
        result = validate_intent_response(data)
        assert result.intent == ShoppingIntent.UNKNOWN

    def test_entities_are_cleaned(self):
        data = self._base_data()
        data["entities"] = ["  paneer  ", "", "  butter"]
        result = validate_intent_response(data)
        assert "paneer" in result.entities
        assert "" not in result.entities

    def test_missing_required_key_raises(self):
        from api.services.validation.schema_validator import SchemaValidationError
        data = self._base_data()
        del data["confidence"]
        with pytest.raises(SchemaValidationError):
            validate_intent_response(data)


# ── Full Pipeline Tests (mocked provider) ─────────────────────────────────────

class TestBrowserPipeline:
    MOCK_RESPONSE = '{"source":"browser","intent":"recipe","entities":["paneer","butter","cream"],"event_type":null,"people_count":null,"confidence":0.95}'

    def test_full_pipeline_browser(self):
        with patch("api.services.context_service.get_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.extract_intent.return_value = self.MOCK_RESPONSE
            mock_provider.provider_name = "ollama"
            mock_provider.model_name = "qwen3:8b"
            mock_factory.return_value = mock_provider

            from api.services.context_service import extract_from_browser
            req = BrowserContextRequest(title="How To Make Paneer Butter Masala")
            result = extract_from_browser(req)

        assert result.source == ContextSource.BROWSER
        assert result.intent == ShoppingIntent.RECIPE
        assert "paneer" in result.entities
        assert result.confidence == 0.95

    def test_pipeline_retries_on_bad_json(self):
        with patch("api.services.context_service.get_provider") as mock_factory:
            mock_provider = MagicMock()
            good = self.MOCK_RESPONSE
            # First two calls return garbage, third returns valid JSON
            mock_provider.extract_intent.side_effect = [
                "not json",
                "still not json",
                good,
            ]
            mock_provider.provider_name = "ollama"
            mock_provider.model_name = "qwen3:8b"
            mock_factory.return_value = mock_provider

            from api.services.context_service import extract_from_browser
            req = BrowserContextRequest(title="Test Recipe")
            result = extract_from_browser(req)

        assert result.intent == ShoppingIntent.RECIPE
        assert mock_provider.extract_intent.call_count == 3
