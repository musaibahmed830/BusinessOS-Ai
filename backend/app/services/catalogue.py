"""Catalogue & customer domain services — Phase 2 (SRS §4.5, §4.7)."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogue import Category, Customer, Product, UnitConversion, UnitOfMeasure
from app.schemas.phase2 import (
    CategoryCreate,
    CustomerCreate,
    CustomerUpdate,
    ProductCreate,
    ProductUpdate,
    UnitConversionCreate,
    UnitCreate,
)
from app.services.audit import write_audit

DEFAULT_UNITS = [
    ("Piece", "pcs"),
    ("Kilogram", "kg"),
    ("Gram", "g"),
    ("Litre", "L"),
    ("Carton", "ctn"),
    ("Box", "box"),
]


def ensure_default_units(db: Session, business_id: str) -> None:
    existing = db.scalar(
        select(UnitOfMeasure.id).where(UnitOfMeasure.business_id == business_id).limit(1)
    )
    if existing is not None:
        return
    for name, symbol in DEFAULT_UNITS:
        db.add(UnitOfMeasure(business_id=business_id, name=name, symbol=symbol))
    db.commit()


def list_categories(db: Session, business_id: str) -> list[Category]:
    return list(
        db.scalars(
            select(Category)
            .where(Category.business_id == business_id)
            .order_by(Category.name)
        ).all()
    )


def create_category(db: Session, business_id: str, payload: CategoryCreate) -> Category:
    existing = db.scalar(
        select(Category).where(
            Category.business_id == business_id,
            Category.name == payload.name.strip(),
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Category with this name already exists")
    if payload.parent_id:
        parent = db.scalar(
            select(Category).where(Category.id == payload.parent_id, Category.business_id == business_id)
        )
        if parent is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Parent category not found")
    cat = Category(business_id=business_id, name=payload.name.strip(), parent_id=payload.parent_id)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def list_units(db: Session, business_id: str) -> list[UnitOfMeasure]:
    ensure_default_units(db, business_id)
    return list(
        db.scalars(
            select(UnitOfMeasure)
            .where(UnitOfMeasure.business_id == business_id)
            .order_by(UnitOfMeasure.name)
        ).all()
    )


def create_unit(db: Session, business_id: str, payload: UnitCreate) -> UnitOfMeasure:
    existing = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.business_id == business_id,
            UnitOfMeasure.symbol == payload.symbol.strip(),
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Unit with this symbol already exists")
    unit = UnitOfMeasure(
        business_id=business_id,
        name=payload.name.strip(),
        symbol=payload.symbol.strip(),
    )
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return unit


def list_unit_conversions(db: Session, business_id: str) -> list[UnitConversion]:
    return list(
        db.scalars(
            select(UnitConversion).where(UnitConversion.business_id == business_id)
        ).all()
    )


def create_unit_conversion(
    db: Session, business_id: str, payload: UnitConversionCreate
) -> UnitConversion:
    if payload.from_unit_id == payload.to_unit_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Source and target units must differ")
    from_u = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.id == payload.from_unit_id, UnitOfMeasure.business_id == business_id
        )
    )
    to_u = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.id == payload.to_unit_id, UnitOfMeasure.business_id == business_id
        )
    )
    if from_u is None or to_u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unit not found")
    existing = db.scalar(
        select(UnitConversion).where(
            UnitConversion.business_id == business_id,
            UnitConversion.from_unit_id == payload.from_unit_id,
            UnitConversion.to_unit_id == payload.to_unit_id,
        )
    )
    if existing is not None:
        existing.factor = payload.factor
        db.commit()
        db.refresh(existing)
        return existing
    conv = UnitConversion(
        business_id=business_id,
        from_unit_id=payload.from_unit_id,
        to_unit_id=payload.to_unit_id,
        factor=payload.factor,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def list_products(
    db: Session, business_id: str, query: str | None = None, active_only: bool = True
) -> list[Product]:
    stmt = select(Product).where(Product.business_id == business_id)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(
            Product.name.ilike(q) | Product.sku.ilike(q) | Product.barcode.ilike(q)
        )
    return list(db.scalars(stmt.order_by(Product.name)).all())


def get_product(db: Session, business_id: str, product_id: str) -> Product:
    product = db.scalar(
        select(Product).where(Product.id == product_id, Product.business_id == business_id)
    )
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def create_product(
    db: Session, business_id: str, actor_user_id: str, payload: ProductCreate
) -> Product:
    sku = payload.sku.strip() if payload.sku and payload.sku.strip() else None
    if sku:
        existing = db.scalar(
            select(Product).where(Product.business_id == business_id, Product.sku == sku)
        )
        if existing is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "A product with this SKU already exists")
    if payload.category_id:
        cat = db.scalar(
            select(Category).where(
                Category.id == payload.category_id, Category.business_id == business_id
            )
        )
        if cat is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    if payload.unit_id:
        unit = db.scalar(
            select(UnitOfMeasure).where(
                UnitOfMeasure.id == payload.unit_id, UnitOfMeasure.business_id == business_id
            )
        )
        if unit is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Unit not found")

    track_stock = payload.track_stock if payload.track_stock is not None else (payload.item_type == "product")
    product = Product(
        business_id=business_id,
        category_id=payload.category_id,
        unit_id=payload.unit_id,
        item_type=payload.item_type,
        name=payload.name.strip(),
        sku=sku,
        barcode=payload.barcode.strip() if payload.barcode else None,
        description=payload.description,
        cost_price=payload.cost_price,
        sale_price=payload.sale_price,
        tax_rate=payload.tax_rate,
        reorder_level=payload.reorder_level,
        track_stock=track_stock,
    )
    db.add(product)
    db.flush()
    write_audit(
        db,
        action="catalogue.product.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="product",
        entity_id=product.id,
        after={"name": product.name, "sku": product.sku, "sale_price": str(product.sale_price)},
        commit=False,
    )
    db.commit()
    db.refresh(product)
    return product


def update_product(
    db: Session, business_id: str, actor_user_id: str, product_id: str, payload: ProductUpdate
) -> Product:
    product = get_product(db, business_id, product_id)
    updates = payload.model_dump(exclude_unset=True)
    if "sku" in updates and updates["sku"]:
        sku = updates["sku"].strip()
        dup = db.scalar(
            select(Product).where(
                Product.business_id == business_id,
                Product.sku == sku,
                Product.id != product.id,
            )
        )
        if dup is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "A product with this SKU already exists")
        updates["sku"] = sku
    before = {"name": product.name, "sale_price": str(product.sale_price), "is_active": product.is_active}
    for k, v in updates.items():
        setattr(product, k, v)
    write_audit(
        db,
        action="catalogue.product.update",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="product",
        entity_id=product.id,
        before=before,
        after={"name": product.name, "sale_price": str(product.sale_price), "is_active": product.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(product)
    return product


def list_customers(db: Session, business_id: str, query: str | None = None) -> list[Customer]:
    stmt = select(Customer).where(Customer.business_id == business_id, Customer.is_active.is_(True))
    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(Customer.name.ilike(q) | Customer.phone.ilike(q) | Customer.email.ilike(q))
    return list(db.scalars(stmt.order_by(Customer.name)).all())


def get_customer(db: Session, business_id: str, customer_id: str) -> Customer:
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id)
    )
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    return customer


def create_customer(
    db: Session, business_id: str, actor_user_id: str, payload: CustomerCreate
) -> Customer:
    customer = Customer(
        business_id=business_id,
        name=payload.name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        email=str(payload.email) if payload.email else None,
        address=payload.address,
        tax_number=payload.tax_number,
        credit_limit=payload.credit_limit,
        notes=payload.notes,
    )
    db.add(customer)
    db.flush()
    write_audit(
        db,
        action="crm.customer.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="customer",
        entity_id=customer.id,
        after={"name": customer.name, "phone": customer.phone},
        commit=False,
    )
    db.commit()
    db.refresh(customer)
    return customer


def update_customer(
    db: Session, business_id: str, actor_user_id: str, customer_id: str, payload: CustomerUpdate
) -> Customer:
    customer = get_customer(db, business_id, customer_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(customer, k, v)
    db.commit()
    db.refresh(customer)
    return customer
