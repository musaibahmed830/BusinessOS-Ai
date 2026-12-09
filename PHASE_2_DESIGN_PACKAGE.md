# BusinessOS AI — Phase 2 Design Package

**Product:** BusinessOS AI — Universal AI Business Manager (Android & iOS mobile only)
**SRS:** v1.0, 06 December 2026 (authoritative contract)
**Phase:** Phase 2 — Core catalogue, sales & inventory
**Exit criterion (SRS §16):** End-to-end sale and stock flow reconciles; tests cover permissions and idempotency.

---

## 1. Requirements Summary (SRS §4.2, §4.3, §4.5, §4.7, §9, §10, §15.3)

- **Catalogue & Units (§4.5):** Maintain products and services with SKU, barcode, category, unit of measure (with unit conversions, e.g. carton → pieces, kg → g), cost price, sale price, tax rate, reorder levels, and active/inactive state.
- **Customers (§4.7):** Maintain customer profiles (name, phone, email, address, tax number, credit limit) usable in POS/sales invoices and credit tracking.
- **Inventory & Warehouse (§4.5):**
  - Track stock balances per `(warehouse, product)` with reorder-level alerts.
  - Append-only **StockLedger** recording every movement (`receive`, `sale`, `return_restock`, `transfer_out`, `transfer_in`, `adjustment`) — never silently overwrite balances.
  - Prevent negative stock by default; controlled override only via explicit permission (`inventory.approve`) or setting.
  - Warehouse **StockTransfers** separate `dispatch` (`in_transit`, deducts source) from `receive` (`received`, credits destination) — mandatory QA rule §15.3.
  - Stock adjustments / write-offs require reason codes and audit logging.
- **Sales, POS, Payments & Returns (§4.3):**
  - Create POS receipts / sales invoices with product/service line items, line/invoice discounts, tax calculation, and customer selection (walk-in or named customer).
  - Support cash, card, bank transfer, mobile wallet, cheque, credit, and partial/split payments.
  - Support returns/refunds referencing the original invoice, validating returnable quantities and eligible refund amount (§15.3 mandatory QA), with optional restock and audit trail.
- **Dashboard Reconciliation (§4.2):** Real daily summary (`gross_sales`, `net_sales`, `collections`, `low_stock_count`), distinguishing gross vs net sales and never mislabelling revenue as profit.
- **Integrity, Security & Idempotency (§9.1, §10.1, §11):**
  - Tenant isolation (`X-Business-ID`) enforced server-side on every query.
  - Fixed-precision `NUMERIC(18,4)` / `Decimal` for all money & quantities; UTC timestamps.
  - `Idempotency-Key` support on create/post/payment/return/stock-mutation endpoints so retries never duplicate records (§15.3).
  - RBAC permission enforcement (`sales.*`, `inventory.*`, `crm.*`), audit events on sensitive actions (post invoice, refund, stock adjustment/write-off, transfer).

---

## 2. Assumptions, Unresolved Decisions, Dependencies & Risks

- **Assumptions:**
  1. Tax rates in Phase 2 are per-product percentage rates (default `0%`); full multi-jurisdiction tax codes and double-entry General Ledger postings land in Phase 3 (§16).
  2. Stock valuation uses product `cost_price` at movement time; FIFO/weighted-average accounting policy selection lands in Phase 3 after accountant review (§4.5).
  3. Negative stock is disabled by default; only users with `inventory.approve` may pass `allow_negative=true` on stock adjustments.
- **Dependencies:** Phase 1 identity, tenancy, branches, warehouses, RBAC, and audit services.
- **Risks & Mitigations:**
  - *Duplicate POS checkouts / payments on retry:* Mitigated by server-side `idempotency_records` table keyed by `(business_id, endpoint, idempotency_key)` + request hash check.
  - *Race conditions on stock balance updates:* Mitigated by atomic DB transactions and row-level updates within `Session`.
  - *Over-refunding or returning more than sold:* Mitigated by tracking `returned_quantity` per `SalesInvoiceLine` and `refunded_amount` per `SalesInvoice` inside a DB transaction.

---

## 3. Implementation Plan (Ordered Tasks)

| # | Layer | Task | Complexity |
|---|---|---|---|
| P2-B1 | Backend | Data models: `IdempotencyRecord`, `Category`, `UnitOfMeasure`, `UnitConversion`, `Product`, `Customer`, `StockBalance`, `StockLedger`, `StockTransfer`, `StockTransferLine`, `SalesInvoice`, `SalesInvoiceLine`, `Payment`, `SalesReturn`, `SalesReturnLine` | L |
| P2-B2 | Backend | Alembic migration (`phase2_catalogue_sales_inventory`) + rollback downgrade | M |
| P2-B3 | Backend | Idempotency helper + Pydantic schemas (`catalogue`, `inventory`, `sales`, `customers`) | M |
| P2-B4 | Backend | Domain services: catalogue/units, customers, stock ledger/receiving/transfers/adjustments, sales/POS/payments/returns, dashboard summary | XL |
| P2-B5 | Backend | FastAPI `/v1` routers + RBAC permissions + AuditEvent logging | L |
| P2-B6 | Backend | Pytest suite covering E2E sale→stock reconciliation, idempotency, permissions, tenant isolation, transfer in-transit, return limits | L |
| P2-M1 | Mobile | Typed Dart models & repositories (`CatalogueRepository`, `InventoryRepository`, `CustomersRepository`, `SalesRepository`, `DashboardRepository`) | L |
| P2-M2 | Mobile | Catalogue & Inventory screens (products list/form, stock levels, receive/adjust sheets, transfers, stock ledger) | L |
| P2-M3 | Mobile | Customers screen (list, search, create/edit) | M |
| P2-M4 | Mobile | POS checkout, Invoices list, Invoice detail (record payment, return/refund) | XL |
| P2-M5 | Mobile | Wire `DashboardScreen`, `ModulesScreen`, and `router.dart`; add widget tests & run `flutter analyze` / `flutter test` | M |

---

## 4. Screen Inventory & Navigation Map

- **Home (`DashboardScreen`):** Live Gross sales, Net sales, Collections, Low stock KPIs + Quick actions (`New sale`, `Stock`, `Customers`) wired to routes.
- **Modules (`ModulesScreen`):** Role-filtered module tiles:
  - **Sales & POS** → `/sales/pos` (POS Checkout) & `/sales/invoices` (Invoices & Receipts → `/sales/invoices/:id` Detail / Payment / Return)
  - **Inventory** → `/inventory` (Tabbed: Products, Stock Levels, Transfers, Stock Ledger; Product create/edit sheet/screen)
  - **Customers (CRM)** → `/customers` (Customer list, search, create/edit)

---

## 5. Data Model Summary

- **Catalogue & Customers:** `categories`, `units_of_measure`, `unit_conversions`, `products`, `customers`.
- **Inventory:** `stock_balances` (unique per `business_id, warehouse_id, product_id`), `stock_ledger` (immutable append-only), `stock_transfers`, `stock_transfer_lines`.
- **Sales & Payments:** `sales_invoices`, `sales_invoice_lines`, `payments`, `sales_returns`, `sales_return_lines`.
- **Reliability:** `idempotency_records`.

---

## 6. API Contracts (`/v1`, `X-Business-ID` required)

- **Catalogue:**
  - `GET/POST /v1/catalogue/categories`
  - `GET/POST /v1/catalogue/units`, `POST /v1/catalogue/unit-conversions`
  - `GET/POST /v1/catalogue/products`, `GET/PATCH /v1/catalogue/products/{id}`
- **Customers:**
  - `GET/POST /v1/customers`, `GET/PATCH /v1/customers/{id}`
- **Inventory:**
  - `GET /v1/inventory/stock` (filter by `warehouse_id`, `low_stock_only`)
  - `GET /v1/inventory/ledger` (filter by `warehouse_id`, `product_id`)
  - `POST /v1/inventory/receiving` (`Idempotency-Key`)
  - `POST /v1/inventory/adjustments` (`Idempotency-Key`, requires `inventory.approve` for negative write-off / override)
  - `GET/POST /v1/inventory/transfers` (`Idempotency-Key`, creates `in_transit`, deducts source)
  - `POST /v1/inventory/transfers/{id}/receive` (`Idempotency-Key`, marks `received`, adds destination)
- **Sales & POS:**
  - `GET/POST /v1/sales/invoices` (`Idempotency-Key` on POST; deducts stock for `track_stock` products, applies initial payment if provided)
  - `GET /v1/sales/invoices/{id}`
  - `POST /v1/sales/invoices/{id}/payments` (`Idempotency-Key`)
  - `POST /v1/sales/invoices/{id}/returns` (`Idempotency-Key`, requires `sales.approve` for refund approval)
- **Dashboard:**
  - `GET /v1/dashboard/summary`

---

## 7. Permissions Matrix (Phase 2)

| Capability | Owner / Admin | Branch Manager | Accountant | Sales Staff | Inventory Staff | Read-only Auditor |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| View catalogue (for POS / inventory) | ✓ | ✓ | ✓ (view) | ✓ | ✓ | ✓ |
| Create / edit products & units | ✓ | ✓ | – | – | ✓ | – |
| View / manage customers | ✓ | ✓ | – | ✓ | – | ✓ (view) |
| Create POS sale / invoice / payment | ✓ | ✓ | – | ✓ | – | – |
| Approve refund / return | ✓ | ✓ | – | – | – | – |
| Receive stock / transfer stock | ✓ | ✓ | – | – | ✓ | – |
| Approve stock write-off / negative override | ✓ | ✓ | – | – | – | – |
| View stock balances & ledger | ✓ | ✓ | – | – | ✓ | ✓ |

---

## 8. Acceptance Criteria & Mandatory Test Cases

1. **End-to-end sale & stock reconciliation:** Create product → receive 10 units → sell 3 units → `StockBalance == 7`, `StockLedger` has `+10` and `-3`, invoice total & paid amounts reconcile.
2. **Idempotency (§15.3):** Submitting `POST /v1/sales/invoices` or `POST /v1/sales/invoices/{id}/payments` twice with the same `Idempotency-Key` creates only 1 invoice / 1 payment and deducts stock only once.
3. **Transfer in-transit rule (§15.3):** Creating a transfer deducts source warehouse immediately (`in_transit`); destination warehouse balance does NOT increase until `POST /transfers/{id}/receive`.
4. **Return & refund limits (§15.3):** Return must reference original invoice, cannot return more than purchased quantity, and cannot refund more than eligible amount.
5. **Negative stock prevention:** Selling or adjusting below `0` is rejected with `400/409` unless explicitly permitted.
6. **Permissions & tenant isolation (§15.3):**
   - `read_only_auditor` cannot POST products, customers, invoices, payments, or stock movements (`403`).
   - `sales_staff` cannot create products, receive stock, or approve refunds (`403`).
   - Business A user with Business B `X-Business-ID` or Business B product/warehouse/invoice ID receives `403`/`404`.
