"""Authorization constants and matching semantics."""

from enum import StrEnum

from app.services.role_catalog import PERMISSION_CATALOG

KNOWN_PERMISSION_KEYS: frozenset[str] = frozenset(spec.key for spec in PERMISSION_CATALOG)


class PermissionMatchMode(StrEnum):
    """Explicit evaluation mode when multiple roles or permissions are specified."""

    ALL = "all"
    ANY = "any"
