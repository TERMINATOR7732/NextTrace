"""Backend-enforced Role-Based Access Control (RBAC) layer."""

from app.authorization.constants import KNOWN_PERMISSION_KEYS, PermissionMatchMode
from app.authorization.dependencies import (
    require_authenticated_user,
    require_global_role,
    require_organization_membership,
    require_permission,
)
from app.authorization.exceptions import AuthorizationError
from app.authorization.models import AuthorizationSubject, OrganizationAuthorizationContext
from app.authorization.policies import (
    evaluate_global_permission_policy,
    evaluate_global_role_policy,
    evaluate_organization_membership_policy,
    evaluate_organization_permission_policy,
    evaluate_permission_policy,
)
from app.authorization.service import (
    build_authorization_subject,
    record_authorization_denial,
    resolve_global_authorization,
    resolve_organization_authorization,
)

__all__ = [
    "AuthorizationError",
    "AuthorizationSubject",
    "KNOWN_PERMISSION_KEYS",
    "OrganizationAuthorizationContext",
    "PermissionMatchMode",
    "build_authorization_subject",
    "evaluate_global_permission_policy",
    "evaluate_global_role_policy",
    "evaluate_organization_membership_policy",
    "evaluate_organization_permission_policy",
    "evaluate_permission_policy",
    "record_authorization_denial",
    "require_authenticated_user",
    "require_global_role",
    "require_organization_membership",
    "require_permission",
    "resolve_global_authorization",
    "resolve_organization_authorization",
]
