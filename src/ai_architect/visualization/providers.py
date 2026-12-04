"""Visualization provider adapters."""

from __future__ import annotations

from typing import Any, AsyncIterator
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from .prompts import VisualizationPrompt, VisualizationType, VisualizationStyle


@dataclass
class VisualizationResult:
    """Result of visualization generation."""
    result_id: str
    prompt: VisualizationPrompt
    image_path: Path | None = None
    image_url: str | None = None
    success: bool = True
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class VisualizationProvider(ABC):
    """Abstract base for visualization providers."""
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass
    
    @property
    @abstractmethod
    def supported_types(self) -> list[VisualizationType]:
        pass
    
    @property
    @abstractmethod
    def supported_styles(self) -> list[VisualizationStyle]:
        pass
    
    @abstractmethod
    def generate(self, prompt: VisualizationPrompt, output_path: Path) -> VisualizationResult:
        pass
    
    @abstractmethod
    def generate_async(self, prompt: VisualizationPrompt) -> AsyncIterator[VisualizationResult]:
        pass
    
    @abstractmethod
    def validate_credentials(self) -> bool:
        pass


class VisualizationProviderRegistry:
    """Registry for visualization providers."""
    
    def __init__(self):
        self._providers: dict[str, VisualizationProvider] = {}
    
    def register(self, provider: VisualizationProvider) -> None:
        self._providers[provider.provider_name] = provider
    
    def get(self, name: str) -> VisualizationProvider | None:
        return self._providers.get(name)
    
    def list_providers(self) -> list[str]:
        return list(self._providers.keys())
    
    def get_for_type(self, viz_type: VisualizationType) -> list[VisualizationProvider]:
        return [p for p in self._providers.values() if viz_type in p.supported_types]


# =============================================================================
# Provider Stubs
# =============================================================================

class FLUXProvider(VisualizationProvider):
    """FLUX image generation provider."""
    
    def __init__(self, api_key: str):
        self._api_key = api_key
    
    @property
    def provider_name(self) -> str:
        return "flux"
    
    @property
    def supported_types(self) -> list[VisualizationType]:
        return [VisualizationType.EXTERIOR, VisualizationType.INTERIOR, 
                VisualizationType.AERIAL, VisualizationType.RENDER]
    
    @property
    def supported_styles(self) -> list[VisualizationStyle]:
        return [VisualizationStyle.PHOTOREALISTIC, VisualizationStyle.ARTISTIC]
    
    def generate(self, prompt: VisualizationPrompt, output_path: Path) -> VisualizationResult:
        # TODO: Implement FLUX API call
        return VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="FLUX integration not implemented",
        )
    
    def generate_async(self, prompt: VisualizationPrompt) -> AsyncIterator[VisualizationResult]:
        yield VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="FLUX async not implemented",
        )
    
    def validate_credentials(self) -> bool:
        return bool(self._api_key)


class MistralVisionProvider(VisualizationProvider):
    """Mistral vision provider."""
    
    def __init__(self, api_key: str):
        self._api_key = api_key
    
    @property
    def provider_name(self) -> str:
        return "mistral_vision"
    
    @property
    def supported_types(self) -> list[VisualizationType]:
        return [VisualizationType.EXTERIOR, VisualizationType.INTERIOR, 
                VisualizationType.CONCEPT]
    
    @property
    def supported_styles(self) -> list[VisualizationStyle]:
        return [VisualizationStyle.PHOTOREALISTIC, VisualizationStyle.SKETCH,
                VisualizationStyle.WATERCOLOR]
    
    def generate(self, prompt: VisualizationPrompt, output_path: Path) -> VisualizationResult:
        # TODO: Implement
        return VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="Mistral vision not implemented",
        )
    
    def generate_async(self, prompt: VisualizationPrompt) -> AsyncIterator[VisualizationResult]:
        yield VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="Not implemented",
        )
    
    def validate_credentials(self) -> bool:
        return bool(self._api_key)


class LocalStableDiffusionProvider(VisualizationProvider):
    """Local Stable Diffusion provider (via Automatic1111 or ComfyUI)."""
    
    def __init__(self, base_url: str = "http://localhost:7860"):
        self._base_url = base_url
    
    @property
    def provider_name(self) -> str:
        return "stable_diffusion_local"
    
    @property
    def supported_types(self) -> list[VisualizationType]:
        return list(VisualizationType)
    
    @property
    def supported_styles(self) -> list[VisualizationStyle]:
        return list(VisualizationStyle)
    
    def generate(self, prompt: VisualizationPrompt, output_path: Path) -> VisualizationResult:
        # TODO: Implement local SD API call
        return VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="Local SD not implemented",
        )
    
    def generate_async(self, prompt: VisualizationPrompt) -> AsyncIterator[VisualizationResult]:
        yield VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            success=False,
            error="Not implemented",
        )
    
    def validate_credentials(self) -> bool:
        # Check if local server is running
        try:
            import requests
            resp = requests.get(f"{self._base_url}/sdapi/v1/options", timeout=2)
            return resp.status_code == 200
        except Exception:
            return False


class MockVisualizationProvider(VisualizationProvider):
    """Mock provider for testing."""
    
    @property
    def provider_name(self) -> str:
        return "mock_viz"
    
    @property
    def supported_types(self) -> list[VisualizationType]:
        return list(VisualizationType)
    
    @property
    def supported_styles(self) -> list[VisualizationStyle]:
        return list(VisualizationStyle)
    
    def generate(self, prompt: VisualizationPrompt, output_path: Path) -> VisualizationResult:
        # Create placeholder image
        output_path.parent.mkdir(parents=True, exist_ok=True)
        # Write minimal PNG
        png_data = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\xf8\x0f\x00\x01\x01\x01\x00\x00\x00\x00IEND\xaeB`\x82'
        output_path.write_bytes(png_data)
        
        return VisualizationResult(
            result_id=str(uuid4()),
            prompt=prompt,
            image_path=output_path,
            success=True,
            metadata={"mock": True},
        )
    
    def generate_async(self, prompt: VisualizationPrompt) -> AsyncIterator[VisualizationResult]:
        async def _gen():
            yield VisualizationResult(
                result_id=str(uuid4()),
                prompt=prompt,
                success=True,
                metadata={"mock": True},
            )
        return _gen()
    
    def validate_credentials(self) -> bool:
        return True


# Global registry
visualization_provider_registry = VisualizationProviderRegistry()

# Register mock by default
visualization_provider_registry.register(MockVisualizationProvider())


def create_visualization_provider(provider_type: str, **kwargs) -> VisualizationProvider:
    """Factory for visualization providers."""
    providers = {
        "flux": FLUXProvider,
        "mistral": MistralVisionProvider,
        "stable_diffusion": LocalStableDiffusionProvider,
        "mock": MockVisualizationProvider,
    }
    
    if provider_type not in providers:
        raise ValueError(f"Unknown provider: {provider_type}")
    
    return providers[provider_type](**kwargs)