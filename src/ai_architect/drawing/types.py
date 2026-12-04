"""Shared types for drawing package."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from enum import Enum
from pathlib import Path
from uuid import uuid4

from ..config.constants import (
    DrawingType, DrawingStatus, ArtifactType,
    DRAWING_SCALES, DEFAULT_DRAWING_SCALE,
    LINE_WEIGHT_THIN, LINE_WEIGHT_MEDIUM, LINE_WEIGHT_THICK, LINE_WEIGHT_VERY_THICK,
)


@dataclass
class DrawingSpec:
    """Specification for a drawing."""
    drawing_id: str = field(default_factory=lambda: str(uuid4()))
    drawing_type: DrawingType = DrawingType.FLOOR_PLAN
    revision_id: str = ""
    scale: int = DEFAULT_DRAWING_SCALE
    paper_size: str = "A3"
    orientation: str = "landscape"
    layers: list[str] = field(default_factory=list)
    show_dimensions: bool = True
    show_annotations: bool = True
    show_grid: bool = False
    title_block: dict[str, Any] = field(default_factory=dict)


@dataclass
class DrawingResult:
    """Result of drawing generation."""
    spec: DrawingSpec
    status: DrawingStatus = DrawingStatus.PENDING
    output_paths: dict[str, Path] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DrawingData:
    """Container for drawing geometry and annotations."""
    layers: dict[str, list[Any]] = field(default_factory=dict)
    annotations: list[Any] = field(default_factory=list)
    dimensions: list[Any] = field(default_factory=list)
    title_block: dict[str, Any] = field(default_factory=dict)
    viewport: dict[str, Any] = field(default_factory=dict)
    scale: int = DEFAULT_DRAWING_SCALE
    paper_size: str = "A3"
    orientation: str = "landscape"
    
    def add_layer(self, name: str, entities: list[Any]) -> None:
        self.layers[name] = entities
    
    def add_annotation(self, annotation: Any) -> None:
        self.annotations.append(annotation)
    
    def add_dimension(self, dimension: Any) -> None:
        self.dimensions.append(dimension)