"""
api/services/llm/base_provider.py

Abstract base class for all LLM providers.

RULE: The rest of the application MUST interact with LLMs exclusively
through this interface. No provider-specific code should leak outside
the services/llm/ package.
"""

from abc import ABC, abstractmethod


class BaseProvider(ABC):
    """
    Contract that every LLM provider must satisfy.

    Implementing a new provider (e.g. Phi, Gemma, Mistral):
      1. Create a new file: services/llm/<name>_provider.py
      2. Subclass BaseProvider and implement extract_intent()
      3. Register the provider in provider_factory.py
    """

    @abstractmethod
    def extract_intent(self, context: str) -> str:
        """
        Send the fully-rendered prompt to the model and return its raw text output.

        Args:
            context: The complete prompt string (system + user), already assembled
                     by the caller (context_service or extractor).

        Returns:
            Raw string response from the model. The caller (validation layer)
            is responsible for parsing and validating this text as JSON.

        Raises:
            RuntimeError: If the provider encounters an unrecoverable error
                          (e.g., the Ollama server is unreachable).
        """
        ...

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable provider identifier (e.g., 'ollama', 'qwen')."""
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Active model tag / path (e.g., 'qwen3:8b')."""
        ...
