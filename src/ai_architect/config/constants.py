"""Constants and enumerations for AI Architect."""

from enum import Enum, auto
from typing import Final


# =============================================================================
# Coordinate System & Precision
# =============================================================================

# Base unit: 0.5 mm = 500 micrometers
PRECISION_UNIT_MICROMETERS: Final[int] = 500
PRECISION_UNIT_MM: Final[float] = 0.5

# Conversion functions
def mm_to_units(mm: float) -> int:
    """Convert millimeters to integer precision units."""
    return int(round(mm * 2.0))

def units_to_mm(units: int) -> float:
    """Convert integer precision units to millimeters."""
    return units * 0.5

# Coordinate bounds (building-scale: ~10km max)
MAX_COORDINATE_UNITS: Final[int] = 20_000_000  # 10km in 0.5mm units
MIN_COORDINATE_UNITS: Final[int] = -20_000_000

# Angle precision: integer degrees, only 0 and 90 supported initially
SUPPORTED_ORIENTATIONS: Final[tuple[int, ...]] = (0, 90, 180, 270)


# =============================================================================
# Entity Types
# =============================================================================

class EntityType(str, Enum):
    """CAS entity types."""
    PROJECT = "project"
    BUILDING = "building"
    FLOOR = "floor"
    ROOM = "room"
    SPACE = "space"
    WALL = "wall"
    OPENING = "opening"
    RELATIONSHIP = "relationship"
    CONSTRAINT = "constraint"


class RequirementClassification(str, Enum):
    """Requirement classification per spec."""
    MANDATORY = "mandatory"
    PREFERRED = "preferred"
    OPTIONAL = "optional"
    UNSUPPORTED = "unsupported"
    UNRESOLVED = "unresolved"


class RequirementType(str, Enum):
    """Types of requirements."""
    PLOT = "plot"
    BUILDING = "building"
    FLOOR = "floor"
    ROOM = "room"
    DIMENSION = "dimension"
    ORIENTATION = "orientation"
    ACCESS = "access"
    CIRCULATION = "circulation"
    BUDGET = "budget"
    STYLE = "style"
    JURISDICTION = "jurisdiction"


class ValidationStatus(str, Enum):
    """Validation result statuses."""
    PASS = "pass"
    WARNING = "warning"
    ERROR = "error"
    REVIEW = "review"
    NOT_EVALUATED = "not_evaluated"
    NOT_IMPLEMENTED = "not_implemented"


class RevisionStatus(str, Enum):
    """Revision lifecycle states."""
    DRAFT = "draft"
    VALIDATED = "validated"
    APPROVED = "approved"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    REJECTED = "rejected"


class EditMode(str, Enum):
    """Manual editing modes."""
    PINNED_EDIT = "pinned_edit"
    SUGGESTED_EDIT = "suggested_edit"
    VALIDATE_ONLY = "validate_only"
    REDESIGN = "redesign"


class ArtifactType(str, Enum):
    """Artifact types for publication."""
    DRAWING_PDF = "drawing_pdf"
    DRAWING_DXF = "drawing_dxf"
    CAD_FCSTD = "cad_fcstd"
    VISUALIZATION_IMAGE = "visualization_image"
    VALIDATION_REPORT = "validation_report"
    BACKUP_ARCHIVE = "backup_archive"


class DrawingType(str, Enum):
    """Types of drawings."""
    FLOOR_PLAN = "floor_plan"
    DIMENSIONED_PLAN = "dimensioned_plan"
    WALL_LAYOUT = "wall_layout"
    REFLECTED_CEILING = "reflected_ceiling"
    ROOF_PLAN = "roof_plan"
    SITE_PLAN = "site_plan"


class DrawingStatus(str, Enum):
    """Drawing generation status."""
    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class WallJunctionType(str, Enum):
    """Wall junction types."""
    L_JUNCTION = "l_junction"
    T_JUNCTION = "t_junction"
    CROSS_JUNCTION = "cross_junction"
    EXTERNAL = "external"


class OpeningType(str, Enum):
    """Door/window opening types."""
    DOOR = "door"
    WINDOW = "window"


# =============================================================================
# Solver Configuration
# =============================================================================

SOLVER_DEFAULT_TIMEOUT_SECONDS: Final[int] = 30
SOLVER_MAX_TIMEOUT_SECONDS: Final[int] = 300
SOLVER_DETERMINISTIC_SEED: Final[int] = 42

# Lexicographic optimization weights (higher = more important)
OPTIMIZATION_WEIGHTS: Final[dict[str, int]] = {
    "hard_constraint_violation": 1_000_000,
    "footprint_area": 10_000,
    "room_adjacency_satisfaction": 1_000,
    "circulation_efficiency": 100,
    "wall_length_minimization": 10,
    "room_shape_regularity": 1,
}


# =============================================================================
# FreeCAD Integration
# =============================================================================

FREECAD_HEARTBEAT_INTERVAL_SECONDS: Final[int] = 30
FREECAD_COMMAND_TIMEOUT_SECONDS: Final[int] = 60
FREECAD_MAX_RESTARTS: Final[int] = 3


# =============================================================================
# Publication & Backup
# =============================================================================

TEMP_ARTIFACT_MAX_AGE_HOURS: Final[int] = 24
STALE_JOB_HEARTBEAT_THRESHOLD_SECONDS: Final[int] = 300
BACKUP_VERIFICATION_REQUIRED: Final[bool] = True

# Hash algorithm
HASH_ALGORITHM: Final[str] = "sha256"


# =============================================================================
# Drawing Standards
# =============================================================================

DRAWING_SCALES: Final[tuple[int, ...]] = (50, 100, 200, 500)
DEFAULT_DRAWING_SCALE: Final[int] = 100

# Line weights (in mm at 1:1)
LINE_WEIGHT_THIN: Final[float] = 0.13
LINE_WEIGHT_MEDIUM: Final[float] = 0.25
LINE_WEIGHT_THICK: Final[float] = 0.50
LINE_WEIGHT_VERY_THICK: Final[float] = 0.70


# =============================================================================
# Application
# =============================================================================

APPLICATION_NAME: Final[str] = "AI Architect"
APPLICATION_ORGANIZATION: Final[str] = "AIArchitect"
SETTINGS_VERSION: Final[int] = 1