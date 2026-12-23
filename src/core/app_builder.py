"""Public facade for the modular application scaffolder and interactive TUI wizards.

Re-exports scaffolding functions (app_scaffolder.py) and interactive wizards
(app_wizard.py, app_wizard_extras.py) to keep imports backward-compatible.
"""

from src.core.app_scaffolder import (
    CATEGORIES,
    DEFAULT_CATEGORY_PRIORITIES,
    create_app_package,
    get_existing_apps,
)
from src.core.app_wizard import interactive_create_app
from src.core.app_wizard_extras import (
    interactive_create_extra,
    interactive_manage_locations,
)

# Public API surface re-exported for builder.py and unit tests
__all__ = [
    "CATEGORIES",
    "DEFAULT_CATEGORY_PRIORITIES",
    "get_existing_apps",
    "create_app_package",
    "interactive_create_app",
    "interactive_create_extra",
    "interactive_manage_locations",
]
