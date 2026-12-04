"""Mock AI provider for offline development and testing."""

from __future__ import annotations

from typing import Any, Type, AsyncIterator
from pydantic import BaseModel

from .providers import AIProvider


class MockAIProvider(AIProvider):
    """Mock AI provider that returns deterministic responses for testing."""
    
    def __init__(self, delay_ms: int = 0):
        self._delay_ms = delay_ms
        self._call_count = 0
    
    @property
    def provider_name(self) -> str:
        return "mock"
    
    @property
    def model_name(self) -> str:
        return "mock-v1"
    
    def validate_credentials(self) -> bool:
        return True
    
    def get_model_info(self) -> dict[str, Any]:
        return {
            "provider": "mock",
            "model": "mock-v1",
            "offline": True,
            "deterministic": True,
        }
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        """Return mock structured response based on schema."""
        self._call_count += 1
        
        if self._delay_ms > 0:
            import time
            time.sleep(self._delay_ms / 1000.0)
        
        # Generate mock response based on schema
        if isinstance(schema, type) and issubclass(schema, BaseModel):
            return self._mock_pydantic_response(schema)
        elif isinstance(schema, dict):
            return self._mock_dict_response(schema)
        else:
            return {"mock": True, "prompt_length": len(prompt)}
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        """Mock streaming - yields complete response at once."""
        async def _stream():
            response = self.complete(prompt, {})
            yield str(response)
        return _stream()
    
    def _mock_pydantic_response(self, model_class: Type[BaseModel]) -> BaseModel:
        """Generate mock response for Pydantic model."""
        # Get field definitions
        fields = model_class.model_fields
        mock_data = {}
        
        for field_name, field_info in fields.items():
            mock_data[field_name] = self._mock_field_value(field_info)
        
        return model_class(**mock_data)
    
    def _mock_dict_response(self, schema: dict) -> dict:
        """Generate mock response for dict schema."""
        if schema.get("type") == "object":
            props = schema.get("properties", {})
            mock_data = {}
            for prop_name, prop_schema in props.items():
                mock_data[prop_name] = self._mock_from_schema(prop_schema)
            return mock_data
        return {"mock": True}
    
    def _mock_field_value(self, field_info: Any) -> Any:
        """Generate mock value for a Pydantic field."""
        annotation = field_info.annotation
        if annotation is None:
            return "mock"
        
        # Handle basic types
        if annotation == str:
            return f"mock_{field_info.name}"
        elif annotation == int:
            return 42
        elif annotation == float:
            return 3.14
        elif annotation == bool:
            return True
        elif hasattr(annotation, '__origin__'):
            # Handle generics like list, dict, Optional
            origin = annotation.__origin__
            if origin == list:
                return [self._mock_field_value(type('F', (), {'annotation': annotation.__args__[0]})())]
            elif origin == dict:
                return {"mock_key": "mock_value"}
        
        return "mock"
    
    def _mock_from_schema(self, schema: dict) -> Any:
        """Generate mock value from JSON schema."""
        schema_type = schema.get("type", "string")
        
        if schema_type == "string":
            return "mock_string"
        elif schema_type == "integer":
            return 42
        elif schema_type == "number":
            return 3.14
        elif schema_type == "boolean":
            return True
        elif schema_type == "array":
            items = schema.get("items", {})
            return [self._mock_from_schema(items)]
        elif schema_type == "object":
            props = schema.get("properties", {})
            return {k: self._mock_from_schema(v) for k, v in props.items()}
        
        return "mock"


class MockVisionProvider(AIProvider):
    """Mock vision/image generation provider."""
    
    @property
    def provider_name(self) -> str:
        return "mock_vision"
    
    @property
    def model_name(self) -> str:
        return "mock-flux"
    
    def validate_credentials(self) -> bool:
        return True
    
    def get_model_info(self) -> dict[str, Any]:
        return {"provider": "mock_vision", "model": "mock-flux", "offline": True}
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        return {
            "image_url": "mock://generated-image.png",
            "prompt": prompt,
            "width": 1024,
            "height": 768,
        }
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        async def _stream():
            yield '{"image_url": "mock://generated-image.png"}'
        return _stream()
    
    def generate_image(self, prompt: str, **kwargs) -> bytes:
        # Return minimal PNG bytes (1x1 transparent)
        return b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\xf8\x0f\x00\x01\x01\x01\x00\x00\x00\x00IEND\xaeB`\x82'


class Mock3DProvider(AIProvider):
    """Mock 3D generation provider."""
    
    @property
    def provider_name(self) -> str:
        return "mock_3d"
    
    @property
    def model_name(self) -> str:
        return "mock-trellis"
    
    def validate_credentials(self) -> bool:
        return True
    
    def get_model_info(self) -> dict[str, Any]:
        return {"provider": "mock_3d", "model": "mock-trellis", "offline": True}
    
    def complete(self, prompt: str, schema: Type[BaseModel] | dict) -> BaseModel | dict:
        return {
            "model_url": "mock://generated-model.glb",
            "prompt": prompt,
            "format": "glb",
        }
    
    def stream(self, prompt: str) -> AsyncIterator[str]:
        async def _stream():
            yield '{"model_url": "mock://generated-model.glb"}'
        return _stream()
    
    def generate_3d(self, prompt: str, **kwargs) -> bytes:
        # Return minimal GLB header
        return b'gltf\x02\x00\x00\x00' + b'\x00' * 100


def create_mock_provider(provider_type: str = "text") -> AIProvider:
    """Factory for mock providers."""
    providers = {
        "text": MockAIProvider,
        "vision": MockVisionProvider,
        "3d": Mock3DProvider,
    }
    return providers.get(provider_type, MockAIProvider)()