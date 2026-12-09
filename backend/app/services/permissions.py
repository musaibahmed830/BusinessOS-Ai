"""RBAC permission catalog & enforcement (SRS §3.1).

Permissions are keyed "<module>.<action>" with the five actions separated:
view / create / edit / approve / delete / export.

High-risk permissions (SRS §3.1, §11.1) are flagged explicitly and require
maker-checker where configured.
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tenancy import Permission, Role, RolePermission

# Modules where a dedicated "manage" permission exists (SRS §3.1 high-risk:
# user management, security controls, integration credentials).
MANAGEMENT_MODULES = {"user", "settings", "security", "integration", "audit"}

# High-risk actions that must be explicit (SRS §3.1, §11.1).
HIGH_RISK_KEYS = {
    "user.manage",
    "user.delete",
    "security.manage",
    "settings.manage",
    "business.manage",
    "business.delete",
    "audit.manage",
    "integration.manage",
    "report.export",
}

# View keys every active member implicitly has (dashboard basics)
BASE_VIEW_KEYS = {"dashboard.view", "business.view", "branch.view", "warehouse.view"}

# Module -> description map for the catalogue
MODULES = {
    "dashboard": "Dashboard",
    "business": "Business & organisation",
    "settings": "Settings",
    "user": "User & team management",
    "security": "Security controls",
    "sales": "Sales & POS",
    "inventory": "Inventory",
    "finance": "Accounting & finance",
    "purchase": "Purchases & suppliers",
    "crm": "CRM",
    "hr": "Employees & HR",
    "report": "Reports & BI",
    "audit": "Audit trail",
    "integration": "Integrations",
}

# The five permissions are kept separate (SRS §3.1). Management modules also
# carry a dedicated ".manage" permission so team/security/administration
# access is explicit rather than implied by ".edit".
ACTIONS = ("view", "create", "edit", "approve", "delete", "export")


def permission_keys_for_module(module: str) -> list[str]:
    keys = [f"{module}.{action}" for action in ACTIONS]
    if module in MANAGEMENT_MODULES:
        keys.append(f"{module}.manage")
    return keys


def build_permission_catalog() -> list[Permission]:
    """All permissions in the system (Phase 1 modules)."""
    out: list[Permission] = []
    for module in MODULES:
        for key in permission_keys_for_module(module):
            out.append(
                Permission(
                    key=key,
                    module=module,
                    description=f"{MODULES[module]} — {action_label(key)}",
                    is_high_risk=key in HIGH_RISK_KEYS,
                )
            )
    return out


def action_label(key: str) -> str:
    action = key.rsplit(".", 1)[-1]
    return action.capitalize()


# ---------------------------------------------------------------------------
# Role templates seeded from the SRS §3 role table. Map role key -> permission
# keys granted. "settings.*" etc. are deliberately limited per role.
# ---------------------------------------------------------------------------

def role_templates() -> dict[str, dict[str, bool]]:
    """role_key -> {permission_key: granted}. Unlisted keys are denied."""
    owner = {k: True for m in MODULES for k in permission_keys_for_module(m)}
    owner["business.transfer_ownership"] = True
    owner["security.manage"] = True

    admin = {
        k: True
        for m in ("dashboard", "business", "settings", "user", "sales", "inventory",
                  "purchase", "crm", "finance", "report", "audit", "integration")
        for k in permission_keys_for_module(m)
    }
    admin["user.delete"] = True

    branch_manager = {
        k: True
        for m in ("dashboard", "business", "sales", "inventory", "crm", "report")
        for k in permission_keys_for_module(m)
    }
    branch_manager["business.edit"] = False

    accountant = {
        k: True for m in ("dashboard", "finance", "report", "purchase") for k in permission_keys_for_module(m)
    }
    accountant["finance.journal.post"] = True

    sales_staff = {
        k: True
        for m in ("dashboard", "sales", "crm")
        for k in permission_keys_for_module(m)
        if k.endswith((".view", ".create", ".edit"))
    }

    inventory_staff = {
        k: True
        for m in ("dashboard", "inventory", "purchase")
        for k in permission_keys_for_module(m)
        if k.endswith((".view", ".create", ".edit"))
    }

    hr_manager = {
        k: True for m in ("dashboard", "hr", "report") for k in permission_keys_for_module(m)
    }

    read_only = {k: True for m in MODULES for k in permission_keys_for_module(m) if k.endswith(".view")}
    read_only["data.export"] = False
    read_only["business.view"] = True

    return {
        "owner": owner,
        "business_admin": admin,
        "branch_manager": branch_manager,
        "accountant": accountant,
        "sales_staff": sales_staff,
        "inventory_staff": inventory_staff,
        "hr_manager": hr_manager,
        "read_only_auditor": read_only,
    }


# ---------------------------------------------------------------------------
# Enforcement
# ---------------------------------------------------------------------------

def get_role_permissions(db: Session, role_key: str) -> set[str]:
    """Resolve the effective permission key set for a role (system templates only in Phase 1)."""
    role = db.scalar(select(Role).where(Role.key == role_key, Role.is_system.is_(True)))
    if role is None:
        return set(BASE_VIEW_KEYS)
    granted: set[str] = set()
    for rp in role.permissions:
        if rp.granted:
            granted.add(rp.permission.key)
    return granted | set(BASE_VIEW_KEYS)


@lru_cache
def role_has_permission(role_key: str, permission_key: str) -> bool:
    """Static template check used when no DB role row exists yet."""
    templates = role_templates()
    if role_key not in templates:
        return permission_key in BASE_VIEW_KEYS
    return templates[role_key].get(permission_key, False)
