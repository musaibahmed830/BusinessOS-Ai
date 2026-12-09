# BusinessOS AI — Phase 5 Design Package
## CRM, Purchasing, HR & Payroll, Tasks/Projects, Feature Settings & Remaining Functions

Aligned with **SRS v1.0** (§4.4, §4.7, §4.8, §4.9, §4.13, §16.1).

---

### 1. Screen Inventory & Navigation Map

| Route / Tab | Screen | Purpose | Permission / Feature Flag |
|---|---|---|---|
| `Home` tab | `DashboardScreen` | Role/feature-filtered quick actions + Global Search button + Switch Business modal | `dashboard.view` |
| `Modules` tab | `ModulesScreen` | Role + tenant `feature_*` toggle filtered module cards (Sales, Inventory, Customers & CRM, Finance, Purchases, People & HR, Tasks & Projects) | Per-module `.view` + `feature_*` |
| `AI` tab | `AiAssistantScreen` | Voice/chat assistant (gated by `feature_ai_assistant`) supporting Phase 5 Supplier/Lead/Task drafts & Payables/Approvals queries | Authenticated member |
| `Activity` tab | `ActivityScreen` | **2 tabs:** Unified Approvals Inbox (POs, Leave, Payroll, Draft Journals) + Audit Trail / Alerts | `audit.view` / module `.approve` |
| `Profile` tab | `ProfileScreen` | Working Business Profile edit, **Features & Modules On/Off switches**, Branches & Warehouses, Team Roles & Invite, Language & Region, Theme, Security/Sessions, Notifications | `settings.manage` / `user.manage` |
| `/purchases` | `PurchasesScreen` | Suppliers, Purchase Orders (Approve & Receive into Warehouse stock), Supplier Bills & Payments (GL auto-posted), Payables | `purchase.view` |
| `/customers` | `CustomersScreen` | Existing Customer Directory + **CRM Leads & Pipeline** + **Interactions & Customer Timeline** + Lead-to-Customer conversion | `crm.view` |
| `/hr` | `HrScreen` | Employees, Attendance check-in/out, Leave Requests (with Approve/Reject), Payroll Runs (Prepare -> Approve separation -> Pay with GL posting) | `hr.view` |
| `/tasks` | `TasksScreen` | Projects (with budget/status) & Tasks (priority, status toggle, assignee, checklist) | `business.view` / `hr.view` |
| Modal | `GlobalSearchSheet` | Search across permitted Customers, Products, Invoices, Suppliers, Leads, Tasks & Projects | `GET /v1/search` |

---

### 2. Data Model Additions (Phase 5)

- **Purchases (`backend/app/models/purchases.py`):**
  - `Supplier`, `PurchaseOrder`, `PurchaseOrderLine`, `SupplierBill`, `SupplierPayment`
- **CRM (`backend/app/models/crm.py`):**
  - `Lead`, `CRMInteraction`
- **HR & Payroll (`backend/app/models/hr.py`):**
  - `Employee`, `AttendanceRecord`, `LeaveRequest`, `PayrollRun`, `PayrollLine`
- **Tasks & Projects (`backend/app/models/tasks.py`):**
  - `Project`, `Task`

All tables enforce UUID primary keys, `business_id` tenant scoping, and UTC timestamps.

---

### 3. Key API Endpoints (`/v1`)

- **Tenancy, Settings & Global Search:**
  - `PATCH /v1/businesses/{id}` (edit business profile: name, email, phone, tax number, fiscal year start)
  - `GET/PUT /v1/businesses/{id}/settings` (persists `feature_sales`, `feature_inventory`, `feature_crm`, `feature_finance`, `feature_purchases`, `feature_hr`, `feature_tasks`, `feature_ai_assistant`, `allow_negative_stock`, `finance_maker_checker`, `ai_retain_audio`, `notifications_enabled`)
  - `GET /v1/search?q=...` (RBAC-filtered cross-entity search)
  - `GET /v1/approvals` (unified pending approval items)
- **Purchases (`/v1/purchases/*`):**
  - `GET/POST /v1/purchases/suppliers`, `PATCH /v1/purchases/suppliers/{id}`
  - `GET/POST /v1/purchases/orders`, `POST /v1/purchases/orders/{id}/approve`, `POST /v1/purchases/orders/{id}/receive`, `POST /v1/purchases/orders/{id}/cancel`
  - `GET/POST /v1/purchases/bills`, `POST /v1/purchases/bills/{id}/payments`, `GET /v1/purchases/payables`
- **CRM (`/v1/crm/*`):**
  - `GET/POST /v1/crm/leads`, `PATCH /v1/crm/leads/{id}`, `POST /v1/crm/leads/{id}/convert`
  - `GET/POST /v1/crm/interactions`, `GET /v1/crm/customers/{id}/timeline`
- **HR & Payroll (`/v1/hr/*`):**
  - `GET/POST /v1/hr/employees`, `PATCH /v1/hr/employees/{id}`
  - `GET/POST /v1/hr/attendance`
  - `GET/POST /v1/hr/leaves`, `POST /v1/hr/leaves/{id}/decide`
  - `GET/POST /v1/hr/payroll`, `POST /v1/hr/payroll/{id}/approve`, `POST /v1/hr/payroll/{id}/pay`
- **Tasks & Projects (`/v1/tasks/*`):**
  - `GET/POST /v1/tasks/projects`, `PATCH /v1/tasks/projects/{id}`
  - `GET/POST /v1/tasks/items`, `PATCH /v1/tasks/items/{id}`

---

### 4. Separation of Duties, Safety & Configurable Rules (§4.4, §4.8, §16.2)

1. **Payroll separation of duties:** `hr.create` creates `draft` payroll runs; `hr.approve` approves (`draft -> approved`); when `finance_maker_checker=true` or `hr_maker_checker=true`, the preparer cannot approve their own payroll run (`403`).
2. **Configurable payroll & tax rates:** No hardcoded country tax/social-security formulas; `base_salary`, `overtime_rate`, `deduction_rate`, `bonus`, `advance_deduction` are tenant/employee-configured.
3. **PO Receive & GL Posting:** Receiving PO items creates immutable positive `StockLedger` entries and updates `StockBalance`; posting a Supplier Bill creates a balanced GL journal (`Inventory/Purchases DR`, `Accounts Payable 2000 CR`), and Supplier Payment creates (`AP 2000 DR`, `Cash/Bank CR`).
4. **Feature Switches in Settings:** Owners/Managers (`settings.manage`) can enable or disable modules and operational controls anytime without losing historical data.
