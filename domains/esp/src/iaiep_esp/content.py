"""ESP domain content (ADR-0007, ADR-0019): rule packages, design patterns, component library, draft designation
policies and the domain design basis, as data in ``iaiep_esp/data``. Registered as the content of the domain ``esp``
(entry point ``iaiep.content``), so ``iaiep-build`` loads it for every record with ``domain = "esp"``."""

from collections.abc import Iterable
from pathlib import Path

from iaiep.ekm.content import Content

DATA = Path(__file__).parent / "data"
RULES = DATA / "rules"
LIBRARY = DATA / "library"
POLICIES = DATA / "designation-policies"
PATTERNS = DATA / "patterns"
DESIGN_BASIS = DATA / "design-basis"
DIRECTORIES = {
    "rules": [RULES],
    "library": [LIBRARY],
    "policies": [POLICIES],
    "patterns": [PATTERNS],
    "design_basis": [DESIGN_BASIS],
}


def esp_content(extra_library: Iterable[Path] = ()) -> Content:
    """The ESP content; ``extra_library`` adds library items, for example the confidential company items."""
    return Content.for_domain("esp", {"library": extra_library})
