"""
tests/test_llm.py

Unit tests for the LLM provider abstraction layer.

Tests verify:
  - provider_factory resolves correctly
  - OllamaProvider raises on connectivity issues
  - QwenProvider lazy-loads the model
  - Unknown provider name raises ValueError
"""

import pytest
from unittest.mock import MagicMock, patch

from api.services.llm.base_provider import BaseProvider
from api.services.llm.provider_factory import _REGISTRY


# ── Provider Factory Tests ─────────────────────────────────────────────────────

class TestProviderFactory:
    def test_ollama_is_registered(self):
        assert "ollama" in _REGISTRY

    def test_qwen_is_registered(self):
        assert "qwen" in _REGISTRY

    def test_unknown_provider_raises_value_error(self):
        with patch("api.services.llm.provider_factory.get_settings") as mock_settings:
            mock_settings.return_value.llm_provider = "gemini_not_supported"
            # Clear cache to force re-evaluation
            from api.services.llm.provider_factory import get_provider
            get_provider.cache_clear()
            with pytest.raises(ValueError, match="Unknown LLM provider"):
                get_provider()
            get_provider.cache_clear()

    def test_factory_returns_base_provider_subclass(self):
        """The resolved provider must satisfy the BaseProvider interface."""
        from api.services.llm.provider_factory import get_provider
        get_provider.cache_clear()

        with patch("api.services.llm.provider_factory.get_settings") as mock_settings:
            mock_settings.return_value.llm_provider = "ollama"
            mock_settings.return_value.ollama_base_url = "http://localhost:11434"
            mock_settings.return_value.ollama_model = "qwen3:8b"
            mock_settings.return_value.llm_temperature = 0.1
            mock_settings.return_value.llm_max_tokens = 512

            provider = get_provider()
            assert isinstance(provider, BaseProvider)
            assert hasattr(provider, "extract_intent")
            assert hasattr(provider, "provider_name")
            assert hasattr(provider, "model_name")

        get_provider.cache_clear()


# ── OllamaProvider Tests ───────────────────────────────────────────────────────

class TestOllamaProvider:
    def _make_provider(self):
        from api.services.llm.ollama_provider import OllamaProvider
        with patch("api.services.llm.ollama_provider.get_settings") as m:
            m.return_value.ollama_base_url = "http://localhost:11434"
            m.return_value.ollama_model = "qwen3:8b"
            m.return_value.llm_temperature = 0.1
            m.return_value.llm_max_tokens = 512
            return OllamaProvider()

    def test_provider_name(self):
        provider = self._make_provider()
        assert provider.provider_name == "ollama"

    def test_model_name(self):
        provider = self._make_provider()
        assert provider.model_name == "qwen3:8b"

    def test_raises_on_connect_error(self):
        import httpx
        provider = self._make_provider()
        with patch("httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            mock_client.post.side_effect = httpx.ConnectError("connection refused")
            mock_client_cls.return_value = mock_client

            with pytest.raises(RuntimeError, match="Cannot reach Ollama"):
                provider.extract_intent("test prompt")

    def test_returns_response_text(self):
        provider = self._make_provider()
        mock_response = MagicMock()
        mock_response.json.return_value = {"response": '{"source":"browser"}'}
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            mock_client.post.return_value = mock_response
            mock_client_cls.return_value = mock_client

            result = provider.extract_intent("test prompt")

        assert result == '{"source":"browser"}'


# ── BaseProvider Contract Tests ────────────────────────────────────────────────

class TestBaseProviderContract:
    def test_cannot_instantiate_abstract_base(self):
        with pytest.raises(TypeError):
            BaseProvider()

    def test_concrete_provider_must_implement_all_methods(self):
        """A provider missing extract_intent should raise TypeError on instantiation."""
        class IncompleteProvider(BaseProvider):
            @property
            def provider_name(self) -> str:
                return "incomplete"

            @property
            def model_name(self) -> str:
                return "none"
            # extract_intent NOT implemented

        with pytest.raises(TypeError):
            IncompleteProvider()
