"""AI provider adapters for multiple AI services."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Type, AsyncIterator
from pydantic import BaseModel
import json


class AIProvider(ABC):
    """Abstract base class for AI providers."""
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier."""
        pass
    
    @property
    @abstractmethod
    def model_name(self) -> str:
        """Model identifier."""
        pass
    
    @abstractmethod
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        """Complete a prompt with structured output."""
        pass
    
    @abstractmethod
    def stream(self, prompt: str) -> AsyncIterator[str]:
        """Stream completion tokens."""
        pass
    
    @abstractmethod
    def validate_credentials(self) -> bool:
        """Validate API credentials."""
        pass
    
    @abstractmethod
    def get_model_info(self) -> dict[str, Any]:
        """Get model information."""
        pass


class AIProviderRegistry:
    """Registry for AI providers."""
    
    def __init__(self):
        self._providers: dict[str, AIProvider] = {}
    
    def register(self, provider: AIProvider) -> None:
        """Register a provider."""
        self._providers[provider.provider_name] = provider
    
    def unregister(self, name: str) -> bool:
        """Unregister a provider."""
        if name in self._providers:
            del self._providers[name]
            return True
        return False
    
    def get(self, name: str) -> AIProvider | None:
        """Get provider by name."""
        return self._providers.get(name)
    
    def list_providers(self) -> list[str]:
        """List all registered providers."""
        return list(self._providers.keys())
    
    def get_default(self) -> AIProvider | None:
        """Get default provider (first registered)."""
        if self._providers:
            return next(iter(self._providers.values()))
        return None


# Global registry
provider_registry = AIProviderRegistry()


# =============================================================================
# Provider Implementations (Stubs - to be implemented with actual APIs)
# =============================================================================

class BaseHTTPProvider(AIProvider):
    """Base class for HTTP-based AI providers."""
    
    def __init__(self, api_key: str, base_url: str, model: str):
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
    
    @property
    def provider_name(self) -> str:
        return self.__class__.__name__.lower().replace("provider", "")
    
    @property
    def model_name(self) -> str:
        return self._model
    
    def validate_credentials(self) -> bool:
        """Validate API key by making a test request."""
        # Implementation would make a minimal API call
        return bool(self._api_key)
    
    def get_model_info(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self._model,
            "base_url": self._base_url,
        }
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        """Complete with structured output."""
        # Implementation would call API with schema enforcement
        raise NotImplementedError("Subclass must implement")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        """Stream completion."""
        raise NotImplementedError("Subclass must implement")


class MistralProvider(BaseHTTPProvider):
    """Mistral AI provider."""
    
    def __init__(self, api_key: str, model: str = "mistral-large-latest"):
        super().__init__(api_key, "https://api.mistral.ai/v1", model)
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        # TODO: Implement actual Mistral API call
        raise NotImplementedError("Mistral API integration pending")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        # TODO: Implement streaming
        raise NotImplementedError("Mistral streaming not implemented")


class NVIDIAProvider(BaseHTTPProvider):
    """NVIDIA AI endpoints provider."""
    
    def __init__(self, api_key: str, model: str = "nemotron-3-ultra"):
        super().__init__(api_key, "https://integrate.api.nvidia.com/v1", model)
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        # TODO: Implement actual NVIDIA API call
        raise NotImplementedError("NVIDIA API integration pending")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        raise NotImplementedError("NVIDIA streaming not implemented")


class FLUXProvider(BaseHTTPProvider):
    """FLUX image generation provider."""
    
    def __init__(self, api_key: str, model: str = "flux-1.1-pro"):
        super().__init__(api_key, "https://api.bfl.ml/v1", model)
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        # FLUX is for image generation, not text completion
        raise NotImplementedError("FLUX is for image generation")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        raise NotImplementedError("FLUX streaming not implemented")
    
    def generate_image(self, prompt: str, **kwargs) -> bytes:
        # TODO: Implement FLUX image generation
        raise NotImplementedError("FLUX image generation pending")


class TRELLISProvider(BaseHTTPProvider):
    """Microsoft TRELLIS 3D generation provider."""
    
    def __init__(self, api_key: str, model: str = "trellis-3d"):
        super().__init__(api_key, "https://api.microsoft.com/v1", model)
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        raise NotImplementedError("TRELLIS is for 3D generation")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        raise NotImplementedError("TRELLIS streaming not implemented")
    
    def generate_3d(self, prompt: str, **kwargs) -> bytes:
        # TODO: Implement TRELLIS 3D generation
        raise NotImplementedError("TRELLIS 3D generation pending")


class LocalOllamaProvider(AIProvider):
    """Local Ollama provider for offline AI."""
    
    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.1"):
        self._base_url = base_url
        self._model = model
    
    @property
    def provider_name(self) -> str:
        return "ollama"
    
    @property
    def model_name(self) -> str:
        return self._model
    
    def validate_credentials(self) -> bool:
        # Check if Ollama is running
        try:
            import requests
            resp = requests.get(f"{self._base_url}/api/tags", timeout=2)
            return resp.status_code == 200
        except Exception:
            return False
    
    def get_model_info(self) -> dict[str, Any]:
        return {
            "provider": "ollama",
            "model": self._model,
            "base_url": self._base_url,
            "local": True,
        }
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        # TODO: Implement Ollama API call
        raise NotImplementedError("Ollama integration pending")
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        raise NotImplementedError("Ollama streaming not implemented")


# =============================================================================
# Provider Factory
# =============================================================================

def create_provider(provider_type: str, **kwargs) -> AIProvider:
    """Factory function to create providers."""
    providers = {
        "mistral": MistralProvider,
        "nvidia": NVIDIAProvider,
        "flux": FLUXProvider,
        "trellis": TRELLISProvider,
        "ollama": LocalOllamaProvider,
    }
    
    if provider_type not in providers:
        raise ValueError(f"Unknown provider: {provider_type}. Available: {list(providers.keys())}")
    
    return providers[provider_type](**kwargs)


def register_default_providers(config: dict[str, dict]) -> None:
    """Register providers from configuration."""
    for name, cfg in config.items():
        if cfg.get("enabled", False):
            try:
                provider = create_provider(name, **cfg.get("params", {}))
                provider_registry.register(provider)
            except Exception as e:
                print(f"Failed to register provider {name}: {e}")