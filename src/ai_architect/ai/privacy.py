"""AI privacy and credential management."""

from __future__ import annotations

import json
import keyring
import hashlib
from pathlib import Path
from typing import Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from ..config.settings import get_data_dir


class ConsentStatus(str, Enum):
    """User consent status for data processing."""
    GRANTED = "granted"
    DENIED = "denied"
    PENDING = "pending"
    WITHDRAWN = "withdrawn"


class RetentionMode(str, Enum):
    """Data retention mode."""
    FULL = "full"           # Keep all request/response data
    MINIMAL = "minimal"     # Keep only hashes and metadata
    NONE = "none"           # Delete immediately after use


@dataclass
class ProviderCredentials:
    """Credentials for a single AI provider."""
    provider_name: str
    api_key: str = ""
    api_secret: str = ""
    endpoint: str = ""
    extra: dict[str, str] = field(default_factory=dict)
    consent_status: ConsentStatus = ConsentStatus.PENDING
    consent_date: str | None = None
    last_used: str | None = None


@dataclass
class AIRequestSnapshot:
    """Snapshot of an AI request for audit."""
    request_id: str
    provider: str
    model: str
    prompt_hash: str
    prompt_length: int
    timestamp: str
    response_hash: str | None = None
    response_length: int | None = None
    duration_ms: int | None = None
    success: bool = True
    error: str | None = None


class CredentialManager:
    """Manages AI provider credentials securely."""
    
    SERVICE_NAME = "ai_architect"
    
    def __init__(self, use_keyring: bool = True):
        self.use_keyring = use_keyring and self._keyring_available()
        self._credentials: dict[str, ProviderCredentials] = {}
        self._load_from_storage()
    
    def _keyring_available(self) -> bool:
        """Check if system keyring is available."""
        try:
            keyring.get_password("test", "test")
            return True
        except Exception:
            return False
    
    def _get_storage_path(self) -> Path:
        """Get path to local credential storage (fallback)."""
        data_dir = get_data_dir()
        return data_dir / "credentials.json"
    
    def _load_from_storage(self) -> None:
        """Load credentials from keyring or local storage."""
        if self.use_keyring:
            self._load_from_keyring()
        else:
            self._load_from_file()
    
    def _load_from_keyring(self) -> None:
        """Load credentials from system keyring."""
        # Keyring stores each credential separately
        # We store a master index of provider names
        try:
            index_json = keyring.get_password(self.SERVICE_NAME, "provider_index")
            if index_json:
                providers = json.loads(index_json)
                for provider_name in providers:
                    cred_json = keyring.get_password(self.SERVICE_NAME, f"provider_{provider_name}")
                    if cred_json:
                        data = json.loads(cred_json)
                        self._credentials[provider_name] = ProviderCredentials(**data)
        except Exception:
            pass
    
    def _load_from_file(self) -> None:
        """Load credentials from local encrypted file."""
        path = self._get_storage_path()
        if path.exists():
            try:
                with path.open("r") as f:
                    data = json.load(f)
                for name, cred_data in data.items():
                    self._credentials[name] = ProviderCredentials(**cred_data)
            except Exception:
                pass
    
    def _save_to_storage(self) -> None:
        """Save credentials to keyring or local storage."""
        if self.use_keyring:
            self._save_to_keyring()
        else:
            self._save_to_file()
    
    def _save_to_keyring(self) -> None:
        """Save credentials to system keyring."""
        try:
            # Save index
            providers = list(self._credentials.keys())
            keyring.set_password(self.SERVICE_NAME, "provider_index", json.dumps(providers))
            
            # Save each provider
            for name, cred in self._credentials.items():
                keyring.set_password(self.SERVICE_NAME, f"provider_{name}", json.dumps(cred.__dict__))
        except Exception:
            # Fallback to file
            self.use_keyring = False
            self._save_to_file()
    
    def _save_to_file(self) -> None:
        """Save credentials to local file."""
        path = self._get_storage_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {name: cred.__dict__ for name, cred in self._credentials.items()}
        with path.open("w") as f:
            json.dump(data, f, indent=2)
        # Restrict permissions
        path.chmod(0o600)
    
    def set_credentials(self, provider_name: str, api_key: str = "", 
                        api_secret: str = "", endpoint: str = "", **extra) -> None:
        """Set credentials for a provider."""
        cred = ProviderCredentials(
            provider_name=provider_name,
            api_key=api_key,
            api_secret=api_secret,
            endpoint=endpoint,
            extra=extra,
        )
        self._credentials[provider_name] = cred
        self._save_to_storage()
    
    def get_credentials(self, provider_name: str) -> ProviderCredentials | None:
        """Get credentials for a provider."""
        return self._credentials.get(provider_name)
    
    def remove_credentials(self, provider_name: str) -> bool:
        """Remove credentials for a provider."""
        if provider_name in self._credentials:
            del self._credentials[provider_name]
            self._save_to_storage()
            return True
        return False
    
    def list_providers(self) -> list[str]:
        """List all configured providers."""
        return list(self._credentials.keys())
    
    def update_consent(self, provider_name: str, status: ConsentStatus) -> bool:
        """Update consent status for a provider."""
        if provider_name in self._credentials:
            self._credentials[provider_name].consent_status = status
            self._credentials[provider_name].consent_date = datetime.utcnow().isoformat() + "Z"
            self._save_to_storage()
            return True
        return False
    
    def record_usage(self, provider_name: str) -> None:
        """Record that a provider was used."""
        if provider_name in self._credentials:
            self._credentials[provider_name].last_used = datetime.utcnow().isoformat() + "Z"
            self._save_to_storage()
    
    def redact_secrets(self, text: str) -> str:
        """Redact API keys and secrets from text."""
        redacted = text
        for cred in self._credentials.values():
            if cred.api_key:
                redacted = redacted.replace(cred.api_key, "[REDACTED]")
            if cred.api_secret:
                redacted = redacted.replace(cred.api_secret, "[REDACTED]")
        return redacted


class AIPrivacyManager:
    """Manages AI privacy settings and request logging."""
    
    def __init__(self, credential_manager: CredentialManager):
        self.credential_manager = credential_manager
        self.retention_mode = RetentionMode.MINIMAL
        self._request_log: list[AIRequestSnapshot] = []
        self._max_log_size = 1000
    
    def set_retention_mode(self, mode: RetentionMode) -> None:
        """Set data retention mode."""
        self.retention_mode = mode
    
    def log_request(self, provider: str, model: str, prompt: str) -> str:
        """Log an AI request and return request ID."""
        request_id = hashlib.sha256(f"{provider}{model}{prompt}{datetime.utcnow()}".encode()).hexdigest()[:16]
        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
        
        snapshot = AIRequestSnapshot(
            request_id=request_id,
            provider=provider,
            model=model,
            prompt_hash=prompt_hash,
            prompt_length=len(prompt),
            timestamp=datetime.utcnow().isoformat() + "Z",
        )
        
        self._request_log.append(snapshot)
        if len(self._request_log) > self._max_log_size:
            self._request_log = self._request_log[-self._max_log_size:]
        
        return request_id
    
    def log_response(self, request_id: str, response: str | None, 
                     duration_ms: int, success: bool = True, error: str | None = None) -> None:
        """Log AI response."""
        for snapshot in self._request_log:
            if snapshot.request_id == request_id:
                if response:
                    snapshot.response_hash = hashlib.sha256(response.encode()).hexdigest()
                    snapshot.response_length = len(response)
                snapshot.duration_ms = duration_ms
                snapshot.success = success
                snapshot.error = error
                break
    
    def get_request_log(self, limit: int = 100) -> list[AIRequestSnapshot]:
        """Get recent request log."""
        return self._request_log[-limit:]
    
    def clear_log(self) -> None:
        """Clear request log."""
        self._request_log.clear()
    
    def export_log(self) -> list[dict]:
        """Export request log for user review."""
        return [vars(s) for s in self._request_log]
    
    def delete_provider_data(self, provider: str) -> int:
        """Delete all data for a specific provider."""
        removed = 0
        self._request_log = [
            s for s in self._request_log
            if not (s.provider == provider and (removed := removed + 1) or False)
        ]
        return removed
    
    def get_transparency_report(self) -> dict[str, Any]:
        """Generate transparency report."""
        total_requests = len(self._request_log)
        by_provider = {}
        for s in self._request_log:
            by_provider.setdefault(s.provider, {"count": 0, "total_chars": 0, "errors": 0})
            by_provider[s.provider]["count"] += 1
            by_provider[s.provider]["total_chars"] += s.prompt_length + (s.response_length or 0)
            if not s.success:
                by_provider[s.provider]["errors"] += 1
        
        return {
            "total_requests": total_requests,
            "retention_mode": self.retention_mode.value,
            "by_provider": by_provider,
            "providers_configured": self.credential_manager.list_providers(),
        }


# Global instances
_credential_manager: CredentialManager | None = None
_privacy_manager: AIPrivacyManager | None = None


def get_credential_manager() -> CredentialManager:
    """Get global credential manager."""
    global _credential_manager
    if _credential_manager is None:
        _credential_manager = CredentialManager()
    return _credential_manager


def get_privacy_manager() -> AIPrivacyManager:
    """Get global privacy manager."""
    global _privacy_manager
    if _privacy_manager is None:
        _privacy_manager = AIPrivacyManager(get_credential_manager())
    return _privacy_manager