"""Asset provenance and licensing tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from datetime import datetime
from uuid import uuid4
from pathlib import Path

from .manager import AssetMetadata, AssetInstance


@dataclass
class AssetProvenance:
    """Complete provenance record for an asset."""
    provenance_id: str = field(default_factory=lambda: str(uuid4()))
    asset_id: str = ""
    instance_ids: list[str] = field(default_factory=list)
    license: str = ""
    license_url: str = ""
    author: str = ""
    author_url: str = ""
    source_url: str = ""
    acquisition_date: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    acquisition_method: str = "download"  # download, purchase, created, gifted
    cost: float = 0.0
    currency: str = "USD"
    usage_rights: list[str] = field(default_factory=list)  # commercial, modification, redistribution
    restrictions: list[str] = field(default_factory=list)
    attribution_required: bool = True
    attribution_text: str = ""
    verified: bool = False
    verified_at: str | None = None
    verified_by: str = ""
    notes: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "provenance_id": self.provenance_id,
            "asset_id": self.asset_id,
            "instance_ids": self.instance_ids,
            "license": self.license,
            "license_url": self.license_url,
            "author": self.author,
            "author_url": self.author_url,
            "source_url": self.source_url,
            "acquisition_date": self.acquisition_date,
            "acquisition_method": self.acquisition_method,
            "cost": self.cost,
            "currency": self.currency,
            "usage_rights": self.usage_rights,
            "restrictions": self.restrictions,
            "attribution_required": self.attribution_required,
            "attribution_text": self.attribution_text,
            "verified": self.verified,
            "verified_at": self.verified_at,
            "verified_by": self.verified_by,
            "notes": self.notes,
        }


@dataclass
class LicenseInfo:
    """Standard license information."""
    spdx_id: str = ""
    name: str = ""
    url: str = ""
    commercial_use: bool = False
    modification: bool = False
    redistribution: bool = False
    attribution_required: bool = True
    share_alike: bool = False


# Common license database
COMMON_LICENSES = {
    "CC0-1.0": LicenseInfo(
        spdx_id="CC0-1.0",
        name="Creative Commons Zero v1.0 Universal",
        url="https://creativecommons.org/publicdomain/zero/1.0/",
        commercial_use=True,
        modification=True,
        redistribution=True,
        attribution_required=False,
    ),
    "CC-BY-4.0": LicenseInfo(
        spdx_id="CC-BY-4.0",
        name="Creative Commons Attribution 4.0 International",
        url="https://creativecommons.org/licenses/by/4.0/",
        commercial_use=True,
        modification=True,
        redistribution=True,
        attribution_required=True,
    ),
    "CC-BY-SA-4.0": LicenseInfo(
        spdx_id="CC-BY-SA-4.0",
        name="Creative Commons Attribution-ShareAlike 4.0 International",
        url="https://creativecommons.org/licenses/by-sa/4.0/",
        commercial_use=True,
        modification=True,
        redistribution=True,
        attribution_required=True,
        share_alike=True,
    ),
    "GPL-3.0": LicenseInfo(
        spdx_id="GPL-3.0",
        name="GNU General Public License v3.0",
        url="https://www.gnu.org/licenses/gpl-3.0.html",
        commercial_use=True,
        modification=True,
        redistribution=True,
        attribution_required=True,
        share_alike=True,
    ),
    "MIT": LicenseInfo(
        spdx_id="MIT",
        name="MIT License",
        url="https://opensource.org/licenses/MIT",
        commercial_use=True,
        modification=True,
        redistribution=True,
        attribution_required=True,
    ),
    "Proprietary": LicenseInfo(
        spdx_id="Proprietary",
        name="Proprietary/Commercial License",
        url="",
        commercial_use=False,
        modification=False,
        redistribution=False,
        attribution_required=True,
    ),
}


class ProvenanceManager:
    """Manages asset provenance records."""
    
    def __init__(self):
        self._records: dict[str, AssetProvenance] = {}
    
    def create_provenance(self, asset_id: str, license: str = "",
                          author: str = "", source_url: str = "",
                          cost: float = 0.0, **kwargs) -> AssetProvenance:
        """Create provenance record for an asset."""
        provenance = AssetProvenance(
            asset_id=asset_id,
            license=license,
            author=author,
            source_url=source_url,
            cost=cost,
            **kwargs
        )
        self._records[provenance.provenance_id] = provenance
        return provenance
    
    def get_provenance(self, provenance_id: str) -> AssetProvenance | None:
        return self._records.get(provenance_id)
    
    def get_for_asset(self, asset_id: str) -> AssetProvenance | None:
        for prov in self._records.values():
            if prov.asset_id == asset_id:
                return prov
        return None
    
    def add_instance(self, provenance_id: str, instance_id: str) -> bool:
        """Link an instance to provenance."""
        if provenance_id in self._records:
            if instance_id not in self._records[provenance_id].instance_ids:
                self._records[provenance_id].instance_ids.append(instance_id)
            return True
        return False
    
    def verify_license(self, provenance_id: str, verified_by: str) -> bool:
        """Mark license as verified."""
        if provenance_id in self._records:
            prov = self._records[provenance_id]
            prov.verified = True
            prov.verified_at = datetime.utcnow().isoformat() + "Z"
            prov.verified_by = verified_by
            return True
        return False
    
    def check_commercial_use(self, asset_id: str) -> tuple[bool, str]:
        """Check if asset can be used commercially."""
        prov = self.get_for_asset(asset_id)
        if not prov:
            return False, "No provenance record"
        
        license_info = COMMON_LICENSES.get(prov.license)
        if license_info:
            if license_info.commercial_use:
                return True, f"License {prov.license} permits commercial use"
            else:
                return False, f"License {prov.license} does not permit commercial use"
        
        return False, f"Unknown license: {prov.license}"
    
    def check_redistribution(self, asset_id: str) -> tuple[bool, str]:
        """Check if asset can be redistributed."""
        prov = self.get_for_asset(asset_id)
        if not prov:
            return False, "No provenance record"
        
        license_info = COMMON_LICENSES.get(prov.license)
        if license_info:
            if license_info.redistribution:
                return True, f"License {prov.license} permits redistribution"
            else:
                return False, f"License {prov.license} does not permit redistribution"
        
        return False, f"Unknown license: {prov.license}"
    
    def get_attribution(self, asset_id: str) -> str:
        """Get required attribution text."""
        prov = self.get_for_asset(asset_id)
        if not prov:
            return "Unknown asset"
        
        if prov.attribution_text:
            return prov.attribution_text
        
        license_info = COMMON_LICENSES.get(prov.license)
        if license_info and license_info.attribution_required:
            return f"Asset by {prov.author or 'unknown'} licensed under {prov.license}"
        
        return ""


class AssetRegistry:
    """Registry of all assets with provenance."""
    
    def __init__(self, provenance_manager: ProvenanceManager):
        self.provenance = provenance_manager
    
    def register_asset(self, asset_metadata: Any, license: str = "",
                       author: str = "", source_url: str = "",
                       cost: float = 0.0, **kwargs) -> AssetProvenance:
        """Register asset with provenance."""
        return self.provenance.create_provenance(
            asset_id=asset_metadata.asset_id,
            license=license,
            author=author,
            source_url=source_url,
            cost=cost,
            **kwargs
        )
    
    def get_asset_provenance(self, asset_id: str) -> AssetProvenance | None:
        return self.provenance.get_for_asset(asset_id)
    
    def verify_all_licenses(self) -> list[tuple[str, bool, str]]:
        """Verify all asset licenses."""
        results = []
        for prov in self.provenance._records.values():
            can_use, msg = self.provenance.check_commercial_use(prov.asset_id)
            results.append((prov.asset_id, can_use, msg))
        return results
    
    def generate_attribution_report(self) -> str:
        """Generate attribution report for all assets."""
        lines = ["# Asset Attribution Report", ""]
        for prov in self.provenance._records.values():
            attr = self.provenance.get_attribution(prov.asset_id)
            lines.append(f"## Asset: {prov.asset_id}")
            lines.append(f"Attribution: {attr}")
            lines.append("")
        return "\n".join(lines)


def create_provenance_manager() -> ProvenanceManager:
    """Factory function to create a ProvenanceManager."""
    return ProvenanceManager()