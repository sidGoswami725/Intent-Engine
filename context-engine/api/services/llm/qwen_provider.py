"""
api/services/llm/qwen_provider.py

LLM provider that runs a Qwen model locally via HuggingFace Transformers.

This provider loads the model weights directly — no external server needed.
It is useful when Ollama is not available or when running in a GPU environment.

Supported models (set QWEN_MODEL_NAME in .env):
  - Qwen/Qwen3-8B-Instruct        (recommended, requires ~16 GB RAM)
  - Qwen/Qwen3-4B-Instruct
  - Qwen/Qwen2.5-7B-Instruct
  - Any Qwen-compatible HuggingFace model ID

Device configuration (set QWEN_DEVICE in .env):
  - cpu    (default, no GPU required)
  - cuda   (NVIDIA GPU)
  - mps    (Apple Silicon)

IMPORTANT: Install additional deps when using this provider:
  pip install torch transformers accelerate
"""

from typing import TYPE_CHECKING

from api.services.llm.base_provider import BaseProvider
from api.utils.config import get_settings
from api.utils.logger import get_logger

if TYPE_CHECKING:
    pass

log = get_logger(__name__)


class QwenProvider(BaseProvider):
    """
    Runs a Qwen model locally using HuggingFace Transformers.

    Model weights are downloaded on first use (cached by HuggingFace).
    Subsequent starts load from the local cache (~/.cache/huggingface/).
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._model_name = self._settings.qwen_model_name
        self._device = self._settings.qwen_device
        self._temperature = self._settings.llm_temperature
        self._max_tokens = self._settings.llm_max_tokens

        # Lazy-load to avoid importing torch at startup (it's slow)
        self._tokenizer = None
        self._model = None

        log.info(
            "qwen_provider_initialised",
            model=self._model_name,
            device=self._device,
        )

    @property
    def provider_name(self) -> str:
        return "qwen"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _load_model(self) -> None:
        """Lazily load the model and tokenizer on first inference call."""
        if self._model is not None:
            return

        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer
            import torch
        except ImportError as exc:
            raise RuntimeError(
                "QwenProvider requires 'torch' and 'transformers'. "
                "Install with: pip install torch transformers accelerate"
            ) from exc

        log.info("qwen_model_loading", model=self._model_name, device=self._device)

        self._tokenizer = AutoTokenizer.from_pretrained(
            self._model_name,
            trust_remote_code=True,
        )
        self._model = AutoModelForCausalLM.from_pretrained(
            self._model_name,
            torch_dtype=torch.float16 if self._device != "cpu" else torch.float32,
            device_map=self._device,
            trust_remote_code=True,
        )

        log.info("qwen_model_loaded", model=self._model_name)

    def extract_intent(self, context: str) -> str:
        """
        Run inference locally and return raw model output.

        Args:
            context: Fully-rendered prompt string.

        Returns:
            Raw model output string (expected to be JSON).
        """
        self._load_model()

        import torch

        messages = [{"role": "user", "content": context}]

        text = self._tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

        inputs = self._tokenizer([text], return_tensors="pt").to(self._device)

        log.debug("qwen_inference_start", model=self._model_name)

        with torch.no_grad():
            output_ids = self._model.generate(
                **inputs,
                max_new_tokens=self._max_tokens,
                temperature=self._temperature,
                do_sample=self._temperature > 0,
                pad_token_id=self._tokenizer.eos_token_id,
            )

        # Decode only the newly generated tokens (exclude the prompt)
        generated = output_ids[0][inputs["input_ids"].shape[1]:]
        raw_output = self._tokenizer.decode(generated, skip_special_tokens=True)

        log.debug(
            "qwen_inference_done",
            model=self._model_name,
            output_length=len(raw_output),
        )

        return raw_output
