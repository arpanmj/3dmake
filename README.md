# AI Architect

Local-first AI-assisted architectural desktop application.

## Overview

AI Architect is an open-source architectural design tool that combines:
- Natural language building description
- AI-assisted architectural proposals
- Constraint-based floor plan generation (OR-Tools CP-SAT)
- Parametric 3D modeling (FreeCAD)
- Architectural drawing generation (PDF/DXF)
- Validation and regulatory compliance checking
- Revision control and approval workflows

## Architecture

The application follows a modular architecture with 20 core modules:

```
ai_architect/
├── config/          # Configuration, constants, paths
├── core/            # CAS, CGS, entities, geometry, hashing, serialization
├── requirements/    # Requirements management, validation, AI extraction
├── planning/        # Constraint solver, geometry reconstruction, circulation
├── editing/         # Manual editing, ChangeSets, undo/redo
├── validation/      # Validation engine, rules, approval
├── persistence/     # SQLite, repositories, manifests, backup/recovery
├── cad/             # FreeCAD integration, parametric models, sync
├── drawing/         # Drawing engine, floor plans, schedules, exports
├── visualization/   # AI visualization, prompts, provenance
├── assets/          # 3D asset management, validation, provenance
├── regulatory/      # Regulatory rules, Nepal NBC, checker
├── ai/              # AI providers, privacy, proposals, mock
├── security/        # Threat model, validators, process isolation
└── ui/              # PySide6 desktop application
```

## Requirements

- Python 3.10+
- PySide6 (Qt 6)
- OR-Tools (CP-SAT)
- Shapely
- Pydantic v2
- FreeCAD (system installation)
- ezdxf, reportlab (for exports)

## Installation

```bash
# Install Python dependencies
pip install -e ".[dev]"

# Install FreeCAD (system package)
# Ubuntu/Debian: apt install freecad
# macOS: brew install freecad
# Windows: Download from freecad.org
```

## Development

```bash
# Run tests
pytest tests/

# Run with coverage
pytest --cov=ai_architect tests/

# Type checking
mypy src/ai_architect

# Linting
ruff src/ai_architect

# Run application
python -m ai_architect
```

## Milestones

The project is developed in 13 milestones:

1. **Environment Diagnostics** - Verify dependencies and environment
2. **Technical Feasibility Prototypes** - FreeCAD IPC, OR-Tools, PySide6, AI mock
3. **CAS, SQLite, Revisions & Recovery** - Core data models, persistence
4. **Requirements & AI Integration** - Requirement models, AI extraction
5. **OR-Tools Constraint Solver** - CP-SAT for floor plan generation
6. **Canonical Geometry & Circulation** - CGS, reconstruction, circulation graph
7. **Manual Editing, ChangeSets, Undo/Redo** - Edit commands, history
8. **Validation & Approval** - Validation engine, approval workflow
9. **Drawing Engine, PDF & DXF** - Floor plans, schedules, exports
10. **FreeCAD Parametric 3D** - FCStd generation, verification, sync
11. **Visualization & 3D Assets** - AI visualization, asset management
12. **Complete Desktop Application** - Integrated UI, all workflows
13. **Testing, Packaging & Release** - Full test suite, CI/CD, packages

## Core Principles

- **AI proposes, OR-Tools solves, Geometry verifies, FreeCAD builds, Validation checks, User controls**
- Local-first: All core functions work offline
- No hardcoded credentials - User supplies API keys
- Deterministic serialization and hashing (SHA-256)
- Transactional persistence with crash recovery
- Immutable approved revisions
- Full traceability from requirements to geometry to validation

## License

MIT License - see LICENSE file for details.