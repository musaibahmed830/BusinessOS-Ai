# BusinessOS AI — Phase 0 Design Package

**Product:** BusinessOS AI — Universal AI Business Manager (Android & iOS mobile only)
**SRS:** v1.0, 06 December 2026 (authoritative contract)
**Date:** 07 December 2026
**Author:** Claude (AI coding assistant), per SRS §16.1 execution protocol

---

## 1. Requirements summary relevant to Phase 0 / Phase 1

Per SRS §16.1: "Read this entire SRS and summarise the requirements relevant to the requested phase."

### Phase 0 (Product foundation & technical design) — scope
Requirements freeze, user journeys, design system, architecture decision record, threat model, database ERD, API contract, test strategy, licence review, delivery pipeline. No feature coding beyond approved technical spikes.

### Phase 1 (Mobile shell, identity & tenancy) — scope
Flutter Android/iOS app, onboarding, sign-in, business creation, business switcher, roles, branches, settings, secure token storage, and a basic dashboard shell. Exit criterion: users can create a business, invite a test member, and see role-filtered navigation.

### Requirements the design must honour
- **Mobile-only** (§2.1): no customer-facing web app. Backend API exists but is not a web product.
- **Multi-tenancy** (§3.1, §9.1): RBAC, permissions scoped by business/branch/warehouse/module, view/create/edit/approve/delete/export separated, maker-checker for high-risk actions, immutable-style audit events.
- **Roles** (§3): Owner, Business Admin, Branch Manager, Accountant, Sales Staff, Inventory Staff, HR Manager, Read-only Auditor.
- **Identity** (§2.3, §8.1): email or phone verification, OAuth2/OIDC-compatible, short-lived access tokens, refresh rotation, MFA, device/session control, secure token storage (Android Keystore / iOS Keychain).
- **Business setup flow** (§2.3): account → business profile (name, country, currency, timezone, language, contact) → industry category → branch (+ warehouses, cash accounts, payment methods) → invite team with role templates → guided setup checklist → guided tour + safe demo data.
- **Offline** (§8.3): cache read-only data; allow offline drafts only for safe workflows; queue with idempotency keys; visible sync state per record.
- **Architecture** (§8.1, §8.2): Flutter + Riverpod/Bloc + go_router + Dio + Drift/SQLCipher; FastAPI + PostgreSQL + Celery/Redis + MinIO; mobile never connects directly to PostgreSQL; every query enforces tenant+branch server-side; event/outbox pattern; AI provider replaceable.
- **Non-functional** (§12): p95 API < 800 ms ordinary reads; no duplicate financial transactions on retry; daily encrypted backups; structured logs/observability with redaction; locale-aware formatting; dark/light mode; WCAG 2.2 AA targets; RTL for Urdu/Arabic.
- **Security** (§11): TLS everywhere; adaptive password hashing; MFA; refresh rotation; server-side authorization on every request; tenant isolation tests each release; no secrets in app binaries.
- **NFR dashboards** (§4.2): revenue vs profit distinction, metrics link to underlying records, date filters.

---

## 2. Assumptions, unresolved decisions, dependencies, risks

Per SRS §16.1: "List assumptions, unresolved decisions, dependencies and risks. Do not silently guess."

### 2.1 Confirmed decisions (product owner, 07 Dec 2026)
1. **Target market:** **Pakistan, retail/general store** — the launch niche. Urdu/Roman Urdu language priority matches SRS §5.3.
2. **Minimum OS versions:** **Android 8.0 (API 26)+ and iOS 15+**, mid-range device class (§12 Compatibility).
3. **AI deployment:** **Hybrid (end state)** — self-managed server (faster-whisper STT + local LLM via Ollama/llama.cpp) for the Phase 4 MVP voice, with on-device inference options evaluated for common phrases later. SRS §5.5 lists on-device inference as a "Later" capability, so this maps cleanly: server-first in Phase 4, on-device candidates in a later phase. The provider adapter interface (§8.2) keeps both replaceable.
4. **Initial languages:** English + Urdu + Roman Urdu (SRS §5.3). Architecture permits Punjabi/Arabic/Hindi later.
5. **First industry packs after universal core:** **Retail / General Store, Restaurant / Cafe, Wholesale / Distribution** (Phase 6 priority order to be validated by market pilots).

### 2.1b Still-open assumptions (tracked)
1. **Hosting:** A single region to start (e.g., AWS as appropriate for the confirmed market); backup in a second region/zone; residency requirements to be confirmed before Phase 1 launch config.
2. **Billing:** Free trial + tiered subscription (free, small, mid, large by users/branches) — to be confirmed before Phase 8 launch.
3. **Time & money:** decimal/fixed precision for money (PostgreSQL NUMERIC); UTC timestamps stored, business timezone for display. (Fixed by SRS §9.1 regardless.)
4. **Flutter toolchain:** Not installed in this sandbox. Phase 1 code will be authored in the workspace; the user must run `flutter create` + `flutter build` in their local Flutter environment. Build/screenshot verification requires the user's machine.

### 2.2 Unresolved decisions (tracked; must be confirmed)
1. ~~First commercial niche / launch segment (§19.1).~~ **Confirmed: Pakistan, retail/general store.**
2. Exact subscription tiers, free-trial length, AI usage quotas, data retention (§19).
3. ~~Whether the first AI model runs on-device, self-managed server, or both (§19.1).~~ **Confirmed: Hybrid (server-first MVP, on-device later).**
4. Cloud hosting region, backup location, data residency (§19.1).
5. ~~First 2–3 industry packs after universal core (§19.1).~~ **Confirmed: Retail/General Store, Restaurant/Cafe, Wholesale/Distribution (validation order TBD).**
6. Payment gateway, WhatsApp Business, and SMS providers for later phases (must be approved and cost-reviewed per §4.10, §10.2).
7. Reconciliation approach and exact tax config for the confirmed market (accounting localisation requires local expert review, §19).
8. ~~Minimum OS/device versions (§19.1).~~ **Confirmed: Android 8.0+ / iOS 15+.**

### 2.3 Dependencies
- Flutter SDK (user machine) for builds; Dart ≥ 3.x.
- Backend: Python 3.11+, FastAPI, SQLAlchemy/Alembic, PostgreSQL 15+; Redis + Celery later (licence review of Redis noted in §8.1).
- Open-source licence review required before commercial distribution for every component (SBOM, licence register, dependency vulnerability scan — §8.4). Not yet performed; flagged as Phase 0/8 activity.

### 2.4 Risks
| Risk | Mitigation |
|---|---|
| Universal scope delays launch (§19) | Build reliable general core first; one niche validated; modular packs later |
| Urdu/Roman Urdu voice quality varies (§19) | Benchmark STT with consented samples before Phase 4; allow transcript editing |
| Self-hosted AI slower/less accurate (§19) | Keep provider adapter replaceable; benchmark before committing |
| Mobile-only UX limits complex workflows (§19) | Tablet support, responsive layouts, exports; do not add web |
| Offline sync conflict/duplicate risk (§19) | Restrict offline writes to safe workflows in MVP; idempotency keys; server-authoritative conflict rules |
| Accounting localisation (§19) | Country-specific config + qualified-accountant review before production |
| Flutter toolchain absent in sandbox | User builds locally; CI later |

---

## 3. Phase 1 implementation plan (ordered tasks)

Per SRS §16.1: "Produce a phase-specific implementation plan with ordered tasks and estimated complexity."

Legend: **S** small (≤0.5 day), **M** medium (~1 day), **L** large (2–3 days), **XL** (1+ week).

### Mobile (Flutter)
| # | Task | Complexity |
|---|---|---|
| M1 | Project scaffold: Flutter app, lints, folders (core/features), theme (light+dark, design tokens per §7.3), localisation scaffolding | M |
| M2 | Routing with go_router: guarded routes (auth vs onboarding vs dashboard), deep-link skeleton | M |
| M3 | Secure token storage (flutter_secure_storage → Keystore/Keychain) + auth session state (Riverpod) | M |
| M4 | Onboarding flow: welcome, language picker (en/ur), sign-in, verification screen | L |
| M5 | Business creation wizard: profile, industry selection, branch, warehouse, cash account, payment methods | L |
| M6 | Business switcher (multi-business under one account) | M |
| M7 | Invite team: role templates + branch scope picker; membership pending state | M |
| M8 | Settings screens: business profile, branches, roles/permissions (read), modules, language, currency, tax (read), notifications, security | L |
| M9 | Dashboard shell: role-filtered navigation (bottom bar 4–5 destinations per §7.2), KPI cards, pending items, quick actions | L |
| M10 | Offline foundation: Drift/SQLCipher local DB, read cache, sync-queue skeleton with idempotency keys | L |
| M11 | Networking layer: Dio + typed API client, interceptors, auth refresh, structured errors | M |

### Backend (FastAPI)
| # | Task | Complexity |
|---|---|---|
| B1 | Project scaffold: FastAPI app, settings, OpenAPI, health endpoint, structured logging, error envelope | M |
| B2 | Identity: User, UserProfile, DeviceSession; sign-up (email/phone), verification OTP, sign-in, refresh rotation, MFA (later), logout/revoke | XL |
| B3 | Tenancy: Business, BusinessMembership, Role, Permission, RolePermission, Branch, Warehouse; server-side tenant/branch isolation middleware | L |
| B4 | Onboarding APIs: create business, select industries, create branch/warehouse, invite member (pending state) | L |
| B5 | Auth: adaptive password hashing, short-lived access tokens (JWT) + rotating refresh tokens, Keystore/Keychain-friendly | M |
| B6 | Audit: immutable-style AuditEvent logging for sensitive actions (actor, timestamp, device/session, action, entity, before/after) | M |
| B7 | Alembic migrations for Phase 1 schema; migration plan + rollback strategy (§16.2: no destructive migrations without plan) | M |

### Cross-cutting
| # | Task | Complexity |
|---|---|---|
| C1 | Permission matrix enforcement helpers (backend decorators + mobile route guards) | M |
| C2 | Tenant isolation tests (Business A must never read Business B) | M |
| C3 | Test plan: unit, domain/service, API integration, mobile widget tests for Phase 1 surface | L |
| C4 | CI (GitHub Actions): lint, format, test, build smoke | M |
| C5 | README + architecture decision record + changelog + known-limitations doc | S |

**Ordering:** Backend B1–B5 and Mobile M1–M3 are independent foundations; M11 depends on B2/B3 contracts; M5–M7 depend on M4 + backend. Tests written alongside each task.

---

## 4. Screen inventory & navigation map

Per SRS §16.1: "Produce/update screen inventory, navigation map…" (based on SRS Appendix B, scoped to Phase 1).

### Onboarding
Welcome → Language → Sign-in → Verification → Create business → Select industry → Branch setup → Invite team → Setup checklist

### Home
Dashboard (KPI cards, trend chart, pending items, quick actions) · Business/branch switcher · Quick action sheet · Daily briefing (stub in Phase 1)

### Navigation (bottom bar, §7.2)
1. **Home** — dashboard, alerts, shortcuts
2. **Modules** — role/industry-filtered (Sales, Inventory, Finance, CRM, HR placeholders in Phase 1)
3. **AI Assistant** — placeholder shell (full in Phase 4); mic action prominent but non-obstructive
4. **Activity** — notifications, approvals, tasks (stub)
5. **Profile / Settings**

### Settings
Business profile · Branches · Roles & permissions (read) · Modules · Language · Currency · Tax (read) · Notifications · Security · Integrations (read) · Export/delete (disabled until approved)

### Screen patterns applied (§7.4)
Onboarding wizard, list screens (search/filter/sort), create/edit forms (grouped fields, inline validation, draft, unsaved-changes warning), detail screens (tabs/timeline), empty/error/loading states, offline banner, RTL-aware.

---

## 5. Data model — Phase 1 entities (conceptual)

Per SRS §9 catalogue, scoped to Phase 1. Exact fields finalised in implementation; conceptual level is binding.

### Identity & tenancy
- **User** (UUID, email, phone, passwordHash, status, MFA config) — email or phone identity (§2.3)
- **UserProfile** (name, locale, avatar)
- **DeviceSession** (deviceId, refreshTokenHash, platform, lastSeen, revokedAt) — §8.1 refresh rotation/device control
- **Business** (name, country, currencyCode, timezone, language, contact, logo, registration/tax IDs, fiscalYearStart, plan, status)
- **BusinessMembership** (userId, businessId, role, branchScope[], status: pending/active, invitedBy)
- **Role** (key, name, isSystem)
- **Permission** (key, module, scope) — view/create/edit/approve/delete/export separated (§3.1)
- **RolePermission** (roleId, permissionId)
- **Branch** (businessId, name, code, address, timezone)
- **Warehouse** (branchId, name, code)
- **IndustryPack** (key, name) + **BusinessIndustry** (businessId, industryPackId, active)
- **BusinessSetting** (businessId, key, value) — CONFIGURABLE behaviour store

### Audit & operations (Phase 1)
- **AuditEvent** (businessId, actorUserId, deviceSessionId, action, entity, entityId, beforeSummary, afterSummary, timestamp) — append-only
- **Notification** (userId, businessId, type, payload, readAt)

### Integrity rules applied (§9.1)
Every tenant-owned row carries businessId; UUIDs; NUMERIC for money/quantities; UTC timestamps + business timezone; soft delete only where appropriate; audit history preserved; sensitive fields encrypted at rest.

---

## 6. API contracts — Phase 1 (v1)

Per SRS §10.1: REST/JSON over HTTPS, versioned `/v1`, OpenAPI, consistent envelopes, idempotency keys, cursor pagination, correlation IDs.

**Response envelope**
```
{ "data": ..., "meta": { "requestId": "...", "pagination": { "nextCursor": "..." } } }
{ "error": { "code": "VALIDATION_ERROR", "message": "...", "fieldErrors": [ ... ] } }
```

### Auth
- `POST /v1/auth/register` — { email|phone, password, locale } → verification required
- `POST /v1/auth/verify` — { email|phone, code, device } → tokens
- `POST /v1/auth/login` — { identifier, password, device } → { accessToken, refreshToken, sessionId }
- `POST /v1/auth/refresh` — { refreshToken } → rotates refresh token (§11)
- `POST /v1/auth/logout` / `DELETE /v1/sessions/{id}` — revoke
- `POST /v1/auth/mfa/enable` etc. — later

### Tenancy
- `POST /v1/businesses` — create business profile (validates name, country, currency, timezone, language, category)
- `GET /v1/businesses` — list for current user (business switcher)
- `PATCH /v1/businesses/{id}` — update settings
- `POST /v1/businesses/{id}/industries` — activate/deactivate industry packs (no data deletion, §4.1)
- `POST /v1/businesses/{id}/branches`, `GET`, `PATCH` — branches
- `POST /v1/businesses/{id}/warehouses`, `GET` — warehouses
- `POST /v1/businesses/{id}/members` — invite member (role + branch scope; membership pending until accepted)
- `GET /v1/businesses/{id}/members` — list memberships
- `GET /v1/roles`, `GET /v1/permissions` — role/permission catalogue (role-filtered navigation)
- `GET /v1/me` — current user profile + active business + permissions

### Contract rules
- Idempotency-Key header required on all POST/PATCH that create state.
- Tenant isolation enforced server-side on every query; never trust client.
- Rate limits by user, tenant, device, sensitive endpoint.
- Correlation ID in request/response headers; redaction of secrets and sensitive data in logs.

---

## 7. Permissions matrix — Phase 1

Per SRS §16.1. Roles per §3. Phase 1 enforces: identity, business, branch, warehouse, members, roles, settings (read/write by role).

| Capability | Owner | Business Admin | Branch Manager | Accountant | Sales Staff | Inventory Staff | HR Manager | Read-only Auditor |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Create/update business profile | ✓ | ✓ | – | – | – | – | – | – |
| Manage branches/warehouses | ✓ | ✓ | ✓ (own branch) | – | – | – | – | – |
| Invite/remove members | ✓ | ✓ | – | – | – | – | – | – |
| Manage roles/permissions | ✓ | ✓ | – | – | – | – | – | – |
| View all business records | ✓ | ✓ | own branch | finance scope | own scope | stock scope | HR scope | assigned only |
| Approve high-risk actions | ✓ (or maker-checker) | config | config | config | – | – | – | – |
| Export data | ✓ | config | config | config | – | – | – | only if granted |
| Delete business / ownership transfer | ✓ (re-auth + confirmation) | – | – | – | – | – | – | – |
| Access audit log | ✓ | ✓ | own branch | own scope | – | – | – | ✓ (read) |

Rules: maker-checker for configured thresholds (creator ≠ approver where segregation enabled); every sensitive action logs an AuditEvent; server-side authorisation on every request (§11 — hidden UI is not a security boundary).

---

## 8. Acceptance criteria — Phase 1

Per SRS §16.1: "Write acceptance criteria and test cases before implementing the feature." Derived from user stories US-01–US-08 and use cases UC-01–UC-12, scoped to Phase 1.

### Identity & onboarding
1. A new user can register with email or phone, complete verification, and reach the business setup flow (UC-01).
2. Business creation validates name, country, timezone, currency, and category; a default module set and setup checklist are created (UC-01 acceptance).
3. Language selection supports English, Urdu, and Roman Urdu foundations; RTL layout applies for Urdu (§7.5).
4. An invited member sees a pending membership until acceptance; after acceptance, role and branch scope are enforced server-side (UC-02).
5. Multi-business: a user can switch businesses; each switch filters all data and permissions to the selected business (US-01, §4.1).

### Role-filtered navigation & permissions
6. A user cannot see or reach modules, branches, or records outside their permissions — through UI **or** direct API calls (US-04, QA scenario "view-only user must not create via API").
7. Dashboard shows role-appropriate summary with a clear distinction between revenue and profit (§4.2); every metric links to underlying records where permitted.
8. Audit events are written for sensitive actions (login, invite, permission change, business update) with actor, timestamp, device/session, action, entity, before/after (§3.1, §11).

### Offline foundation
9. Read-only data is cached on device; an offline banner is visible; allowed low-risk drafts queue with idempotency keys and sync once with visible per-record sync state (§8.3).

### Security & quality
10. Tenant isolation: a request authenticated as a member of Business A with a tampered business ID must not return Business B records (QA §15.3, release gate).
11. No secrets (tokens, DB credentials, API keys) are stored in the app binary or source (§16.2).
12. Migrations are reversible or have a documented rollback plan (§16.2).
13. `flutter analyze` and `flutter test` pass; backend lint and pytest pass on CI (release gate).

---

## 9. Test plan — Phase 1

Per SRS §15 (QA strategy). Phase 1 covers identity/tenancy/permissions — release-critical.

### Unit
- Permission evaluation: role × permission × scope (branch) matrix; denial precedence.
- JWT/refresh rotation: expired access denied; rotated refresh invalidates old token.
- Business profile validation rules (country/currency/timezone/category).
- Date/timezone rendering (UTC stored, business tz displayed).

### Domain / service
- Membership invite → accept: role + branch scope correctly applied; invitee cannot self-escalate.
- Business creation: default modules + setup checklist created atomically (transaction).
- Audit event capture on sensitive actions; no audit loss on failure.

### API integration
- Register → verify → login → refresh → revoke cycle.
- **Tenant isolation:** Business A token + Business B ID in URL/body → 403 (QA §15.3 mandatory scenario).
- **View-only enforcement:** auditor token issuing POST/PATCH → 403 even if route exists (QA §15.3).
- Validation errors: envelope shape, field errors, 422/400 codes.
- Idempotency: same Idempotency-Key on business create → single record, second call returns original (QA §15.3 "submit twice must not create two").

### Mobile widget/UI
- Onboarding wizard navigation; form validation and unsaved-changes warning.
- Role-filtered bottom navigation renders only permitted destinations.
- Empty/error/loading/offline states render (never blank, §7.4).
- Dark/light mode; scalable text; screen-reader labels on key controls.

### Security
- IDOR attempts, role escalation, tenant leakage, insecure storage (Keystore/Keychain), rate limiting (§15.2).

### Release gates checked (§15.4)
No known tenant-isolation/auth/escalation defect; auth+tenancy test suite passes on CI; accessibility + RTL checks done for supported languages; app privacy disclosures and permission rationale drafted.

---

## 10. Decisions to confirm before Phase 1 (SRS §19.1)

1. Initial target country and launch niche.
2. Minimum supported Android/iOS versions and device class. (Provisional: Android 8.0+ / iOS 15+, mid-range devices.)
3. Whether the first AI model runs on-device, self-managed server, or both. (Provisional: self-managed server; on-device later.)
4. Initial supported languages and exact voice UX. (Provisional: English + Urdu + Roman Urdu; mic prominent but not exclusive.)
5. Cloud hosting region, backup location, data residency.
6. Subscription and billing model.
7. First 2–3 industry packs to prioritise after the universal core. (Provisional: Restaurant/Cafe, Retail/General Store, Wholesale/Distribution.)

---

## 11. Known limitations (environment)

- Flutter SDK is not installed in this sandbox. All Phase 1 Flutter source is authored in the workspace, but `flutter create`, `flutter build`, `flutter test`, and screenshots must run on the user's machine (or in CI once configured).
- Phase 1 delivers the mobile shell + identity/tenancy only. Sales, inventory, finance, and AI voice are later phases and will not be scaffolded early (SRS §16.2).
