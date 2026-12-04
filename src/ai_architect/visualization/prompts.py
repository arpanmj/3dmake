"""Visualization prompt generation."""

from __future__ import annotations

from typing import Any
from dataclasses import dataclass, field
from enum import Enum

from ..core.entities import CAS, CGS


class VisualizationType(str, Enum):
    """Types of visualizations."""
    EXTERIOR = "exterior"
    INTERIOR = "interior"
    AERIAL = "aerial"
    SECTION = "section"
    AXONOMETRIC = "axonometric"
    RENDER = "render"
    CONCEPT = "concept"
    MATERIAL_BOARD = "material_board"


class VisualizationStyle(str, Enum):
    """Visualization styles."""
    PHOTOREALISTIC = "photorealistic"
    SKETCH = "sketch"
    WATERCOLOR = "watercolor"
    BLUEPRINT = "blueprint"
    ISOMETRIC = "isometric"
    MINIMALIST = "minimalist"
    ARTISTIC = "artistic"
    CONCEPT = "concept"


@dataclass
class VisualizationPrompt:
    """Complete visualization prompt."""
    prompt_id: str
    visualization_type: VisualizationType
    style: VisualizationStyle
    prompt_text: str
    negative_prompt: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    reference_images: list[str] = field(default_factory=list)
    seed: int | None = None


def build_exterior_prompt(cas: CAS, cgs: CGS | None, style: VisualizationStyle,
                          time_of_day: str = "day", season: str = "summer",
                          weather: str = "clear") -> VisualizationPrompt:
    """Build exterior visualization prompt."""
    
    # Extract building info
    building = cas.buildings[0] if cas.buildings else None
    footprint = building.footprint if building else None
    
    style_keywords = {
        VisualizationStyle.PHOTOREALISTIC: "photorealistic, architectural photography, 8k, highly detailed",
        VisualizationStyle.SKETCH: "architectural sketch, hand drawn, pencil, charcoal, loose lines",
        VisualizationStyle.WATERCOLOR: "watercolor painting, soft washes, architectural illustration",
        VisualizationStyle.BLUEPRINT: "blueprint style, technical drawing, white lines on blue background",
        VisualizationStyle.ISOMETRIC: "isometric view, 3d render, clean geometry",
        VisualizationStyle.MINIMALIST: "minimalist, clean lines, monochromatic, architectural diagram",
        VisualizationStyle.ARTISTIC: "artistic interpretation, expressive, atmospheric",
    }
    
    time_keywords = {
        "day": "bright daylight, clear shadows, sunny",
        "dawn": "golden hour, warm light, long shadows",
        "dusk": "blue hour, warm interior lights glowing, dramatic sky",
        "night": "night scene, exterior lighting, illuminated windows",
    }
    
    season_keywords = {
        "spring": "spring, flowering trees, green grass, fresh",
        "summer": "summer, lush vegetation, bright sun",
        "autumn": "autumn, golden leaves, warm colors",
        "winter": "winter, snow, bare trees, cold atmosphere",
    }
    
    weather_keywords = {
        "clear": "clear sky",
        "cloudy": "overcast, soft light",
        "rain": "rainy, wet surfaces, reflections",
        "fog": "foggy, mysterious atmosphere",
    }
    
    prompt_parts = [
        "Architectural exterior visualization",
        f"Building footprint: {footprint.width * 0.5 / 1000:.1f}m x {footprint.height * 0.5 / 1000:.1f}m" if footprint else "",
        f"Style: {style_keywords.get(style, '')}",
        f"Time: {time_keywords.get(time_of_day, '')}",
        f"Season: {season_keywords.get(season, '')}",
        f"Weather: {weather_keywords.get(weather, '')}",
        "High quality, professional architectural visualization",
    ]
    
    negative = "blurry, low quality, distorted, watermark, text, people, cars, clutter, messy"
    
    return VisualizationPrompt(
        prompt_id=f"ext_{style.value}_{time_of_day}",
        visualization_type=VisualizationType.EXTERIOR,
        style=style,
        prompt_text=", ".join(filter(None, prompt_parts)),
        negative_prompt=negative,
        parameters={
            "time_of_day": time_of_day,
            "season": season,
            "weather": weather,
            "aspect_ratio": "16:9",
        },
    )


def build_interior_prompt(cas: CAS, room_id: str, style: VisualizationStyle,
                          time_of_day: str = "day", lighting: str = "natural") -> VisualizationPrompt:
    """Build interior visualization prompt for specific room."""
    
    room = next((r for r in cas.rooms if r.id == room_id), None)
    if not room:
        raise ValueError(f"Room {room_id} not found")
    
    area_m2 = room.geometry.width * room.geometry.height * 0.25 / 1_000_000
    
    style_keywords = {
        VisualizationStyle.PHOTOREALISTIC: "photorealistic interior, architectural photography",
        VisualizationStyle.SKETCH: "interior sketch, hand drawn",
        VisualizationStyle.WATERCOLOR: "watercolor interior illustration",
        VisualizationStyle.MINIMALIST: "minimalist interior, clean",
        VisualizationStyle.ARTISTIC: "artistic interior, mood",
    }
    
    lighting_keywords = {
        "natural": "natural daylight, large windows",
        "artificial": "warm artificial lighting, cozy",
        "mixed": "mixed natural and artificial lighting",
        "dramatic": "dramatic lighting, strong contrasts",
    }
    
    finishes = ", ".join(f"{k}: {v}" for k, v in room.finishes.items())
    
    prompt_parts = [
        f"Interior visualization of {room.room_type}",
        f"Room: {room.name}, {area_m2:.1f} m²",
        f"Finishes: {finishes}" if finishes else "",
        f"Style: {style_keywords.get(style, '')}",
        f"Lighting: {lighting_keywords.get(lighting, '')}",
        "High quality architectural interior visualization",
    ]
    
    negative = "blurry, low quality, distorted, watermark, text, clutter, messy, unrealistic proportions"
    
    return VisualizationPrompt(
        prompt_id=f"int_{room_id}_{style.value}",
        visualization_type=VisualizationType.INTERIOR,
        style=style,
        prompt_text=", ".join(filter(None, prompt_parts)),
        negative_prompt=negative,
        parameters={
            "room_id": room_id,
            "room_type": room.room_type,
            "area_m2": area_m2,
            "lighting": lighting,
        },
    )


def build_concept_prompt(cas: CAS, concept_description: str, 
                         style: VisualizationStyle = VisualizationStyle.CONCEPT) -> VisualizationPrompt:
    """Build conceptual design visualization prompt."""
    
    prompt_parts = [
        "Architectural concept visualization",
        f"Concept: {concept_description}",
        f"Style: {style.value}",
        "Conceptual, diagrammatic, expressive",
    ]
    
    negative = "photorealistic, detailed, construction details, dimensions, text"
    
    return VisualizationPrompt(
        prompt_id=f"concept_{style.value}",
        visualization_type=VisualizationType.CONCEPT,
        style=style,
        prompt_text=", ".join(prompt_parts),
        negative_prompt=negative,
        parameters={"concept": concept_description},
    )


def build_material_board_prompt(cas: CAS, room_ids: list[str] | None = None) -> VisualizationPrompt:
    """Build material board visualization prompt."""
    
    rooms = cas.rooms
    if room_ids:
        rooms = [r for r in cas.rooms if r.id in room_ids]
    
    materials = []
    for room in rooms:
        for finish_type, material in room.finishes.items():
            materials.append(f"{room.name} {finish_type}: {material}")
    
    prompt_parts = [
        "Architectural material board",
        "Materials and finishes palette",
        "; ".join(materials) if materials else "Various architectural materials",
        "Clean layout, professional presentation",
    ]
    
    negative = "cluttered, messy, low resolution, watermark"
    
    return VisualizationPrompt(
        prompt_id="material_board",
        visualization_type=VisualizationType.MATERIAL_BOARD,
        style=VisualizationStyle.MINIMALIST,
        prompt_text=", ".join(prompt_parts),
        negative_prompt=negative,
        parameters={"rooms": [r.id for r in rooms]},
    )


def generate_view_list(cas: CAS) -> list[dict]:
    """Generate standard view list for a project."""
    views = []
    
    if cas.buildings:
        building = cas.buildings[0]
        views.extend([
            {"name": "front_elevation", "type": "exterior", "direction": "front"},
            {"name": "rear_elevation", "type": "exterior", "direction": "rear"},
            {"name": "left_elevation", "type": "exterior", "direction": "left"},
            {"name": "right_elevation", "type": "exterior", "direction": "right"},
            {"name": "aerial_view", "type": "aerial", "angle": "45"},
        ])
    
    for room in cas.rooms:
        if room.room_type in ["living", "kitchen", "master_bedroom"]:
            views.append({
                "name": f"interior_{room.id}",
                "type": "interior",
                "room_id": room.id,
            })
    
    return views