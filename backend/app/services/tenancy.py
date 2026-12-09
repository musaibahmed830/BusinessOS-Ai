"""Tenancy domain service — businesses, branches, warehouses, members (SRS §2.3, §4.1)."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tenancy import (
    Branch,
    Business,
    BusinessIndustry,
    BusinessMembership,
    IndustryPack,
    Role,
    User,
    Warehouse,
)
from app.schemas.tenancy import BranchCreate, BusinessCreate, InviteMemberRequest, WarehouseCreate
from app.services.audit import write_audit


def create_business(db: Session, owner: User, payload: BusinessCreate) -> Business:
    """Create a business with its industry links and (optionally) a head-office branch.

    UC-01: Business name, country, timezone, currency and category are validated.
    Default modules + setup checklist are derived from industry_keys.
    """
    business = Business(
        name=payload.name.strip(),
        country=payload.country.upper(),
        currency_code=payload.currency_code,
        timezone=payload.timezone,
        language=payload.language,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        registration_number=payload.registration_number,
        tax_number=payload.tax_number,
        fiscal_year_start=payload.fiscal_year_start,
    )
    db.add(business)
    db.flush()

    # Industry packs (must exist in the catalogue)
    for key in payload.industry_keys:
        pack = db.scalar(select(IndustryPack).where(IndustryPack.key == key, IndustryPack.is_active.is_(True)))
        if pack is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown industry pack: {key}")
        db.add(BusinessIndustry(business_id=business.id, industry_pack_id=pack.id))

    # Owner membership (auto-accepted)
    db.add(
        BusinessMembership(
            user_id=owner.id,
            business_id=business.id,
            role_key="owner",
            status="active",
            accepted_at=None,
            invited_by=owner.id,
        )
    )

    # Default head-office branch
    if payload.create_branch:
        db.add(
            Branch(
                business_id=business.id,
                name="Head Office",
                code="HO",
                is_head_office=True,
            )
        )

    write_audit(
        db,
        action="business.create",
        business_id=business.id,
        actor_user_id=owner.id,
        entity_type="business",
        entity_id=business.id,
        after={"name": business.name, "country": business.country, "industries": payload.industry_keys},
    )
    db.commit()
    db.refresh(business)
    return business


def list_businesses(db: Session, user: User) -> list[Business]:
    memberships = db.scalars(
        select(BusinessMembership).where(BusinessMembership.user_id == user.id)
    ).all()
    ids = [m.business_id for m in memberships if m.status == "active"]
    if not ids:
        return []
    return list(db.scalars(select(Business).where(Business.id.in_(ids), Business.status == "active")).all())


def get_membership(db: Session, user_id: str, business_id: str) -> BusinessMembership | None:
    return db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.user_id == user_id,
            BusinessMembership.business_id == business_id,
        )
    )


def require_membership(db: Session, user: User, business_id: str) -> BusinessMembership:
    membership = get_membership(db, user.id, business_id)
    if membership is None or membership.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not an active member of this business")
    return membership


def get_business_for_member(db: Session, user: User, business_id: str) -> Business:
    require_membership(db, user, business_id)
    business = db.get(Business, business_id)
    if business is None or business.status != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business not found")
    return business


def create_branch(db: Session, user: User, business_id: str, payload: BranchCreate) -> Branch:
    get_business_for_member(db, user, business_id)
    branch = Branch(business_id=business_id, **payload.model_dump())
    db.add(branch)
    write_audit(
        db,
        action="branch.create",
        business_id=business_id,
        actor_user_id=user.id,
        entity_type="branch",
        entity_id=branch.id,
        after={"name": branch.name, "code": branch.code},
    )
    db.commit()
    db.refresh(branch)
    return branch


def list_branches(db: Session, user: User, business_id: str) -> list[Branch]:
    get_business_for_member(db, user, business_id)
    return list(
        db.scalars(
            select(Branch).where(Branch.business_id == business_id, Branch.business_id.is_not(None))
        ).all()
    )


def create_warehouse(db: Session, user: User, business_id: str, payload: WarehouseCreate) -> Warehouse:
    get_business_for_member(db, user, business_id)
    branch = db.get(Branch, payload.branch_id)
    if branch is None or branch.business_id != business_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found in this business")
    warehouse = Warehouse(business_id=business_id, **payload.model_dump())
    db.add(warehouse)
    write_audit(
        db,
        action="warehouse.create",
        business_id=business_id,
        actor_user_id=user.id,
        entity_type="warehouse",
        entity_id=warehouse.id,
        after={"name": warehouse.name, "branch_id": warehouse.branch_id},
    )
    db.commit()
    db.refresh(warehouse)
    return warehouse


def list_warehouses(db: Session, user: User, business_id: str, branch_id: str | None = None) -> list[Warehouse]:
    get_business_for_member(db, user, business_id)
    stmt = select(Warehouse).where(Warehouse.business_id == business_id)
    if branch_id:
        stmt = stmt.where(Warehouse.branch_id == branch_id)
    return list(db.scalars(stmt).all())


def invite_member(db: Session, actor: User, business_id: str, payload: InviteMemberRequest) -> BusinessMembership:
    """Invite a user to the business with a role + branch scope (UC-02).

    The invitee must already have an account (Phase 1 simplification); the
    membership stays pending until they accept it.
    """
    get_business_for_member(db, actor, business_id)
    membership = get_membership(db, actor.id, business_id)
    if membership is None or membership.role_key not in {"owner", "business_admin"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owners and business admins can invite members")

    identifier = payload.email or payload.phone
    if not identifier:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "email or phone is required")

    invitee = db.scalar(
        select(User).where((User.email == payload.email) | (User.phone == payload.phone)) if payload.email or payload.phone
        else select(User).where(False)
    )
    if invitee is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitee has no BusinessOS AI account yet")

    role = db.scalar(select(Role).where(Role.key == payload.role_key, Role.is_system.is_(True)))
    if role is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown role")

    existing = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.user_id == invitee.id,
            BusinessMembership.business_id == business_id,
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This user already has a membership in this business")

    branch_scope = ",".join(payload.branch_ids) if payload.branch_ids else None
    invited = BusinessMembership(
        user_id=invitee.id,
        business_id=business_id,
        role_key=payload.role_key,
        status="pending",
        invited_by=actor.id,
        branch_scope=branch_scope,
    )
    db.add(invited)
    write_audit(
        db,
        action="member.invite",
        business_id=business_id,
        actor_user_id=actor.id,
        entity_type="business_membership",
        entity_id=invited.id,
        after={"invitee": invitee.email or invitee.phone, "role": payload.role_key, "branches": payload.branch_ids},
    )
    db.commit()
    db.refresh(invited)
    return invited


def accept_membership(db: Session, user: User, business_id: str) -> BusinessMembership:
    membership = get_membership(db, user.id, business_id)
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No membership found")
    if membership.status == "active":
        return membership  # idempotent
    membership.status = "active"
    write_audit(
        db,
        action="member.accept",
        business_id=business_id,
        actor_user_id=user.id,
        entity_type="business_membership",
        entity_id=membership.id,
        after={"role": membership.role_key},
    )
    db.commit()
    db.refresh(membership)
    return membership


def list_members(db: Session, user: User, business_id: str) -> list[BusinessMembership]:
    get_business_for_member(db, user, business_id)
    return list(
        db.scalars(select(BusinessMembership).where(BusinessMembership.business_id == business_id)).all()
    )
