"""Catalogue & customer endpoints — Phase 2 (SRS §4.5, §4.7, §10.1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase2 import (
    CategoryCreate,
    CategoryRead,
    CustomerCreate,
    CustomerRead,
    CustomerUpdate,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    UnitConversionCreate,
    UnitConversionRead,
    UnitCreate,
    UnitRead,
)
from app.services import catalogue as catalogue_service

router = APIRouter(tags=["catalogue-customers"])


def _require_catalogue_read(scope: TenantScope) -> None:
    if not (scope.has_permission("inventory.view") or scope.has_permission("sales.view")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission: inventory.view or sales.view")


# ---------------------------------------------------------------------------
# Categories & Units
# ---------------------------------------------------------------------------

@router.get("/catalogue/categories", response_model=Envelope[list[CategoryRead]])
def list_categories(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[CategoryRead]]:
    _require_catalogue_read(scope)
    cats = catalogue_service.list_categories(db, scope.business_id)
    return Envelope(data=[CategoryRead.model_validate(c) for c in cats])


@router.post("/catalogue/categories", response_model=Envelope[CategoryRead], status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CategoryRead]:
    scope.require_permission("inventory.create")
    cat = catalogue_service.create_category(db, scope.business_id, payload)
    return Envelope(data=CategoryRead.model_validate(cat))


@router.get("/catalogue/units", response_model=Envelope[list[UnitRead]])
def list_units(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[UnitRead]]:
    _require_catalogue_read(scope)
    units = catalogue_service.list_units(db, scope.business_id)
    return Envelope(data=[UnitRead.model_validate(u) for u in units])


@router.post("/catalogue/units", response_model=Envelope[UnitRead], status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: UnitCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[UnitRead]:
    scope.require_permission("inventory.create")
    unit = catalogue_service.create_unit(db, scope.business_id, payload)
    return Envelope(data=UnitRead.model_validate(unit))


@router.get("/catalogue/unit-conversions", response_model=Envelope[list[UnitConversionRead]])
def list_unit_conversions(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[UnitConversionRead]]:
    _require_catalogue_read(scope)
    convs = catalogue_service.list_unit_conversions(db, scope.business_id)
    return Envelope(data=[UnitConversionRead.model_validate(c) for c in convs])


@router.post(
    "/catalogue/unit-conversions",
    response_model=Envelope[UnitConversionRead],
    status_code=status.HTTP_201_CREATED,
)
def create_unit_conversion(
    payload: UnitConversionCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[UnitConversionRead]:
    scope.require_permission("inventory.create")
    conv = catalogue_service.create_unit_conversion(db, scope.business_id, payload)
    return Envelope(data=UnitConversionRead.model_validate(conv))


# ---------------------------------------------------------------------------
# Products & Services
# ---------------------------------------------------------------------------

@router.get("/catalogue/products", response_model=Envelope[list[ProductRead]])
def list_products(
    q: str | None = Query(default=None),
    active_only: bool = Query(default=True),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[ProductRead]]:
    _require_catalogue_read(scope)
    products = catalogue_service.list_products(db, scope.business_id, query=q, active_only=active_only)
    return Envelope(data=[ProductRead.model_validate(p) for p in products])


@router.post("/catalogue/products", response_model=Envelope[ProductRead], status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ProductRead]:
    scope.require_permission("inventory.create")
    product = catalogue_service.create_product(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=ProductRead.model_validate(product))


@router.get("/catalogue/products/{product_id}", response_model=Envelope[ProductRead])
def get_product(
    product_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ProductRead]:
    _require_catalogue_read(scope)
    product = catalogue_service.get_product(db, scope.business_id, product_id)
    return Envelope(data=ProductRead.model_validate(product))


@router.patch("/catalogue/products/{product_id}", response_model=Envelope[ProductRead])
def update_product(
    product_id: str,
    payload: ProductUpdate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ProductRead]:
    scope.require_permission("inventory.edit")
    product = catalogue_service.update_product(
        db, scope.business_id, scope.user.id, product_id, payload
    )
    return Envelope(data=ProductRead.model_validate(product))


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

@router.get("/customers", response_model=Envelope[list[CustomerRead]])
def list_customers(
    q: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[CustomerRead]]:
    if not (scope.has_permission("crm.view") or scope.has_permission("sales.view")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission: crm.view")
    customers = catalogue_service.list_customers(db, scope.business_id, query=q)
    return Envelope(data=[CustomerRead.model_validate(c) for c in customers])


@router.post("/customers", response_model=Envelope[CustomerRead], status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CustomerRead]:
    scope.require_permission("crm.create")
    customer = catalogue_service.create_customer(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=CustomerRead.model_validate(customer))


@router.get("/customers/{customer_id}", response_model=Envelope[CustomerRead])
def get_customer(
    customer_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CustomerRead]:
    if not (scope.has_permission("crm.view") or scope.has_permission("sales.view")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission: crm.view")
    customer = catalogue_service.get_customer(db, scope.business_id, customer_id)
    return Envelope(data=CustomerRead.model_validate(customer))


@router.patch("/customers/{customer_id}", response_model=Envelope[CustomerRead])
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CustomerRead]:
    scope.require_permission("crm.edit")
    customer = catalogue_service.update_customer(
        db, scope.business_id, scope.user.id, customer_id, payload
    )
    return Envelope(data=CustomerRead.model_validate(customer))
