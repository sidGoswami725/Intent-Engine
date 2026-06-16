"""
tests/test_calendar.py

Unit tests for the calendar extraction pipeline.
"""

import pytest
from unittest.mock import MagicMock, patch

from api.schemas.request import CalendarContextRequest
from api.schemas.response import IntentResponse
from api.schemas.enums import ContextSource, ShoppingIntent, EventType
from api.services.extraction.calendar_extractor import build_calendar_prompt
from api.services.validation.schema_validator import validate_intent_response


# ── Prompt Builder Tests ───────────────────────────────────────────────────────

class TestCalendarExtractor:
    def test_prompt_contains_event_title(self):
        req = CalendarContextRequest(event_title="Birthday Party")
        prompt = build_calendar_prompt(req)
        assert "Birthday Party" in prompt

    def test_prompt_contains_description(self):
        req = CalendarContextRequest(
            event_title="House Party",
            event_description="20 friends coming over",
        )
        prompt = build_calendar_prompt(req)
        assert "20 friends coming over" in prompt

    def test_prompt_handles_missing_description(self):
        req = CalendarContextRequest(event_title="Team Lunch")
        prompt = build_calendar_prompt(req)
        assert "not provided" in prompt


# ── Schema Validator Tests (calendar-specific) ─────────────────────────────────

class TestCalendarSchemaValidation:
    def _base_data(self) -> dict:
        return {
            "source": "calendar",
            "intent": "party",
            "entities": [],
            "event_type": "birthday",
            "people_count": 15,
            "confidence": 0.92,
        }

    def test_valid_calendar_response(self):
        result = validate_intent_response(self._base_data())
        assert isinstance(result, IntentResponse)
        assert result.source == ContextSource.CALENDAR
        assert result.intent == ShoppingIntent.PARTY
        assert result.event_type == EventType.BIRTHDAY
        assert result.people_count == 15

    def test_people_count_coerced_from_string(self):
        data = self._base_data()
        data["people_count"] = "15"
        result = validate_intent_response(data)
        assert result.people_count == 15

    def test_unknown_event_type_nulled(self):
        data = self._base_data()
        data["event_type"] = "random_event_xyz"
        result = validate_intent_response(data)
        assert result.event_type is None


# ── Full Pipeline Tests (mocked provider) ─────────────────────────────────────

class TestCalendarPipeline:
    MOCK_RESPONSE = '{"source":"calendar","intent":"party","entities":[],"event_type":"birthday","people_count":15,"confidence":0.92}'

    def test_full_pipeline_calendar(self):
        with patch("api.services.context_service.get_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.extract_intent.return_value = self.MOCK_RESPONSE
            mock_provider.provider_name = "ollama"
            mock_provider.model_name = "qwen3:8b"
            mock_factory.return_value = mock_provider

            from api.services.context_service import extract_from_calendar
            req = CalendarContextRequest(
                event_title="Birthday Party",
                event_description="15 guests expected",
            )
            result = extract_from_calendar(req)

        assert result.source == ContextSource.CALENDAR
        assert result.intent == ShoppingIntent.PARTY
        assert result.event_type == EventType.BIRTHDAY
        assert result.people_count == 15
        assert result.confidence == 0.92

    def test_pipeline_raises_after_max_retries(self):
        with patch("api.services.context_service.get_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.extract_intent.return_value = "not json at all"
            mock_provider.provider_name = "ollama"
            mock_provider.model_name = "qwen3:8b"
            mock_factory.return_value = mock_provider

            from api.services.context_service import (
                extract_from_calendar,
                ContextExtractionError,
            )
            req = CalendarContextRequest(event_title="Test Event")
            with pytest.raises(ContextExtractionError):
                extract_from_calendar(req)
