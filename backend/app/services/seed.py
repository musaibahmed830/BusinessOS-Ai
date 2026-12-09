"""Seed the permission catalogue, system roles and industry packs (SRS §3, §6)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tenancy import (
    BusinessIndustry,
    IndustryPack,
    Permission,
    Role,
    RolePermission,
)
from app.services.permissions import build_permission_catalog, role_templates

SYSTEM_ROLE_NAMES = {
    "owner": "Owner",
    "business_admin": "Business Admin",
    "branch_manager": "Branch Manager",
    "accountant": "Accountant",
    "sales_staff": "Sales Staff",
    "inventory_staff": "Inventory Staff",
    "hr_manager": "HR Manager",
    "read_only_auditor": "Read-only Auditor",
}

# Industry packs from the SRS §6 catalogue — seeded so onboarding can offer them.
INDUSTRY_PACKS: list[tuple[str, str, str]] = [
    ("retail", "Retail / General Store", "Barcode POS, variants, price tiers, returns, stock counts"),
    ("wholesale", "Wholesale / Distribution", "Bulk pricing, credit, route sales, delivery challans, recoveries"),
    ("restaurant", "Restaurant / Cafe", "Tables, reservations, kitchen tickets, modifiers, split bills"),
    ("hotel", "Hotel / Guest House", "Room types, reservations, check-in/out, housekeeping"),
    ("clinic", "Clinic / Doctor Practice", "Appointments, patients, visits, billing, queue"),
    ("pharmacy", "Pharmacy", "Medicines, batch/lot, expiry, prescriptions, recalls"),
    ("realestate", "Real Estate", "Properties, owners, buyers, viewings, offers, leases"),
    ("construction", "Construction", "Projects, sites, BOQ, materials, subcontractors, progress"),
    ("manufacturing", "Manufacturing", "BOM, work orders, production stages, quality, costing"),
    ("fashion", "Clothing / Fashion", "Styles, size-colour matrix, collections, production orders"),
    ("salon", "Salon / Spa", "Service menu, bookings, packages, commissions, reminders"),
    ("gym", "Gym / Fitness", "Memberships, check-ins, trainers, classes, payments"),
    ("school", "School / Academy", "Students, admissions, classes, attendance, exams, fees"),
    ("agriculture", "Agriculture / Farm", "Crop cycle, inputs, labour, harvest, commodity sales"),
    ("autoworkshop", "Auto Workshop", "Job cards, inspections, parts, estimates, service reminders"),
    ("travel", "Travel Agency", "Itineraries, bookings, tickets, reservations, commissions"),
    ("lawfirm", "Law Firm", "Matters, deadlines, document register, time entries, invoices"),
    ("agency", "Digital / Marketing Agency", "Campaigns, deliverables, retainers, time, ad spend"),
    ("laundry", "Laundry / Dry Cleaning", "Garment tags, services, pickups, order status"),
    ("logistics", "Logistics / Courier", "Shipments, fleet, drivers, routes, proof of delivery"),
    ("freelancer", "Freelancer / Consultant", "Leads, proposals, projects, time, invoices"),
    ("commoditytrader", "Agricultural Commodity Trader", "Commodity grades, weighbridge slips, lots, market rates"),
    ("hospital", "Hospital", "Departments, admissions, beds, billing, lab orders"),
]


def seed_permissions(db: Session) -> None:
    if db.scalar(select(Permission).limit(1)):
        return
    db.add_all(build_permission_catalog())
    db.flush()


def seed_roles(db: Session) -> None:
    existing = set(db.scalars(select(Role.key).where(Role.is_system.is_(True))).all())
    templates = role_templates()
    perms = {p.key: p for p in db.scalars(select(Permission)).all()}

    for key, name in SYSTEM_ROLE_NAMES.items():
        if key in existing:
            continue
        role = Role(key=key, name=name, business_id=None, is_system=True)
        db.add(role)
        db.flush()
        for perm_key, granted in templates[key].items():
            perm = perms.get(perm_key)
            if perm:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id, granted=granted))
    db.flush()


def seed_industry_packs(db: Session) -> None:
    existing = set(db.scalars(select(IndustryPack.key)).all())
    for key, name, desc in INDUSTRY_PACKS:
        if key not in existing:
            db.add(IndustryPack(key=key, name=name, description=desc))
    db.flush()


def seed_all(db: Session) -> None:
    """Idempotent — safe to call on every startup."""
    seed_permissions(db)
    seed_roles(db)
    seed_industry_packs(db)
    db.commit()
