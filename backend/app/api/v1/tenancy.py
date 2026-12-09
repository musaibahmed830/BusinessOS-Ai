"""Tenancy endpoints — businesses, branches, warehouses, members (SRS §2.3, §4.1, §10.1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope, get_current_user
from app.core.database import get_db
from app.models.audit import AuditEvent
from app.models.tenancy import (
    Business,
    BusinessIndustry,
    BusinessMembership,
    BusinessSetting,
    IndustryPack,
    Permission,
    Role,
    User,
    UserProfile,
)
from app.schemas.common import AuditEventRead, Envelope, UserMe
from app.schemas.phase5 import BusinessUpdate
from app.schemas.tenancy import (
    BranchCreate,
    BranchRead,
    BusinessCreate,
    BusinessRead,
    IndustryActivate,
    InviteMemberRequest,
    MemberRead,
    WarehouseCreate,
    WarehouseRead,
)
from app.services import tenancy as tenancy_service
from app.services.permissions import get_role_permissions

router = APIRouter(tags=["tenancy"])


# ---------------------------------------------------------------------------
# Current user
# ---------------------------------------------------------------------------

@router.get("/me", response_model=Envelope[UserMe])
def me(user: User = Depends(get_current_user)) -> Envelope[UserMe]:
    profile = user.profile
    return Envelope(
        data=UserMe(
            id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=profile.full_name if profile else "",
            locale=profile.locale if profile else "en",
            status=user.status,
            mfa_enabled=user.mfa_enabled,
        )
    )


# ---------------------------------------------------------------------------
# Businesses
# ---------------------------------------------------------------------------

@router.get("/me/businesses", response_model=Envelope[list[dict]])
def me_businesses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    """Businesses the user belongs to, with role and effective permissions.

    Powers the business switcher and role-filtered navigation (US-04).
    """
    memberships = db.scalars(
        select(BusinessMembership).where(BusinessMembership.user_id == user.id)
    ).all()
    out: list[dict] = []
    for m in memberships:
        if m.status != "active":
            continue
        biz = db.get(Business, m.business_id)
        if biz is None or biz.status != "active":
            continue
        out.append(
            {
                "business": BusinessRead.model_validate(biz).model_dump(),
                "role_key": m.role_key,
                "branch_ids": m.branch_ids,
                "permissions": sorted(get_role_permissions(db, m.role_key)),
            }
        )
    return Envelope(data=out)


@router.post("/businesses", response_model=Envelope[BusinessRead], status_code=status.HTTP_201_CREATED)
def create_business(
    payload: BusinessCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[BusinessRead]:
    business = tenancy_service.create_business(db, user, payload)
    return Envelope(data=BusinessRead.model_validate(business))


@router.get("/businesses", response_model=Envelope[list[BusinessRead]])
def list_businesses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[list[BusinessRead]]:
    businesses = tenancy_service.list_businesses(db, user)
    return Envelope(data=[BusinessRead.model_validate(b) for b in businesses])


@router.post("/businesses/{business_id}/industries", response_model=Envelope[dict])
def activate_industries(
    business_id: str,
    payload: IndustryActivate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    """Activate one or more industry packs without deleting historical data (§4.1)."""
    scope.require_permission("settings.edit")
    for key in payload.industry_keys:
        pack = db.scalar(select(IndustryPack).where(IndustryPack.key == key))
        if pack is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown industry pack: {key}")
        existing = db.scalar(
            select(BusinessIndustry).where(
                BusinessIndustry.business_id == business_id,
                BusinessIndustry.industry_pack_id == pack.id,
            )
        )
        if existing is None:
            db.add(BusinessIndustry(business_id=business_id, industry_pack_id=pack.id, active=True))
    db.commit()
    return Envelope(data={"ok": True})


# ---------------------------------------------------------------------------
# Branches & warehouses
# ---------------------------------------------------------------------------

@router.post("/businesses/{business_id}/branches", response_model=Envelope[BranchRead], status_code=status.HTTP_201_CREATED)
def create_branch(
    business_id: str,
    payload: BranchCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BranchRead]:
    scope.require_permission("settings.edit")
    branch = tenancy_service.create_branch(db, scope.user, business_id, payload)
    return Envelope(data=BranchRead.model_validate(branch))


@router.get("/businesses/{business_id}/branches", response_model=Envelope[list[BranchRead]])
def list_branches(
    business_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[BranchRead]]:
    branches = tenancy_service.list_branches(db, scope.user, business_id)
    return Envelope(data=[BranchRead.model_validate(b) for b in branches])


@router.post("/businesses/{business_id}/warehouses", response_model=Envelope[WarehouseRead], status_code=status.HTTP_201_CREATED)
def create_warehouse(
    business_id: str,
    payload: WarehouseCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[WarehouseRead]:
    scope.require_permission("settings.edit")
    warehouse = tenancy_service.create_warehouse(db, scope.user, business_id, payload)
    return Envelope(data=WarehouseRead.model_validate(warehouse))


@router.get("/businesses/{business_id}/warehouses", response_model=Envelope[list[WarehouseRead]])
def list_warehouses(
    business_id: str,
    branch_id: str | None = None,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[WarehouseRead]]:
    warehouses = tenancy_service.list_warehouses(db, scope.user, business_id, branch_id)
    return Envelope(data=[WarehouseRead.model_validate(w) for w in warehouses])


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.post("/businesses/{business_id}/members", response_model=Envelope[MemberRead], status_code=status.HTTP_201_CREATED)
def invite_member(
    business_id: str,
    payload: InviteMemberRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[MemberRead]:
    scope.require_permission("user.manage")
    membership = tenancy_service.invite_member(db, scope.user, business_id, payload)
    return Envelope(data=MemberRead.model_validate(membership))


@router.get("/businesses/{business_id}/members", response_model=Envelope[list[MemberRead]])
def list_members(
    business_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[MemberRead]]:
    members = tenancy_service.list_members(db, scope.user, business_id)
    return Envelope(data=[MemberRead.model_validate(m) for m in members])


@router.post("/businesses/{business_id}/members/accept", response_model=Envelope[MemberRead])
def accept_membership(
    business_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[MemberRead]:
    membership = tenancy_service.accept_membership(db, user, business_id)
    return Envelope(data=MemberRead.model_validate(membership))


# ---------------------------------------------------------------------------
# Roles & permissions catalogue (role-filtered navigation, SRS §3)
# ---------------------------------------------------------------------------

@router.get("/roles", response_model=Envelope[list[dict]])
def list_roles(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    roles = db.scalars(select(Role).where(Role.is_system.is_(True)).order_by(Role.name)).all()
    return Envelope(data=[{"key": r.key, "name": r.name} for r in roles])


@router.get("/permissions", response_model=Envelope[list[dict]])
def list_permissions(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    perms = db.scalars(select(Permission).order_by(Permission.module)).all()
    return Envelope(data=[{"key": p.key, "module": p.module, "high_risk": p.is_high_risk} for p in perms])


@router.patch("/businesses/{business_id}", response_model=Envelope[BusinessRead])
def update_business(
    business_id: str,
    payload: BusinessUpdate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BusinessRead]:
    scope.require_permission("business.edit")
    biz = db.get(Business, business_id)
    if biz is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(biz, k, str(v) if k == "contact_email" and v is not None else v)
    db.commit()
    db.refresh(biz)
    return Envelope(data=BusinessRead.model_validate(biz))


# ---------------------------------------------------------------------------
# Settings + audit
# ---------------------------------------------------------------------------

DEFAULT_FEATURE_SETTINGS: dict[str, str] = {
    "feature_sales": "true",
    "feature_inventory": "true",
    "feature_crm": "true",
    "feature_finance": "true",
    "feature_purchases": "true",
    "feature_hr": "true",
    "feature_tasks": "true",
    "feature_ai_assistant": "true",
    "allow_negative_stock": "false",
    "finance_maker_checker": "false",
    "ai_retain_audio": "false",
    "notifications_enabled": "true",
}


@router.get("/businesses/{business_id}/settings", response_model=Envelope[list[dict]])
def list_settings(
    business_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    settings_rows = db.scalars(select(BusinessSetting).where(BusinessSetting.business_id == business_id)).all()
    merged = dict(DEFAULT_FEATURE_SETTINGS)
    for s in settings_rows:
        merged[s.setting_key] = s.setting_value or ""
    return Envelope(data=[{"key": k, "value": v} for k, v in merged.items()])


@router.put("/businesses/{business_id}/settings", response_model=Envelope[list[dict]])
def upsert_settings(
    business_id: str,
    payload: dict[str, str],
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    scope.require_permission("settings.manage")
    for k, v in payload.items():
        row = db.scalar(
            select(BusinessSetting).where(
                BusinessSetting.business_id == business_id,
                BusinessSetting.setting_key == k,
            )
        )
        if row is None:
            db.add(BusinessSetting(business_id=business_id, setting_key=k, setting_value=str(v)))
        else:
            row.setting_value = str(v)
    db.commit()
    settings_rows = db.scalars(select(BusinessSetting).where(BusinessSetting.business_id == business_id)).all()
    merged = dict(DEFAULT_FEATURE_SETTINGS)
    for s in settings_rows:
        merged[s.setting_key] = s.setting_value or ""
    return Envelope(data=[{"key": k, "value": v} for k, v in merged.items()])


@router.get("/businesses/{business_id}/audit", response_model=Envelope[list[AuditEventRead]])
def list_audit(
    business_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[AuditEventRead]]:
    scope.require_permission("audit.view")
    events = (
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.business_id == business_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(100)
        ).all()
    )
    return Envelope(data=[AuditEventRead.model_validate(e) for e in events])
