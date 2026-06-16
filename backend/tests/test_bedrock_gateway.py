"""tests/test_bedrock_gateway.py — unit and integration tests for the Bedrock adapter.

Unit tests   : use FakeGateway — offline, deterministic, always run.
Integration  : skipped unless AWS_REGION + AWS credentials are present in env.

Layout
------
TestFakeGatewayEmbed      — new embed() behaviour on FakeGateway
TestBedrockGatewayUnit    — BedrockGateway construction + interface contracts
                            (mocked boto3, no network)
TestBedrockGatewayLive    — skippable live Bedrock calls
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from app.ai.gateway import FakeGateway, LLMGateway, build_gateway


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _has_aws_creds() -> bool:
    """Return True when AWS credentials and region are available."""
    return bool(
        os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
    ) and bool(
        os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE")
    )


# ---------------------------------------------------------------------------
# FakeGateway.embed() — new behaviour, offline
# ---------------------------------------------------------------------------

class TestFakeGatewayEmbed:
    def test_default_stub_vector_is_non_empty(self) -> None:
        gw = FakeGateway()
        vec = gw.embed("hello world")
        assert isinstance(vec, list)
        assert len(vec) > 0

    def test_default_stub_is_deterministic(self) -> None:
        gw = FakeGateway()
        assert gw.embed("a") == gw.embed("b")  # same stub regardless of input

    def test_custom_embed_fixture_returned(self) -> None:
        fixture = [0.9, 0.8, 0.7, 0.6, 0.5]
        gw = FakeGateway(embed_fixture=fixture)
        assert gw.embed("anything") == fixture

    def test_embed_returns_a_copy(self) -> None:
        """Mutating the returned list must not change the fixture."""
        fixture = [1.0, 2.0, 3.0]
        gw = FakeGateway(embed_fixture=fixture)
        vec = gw.embed("x")
        vec[0] = 999.0
        assert gw.embed("x")[0] == 1.0  # fixture unchanged

    def test_embed_call_is_recorded(self) -> None:
        gw = FakeGateway()
        gw.embed("first call")
        gw.embed("second call")
        assert gw.embed_calls == ["first call", "second call"]

    def test_embed_calls_independent_from_json_calls(self) -> None:
        gw = FakeGateway(json_fixture={"k": "v"})
        gw.complete_json(system="s", user="u", schema={})
        gw.embed("text")
        assert len(gw.json_calls) == 1
        assert len(gw.embed_calls) == 1
        assert len(gw.text_calls) == 0

    def test_existing_complete_text_unaffected(self) -> None:
        gw = FakeGateway(text_fixture="hello", embed_fixture=[0.5])
        assert gw.complete_text("s", "u") == "hello"

    def test_existing_complete_json_unaffected(self) -> None:
        gw = FakeGateway(json_fixture={"key": "val"}, embed_fixture=[0.5])
        assert gw.complete_json("s", "u", {}) == {"key": "val"}

    def test_fake_gateway_is_llm_gateway_subclass(self) -> None:
        assert issubclass(FakeGateway, LLMGateway)

    def test_llm_gateway_base_embed_raises_not_implemented(self) -> None:
        """Non-embedding providers must raise NotImplementedError, not silently return."""
        # Use _AnthropicGateway as a representative non-embedding provider.
        # We can test the BASE class default by monkey-patching a minimal concrete.
        class _MinimalGateway(LLMGateway):
            def complete_json(self, system, user, schema): return {}
            def complete_text(self, system, user): return ""

        gw = _MinimalGateway()
        with pytest.raises(NotImplementedError):
            gw.embed("test")


# ---------------------------------------------------------------------------
# BedrockGateway construction and interface — mocked boto3
# ---------------------------------------------------------------------------

class TestBedrockGatewayUnit:
    """These tests import BedrockGateway and mock out boto3 so no AWS calls are made."""

    def _make_gateway(self, **kwargs):
        """Construct BedrockGateway with boto3 mocked out."""
        from app.ai.providers.bedrock import BedrockGateway
        with patch("boto3.client") as mock_client:
            gw = BedrockGateway(**kwargs)
            gw._client = mock_client.return_value
        return gw

    def test_bedrock_gateway_is_llm_gateway_subclass(self) -> None:
        from app.ai.providers.bedrock import BedrockGateway
        assert issubclass(BedrockGateway, LLMGateway)

    def test_default_model_ids_used_when_not_set(self, monkeypatch) -> None:
        monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
        monkeypatch.delenv("BEDROCK_EMBEDDING_MODEL_ID", raising=False)
        gw = self._make_gateway()
        assert "nova" in gw._model_id.lower() or "amazon" in gw._model_id.lower()
        assert "titan" in gw._embedding_model_id.lower() or "embed" in gw._embedding_model_id.lower()

    def test_env_model_id_override(self, monkeypatch) -> None:
        monkeypatch.setenv("BEDROCK_MODEL_ID", "amazon.nova-pro-v1:0")
        gw = self._make_gateway()
        assert gw._model_id == "amazon.nova-pro-v1:0"

    def test_env_embedding_model_override(self, monkeypatch) -> None:
        monkeypatch.setenv("BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v1:0")
        gw = self._make_gateway()
        assert gw._embedding_model_id == "amazon.titan-embed-text-v1:0"

    def test_complete_text_calls_converse(self) -> None:
        gw = self._make_gateway()
        gw._client.converse.return_value = {
            "output": {"message": {"content": [{"text": "response text"}]}}
        }
        result = gw.complete_text(system="sys", user="user")
        assert result == "response text"
        gw._client.converse.assert_called_once()

    def test_complete_json_parses_json_response(self) -> None:
        gw = self._make_gateway()
        gw._client.converse.return_value = {
            "output": {"message": {"content": [{"text": '{"goal_type":"replacement"}'}]}}
        }
        result = gw.complete_json(system="s", user="u", schema={})
        assert result == {"goal_type": "replacement"}

    def test_complete_json_strips_code_fences(self) -> None:
        gw = self._make_gateway()
        gw._client.converse.return_value = {
            "output": {"message": {"content": [{"text": '```json\n{"k":"v"}\n```'}]}}
        }
        result = gw.complete_json(system="s", user="u", schema={})
        assert result == {"k": "v"}

    def test_embed_calls_invoke_model(self) -> None:
        gw = self._make_gateway()
        import io
        import json
        body_bytes = json.dumps({"embedding": [0.1, 0.2, 0.3]}).encode()
        gw._client.invoke_model.return_value = {"body": io.BytesIO(body_bytes)}

        vec = gw.embed("embed this text")
        assert vec == [0.1, 0.2, 0.3]
        gw._client.invoke_model.assert_called_once()
        call_kwargs = gw._client.invoke_model.call_args
        assert call_kwargs.kwargs["modelId"] == gw._embedding_model_id

    def test_embed_payload_contains_input_text(self) -> None:
        gw = self._make_gateway()
        import io
        import json as _json
        gw._client.invoke_model.return_value = {
            "body": io.BytesIO(_json.dumps({"embedding": [0.5]}).encode())
        }
        gw.embed("my query text")
        raw_body = gw._client.invoke_model.call_args.kwargs["body"]
        assert "my query text" in raw_body

    def test_converse_body_sets_temperature_zero(self) -> None:
        from app.ai.providers.bedrock import BedrockGateway
        body = BedrockGateway._build_converse_body("sys", "usr")
        assert body["inferenceConfig"]["temperature"] == 0.0

    def test_converse_body_structure(self) -> None:
        from app.ai.providers.bedrock import BedrockGateway
        body = BedrockGateway._build_converse_body("system text", "user text")
        assert body["system"] == [{"text": "system text"}]
        assert body["messages"][0]["role"] == "user"
        assert body["messages"][0]["content"][0]["text"] == "user text"


# ---------------------------------------------------------------------------
# build_gateway wiring — bedrock provider
# ---------------------------------------------------------------------------

class TestBuildGatewayBedrock:
    def test_build_gateway_bedrock_returns_bedrock_gateway(self, monkeypatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "bedrock")
        with patch("boto3.client"):
            gw = build_gateway(provider="bedrock")
        from app.ai.providers.bedrock import BedrockGateway
        assert isinstance(gw, BedrockGateway)

    def test_build_gateway_unknown_still_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
            build_gateway(provider="cohere", api_key="x")

    def test_build_gateway_fake_unaffected(self) -> None:
        gw = build_gateway(provider="fake")
        assert isinstance(gw, FakeGateway)

    def test_error_message_includes_bedrock(self) -> None:
        try:
            build_gateway(provider="xyz")
        except ValueError as e:
            assert "bedrock" in str(e).lower()


# ---------------------------------------------------------------------------
# Live integration tests — skipped unless AWS creds are present
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not _has_aws_creds(),
    reason="AWS credentials not present — skipping live Bedrock tests",
)
class TestBedrockGatewayLive:
    """These tests make real API calls to AWS Bedrock.

    They run ONLY when the following env vars are set:
      AWS_REGION (or AWS_DEFAULT_REGION)
      AWS_ACCESS_KEY_ID  (or AWS_PROFILE with valid credentials)
      AWS_SECRET_ACCESS_KEY

    They are excluded from the normal test suite and CI unless
    explicitly opted in.
    """

    @pytest.fixture(scope="class")
    def gw(self):
        from app.ai.providers.bedrock import BedrockGateway
        return BedrockGateway()

    def test_live_complete_text_returns_string(self, gw) -> None:
        result = gw.complete_text(
            system="You are a test assistant. Be very brief.",
            user="Reply with exactly the word PONG and nothing else.",
        )
        assert isinstance(result, str)
        assert len(result.strip()) > 0

    def test_live_complete_json_returns_dict(self, gw) -> None:
        result = gw.complete_json(
            system="Return a JSON object with one key.",
            user='Return exactly {"status": "ok"}',
            schema={"type": "object", "properties": {"status": {"type": "string"}}},
        )
        assert isinstance(result, dict)
        assert "status" in result

    def test_live_embed_returns_float_list(self, gw) -> None:
        vec = gw.embed("The quick brown fox jumps over the lazy dog")
        assert isinstance(vec, list)
        assert len(vec) >= 256, f"Expected ≥256 floats, got {len(vec)}"
        assert all(isinstance(v, float) for v in vec)

    def test_live_embed_deterministic_for_same_text(self, gw) -> None:
        vec1 = gw.embed("determinism test")
        vec2 = gw.embed("determinism test")
        assert vec1 == vec2

    def test_live_embed_different_texts_give_different_vectors(self, gw) -> None:
        vec1 = gw.embed("apple")
        vec2 = gw.embed("quantum physics")
        assert vec1 != vec2
