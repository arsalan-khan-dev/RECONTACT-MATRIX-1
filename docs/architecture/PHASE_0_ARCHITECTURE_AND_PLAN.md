# ReconTact Matrix — Phase 0: Architecture & Planning Document

> **Attribution Convention:**
> - **[Proposal Requirement]** — Directly specified in [ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx) (primary source of truth).
> - **[Architectural Recommendation]** — Engineering design decision, refinement, or structural addition proposed to fulfill the proposal safely and modularly.

---

## 1. Workspace Analysis

At Phase 0 inspection of `e:\ReconTact Matrix`:
- **Existing Directory:** `DOCS/` (standardized to `docs/` in Phase 1).
- **Existing Files:** `ReconTact Matrix Project Proposal.docx` (29,463 bytes).
- **Version Control:** No `.git` repository existed prior to Phase 1 initialization.
- **Implementation State:** Clean baseline with zero pre-existing source code, containers, or dependencies.

---

## 2. Proposal Analysis

The proposal (*ReconTact Matrix — AI-Assisted Autonomous Web and API Security Assessment Platform*, Aleena Malik, `BsCys25F-0201`, Dept. of Cyber Security, Shifa Tameer e Millat University) defines:
- **Core Problem:** Fragmented assessment tools, high scanner false-positive rates, weak generic scanner coverage for API authorization flaws (BOLA/BFLA), and risk of out-of-scope or disruptive active testing.
- **Guiding Principle:** Automation assists rather than replaces human judgment; AI analyzes sanitized findings and proposes validation steps, while a **Human-in-the-Loop (HITL)** approval gate and **backend scope enforcement** govern active testing.
- **Seven Functional Modules:** (1) Target Management & Scope Configuration, (2) Reconnaissance & Attack Surface Discovery, (3) Web Application Security Testing, (4) Custom REST API Security Testing Engine, (5) AI-Assisted Security Intelligence, (6) Human Approval & Controlled Testing, (7) Vulnerability Management & Reporting.
- **Methodology & Timeline:** Iterative 2-week Agile-inspired increments across a 16-week semester, validated exclusively in isolated local lab environments (e.g., OWASP Juice Shop) during Week 15, followed by documentation and demonstration in Week 16.
- **Explicit Constraints & Non-Goals:** Conservative rate limits, non-destructive/read-only validation payloads, no DoS or password guessing, no data extraction, no GraphQL/WebSocket testing, no CI/CD/continuous monitoring, and no enterprise-scale multi-tenancy in the initial semester build.

### Key Architectural Clarifications Identified During Analysis
1. **[Architectural Recommendation] Passive vs. Active Execution Gate:** Split assessment execution into **Tier 1 (Automated Discovery & Passive/Read-Only Analysis)** and **Tier 2 (Human-Approved Controlled Validation)** so crawling/passive inventory runs smoothly while active validation always requires explicit human approval.
2. **[Architectural Recommendation] Multi-Layer Scope Enforcement:** Enforce scope both in a centralized Python `ScopedHttpClient` and inside Playwright `page.route`, ZAP Context rules, and Nuclei allowlists.
3. **[Architectural Recommendation] Isolated Lab Exception Handling:** Maintain an unconditional denylist for platform infrastructure (Postgres, Redis, FastAPI, ZAP API, cloud metadata `169.254.169.254`) while permitting explicitly authorized lab targets on an isolated `lab_net` bridge.

---

## 3. Project Vision

**[Proposal Requirement]** ReconTact Matrix is a centralized web platform that unifies authorized web application and REST API security assessments into one controlled workflow—covering target/scope definition, reconnaissance, web and API testing, finding normalization, AI-assisted triage and explanation, human-approved validation, CVSS v3.1 scoring, audit logging, and structured reporting.

**[Architectural Recommendation]** Architecturally, it is designed as a **modular cybersecurity operations workbench**: deterministic in scope enforcement, auditable in state transitions, decoupled between control plane and execution workers, and transparent in separating verified evidence from advisory AI output.

---

## 4. Functional Requirements

### Proposal Requirements (`[Proposal Requirement]`)
1. **Target & Scope Management:** Register target base URL, permitted domains/subdomains, permitted API endpoints, path exclusions, scan intensity, and request-rate limits; require explicit user authorization confirmation before assessment execution; persist scope snapshots per assessment.
2. **Backend Scope Enforcement:** Validate every outgoing request against configured scope rules regardless of originating engine or AI suggestion.
3. **Reconnaissance & Attack Surface Discovery:** Headless Playwright crawl (including JS-rendered content) capturing pages, links, forms, parameters, frameworks/technologies, and API routes (from traffic, client scripts, and imported specs) into a searchable/filterable inventory.
4. **Web Security Assessment:** Orchestrate OWASP ZAP (via API) and Nuclei (restricted to approved templates) using non-destructive checks for SQLi, XSS, broken access control, IDOR, security misconfiguration, auth/session flaws, sensitive information exposure, and safely verifiable SSRF.
5. **REST API Security Assessment:** Custom Python engine importing OpenAPI/Swagger specs and crawled endpoints to assess missing/weak authentication, BOLA and BFLA (via multi-account test replay), mass assignment, and excessive data exposure.
6. **AI Security Intelligence:** Provider-independent backend layer analyzing sanitized normalized findings to identify likely false positives, explain findings in plain language, recommend authorized validation tests, surface cross-finding relationships, draft remediation, and summarize assessments—labeled strictly as advisory, with zero direct network access.
7. **Human Approval & Controlled Testing:** Queue proposed active validation tests with action details and risk context; allow user approve/reject; execute approved tests within scope/rate limits; support assessment pause and stop at any time; record all proposals, decisions, requests, and outcomes in an audit log.
8. **Vulnerability Management & Reporting:** Centralized findings view with severity, CVSS v3.1 base score + vector string + contextual user adjustment, confidence level (including test confirmation), evidence, deduplication, remediation advice, assessment history comparison, and downloadable reports.

### Architectural Recommendations (`[Architectural Recommendation]`)
9. **Platform Authentication & RBAC:** Authenticated operator accounts (`admin`, `analyst`, `viewer`) so every approval and audit entry is attributable to an actor.
10. **Encrypted Test-Account Vault:** Secure storage of target test credentials used by Playwright and API BOLA/BFLA replay, never exposed to UI or AI.
11. **Real-Time Stage Progress & Resilience:** Per-stage job status tracking and checkpointing so partial discovery/findings survive scanner timeouts or user-triggered stops.

---

## 5. Non-Functional Requirements

| Quality Attribute | Specification | Source |
| :--- | :--- | :--- |
| **Safety & Non-Destructiveness** | Conservative request rates, read-only/benign payloads, zero DoS/brute-force/data-modification checks. | `[Proposal Requirement]` |
| **Auditability** | Immutable append-only audit trail for authorization attestations, scope blocks, AI suggestions, approvals, validations, and pause/stop actions. | `[Proposal Requirement]` |
| **Modularity** | Clear separation between API routes, business services, data repositories, scanner adapters, and AI providers. | `[Architectural Recommendation]` |
| **Reliability & Fault Isolation** | Long scans execute in Celery workers; failure of one tool stage does not corrupt persisted recon or prior findings. | `[Architectural Recommendation]` |
| **Security & Privacy** | Encrypted credentials at rest, strict secret redaction in logs, sanitized AI payloads, strict backend RBAC and input validation. | `[Proposal Requirement]` + `[Rec.]` |
| **Usability** | High-signal, uncluttered cybersecurity workbench UI with consistent loading, empty, and error states. | `[Architectural Recommendation]` |
| **Reproducibility** | Containerized deployment via Docker Compose and `.env` configuration. | `[Proposal Requirement]` |

---

## 6. System Architecture

ReconTact Matrix uses a **Containerized Modular Monolith + Asynchronous Worker Pipeline**:

- **Presentation Tier:** React + TypeScript + Tailwind CSS + Recharts communicating via HTTPS REST JSON.
- **Control Plane (FastAPI):** Authentication, Pydantic validation, domain services, AI abstraction layer, report orchestration, and audit logging.
- **State & Broker:** PostgreSQL (SQLAlchemy 2.0 + Alembic) and Redis (Celery broker, pause/stop control flags, rate-limit buckets).
- **Execution Plane (Celery Workers + Scanners):** Centralized `ScopeEnforcer` + `ScopedHttpClient` gating Playwright, OWASP ZAP container, Nuclei CLI, and the custom Python REST API engine, feeding into a unified `Normalizer` and CVSS v3.1 calculator.

---

## 7. Architecture Decisions and Rationale

| Decision ID | Decision | Alternatives Considered | Rationale |
| :--- | :--- | :--- | :--- |
| **AD-01** | **Modular Monolith Backend (FastAPI) + Celery Workers** | Microservices per scanner/AI module | Ideal for a single semester developer: shared Pydantic schemas, unified DB transactions, zero distributed RPC overhead. |
| **AD-02** | **Two-Tier Execution Gate (Tier 1 Passive/Discovery vs. Tier 2 Approved Active Validation)** | Blocking every HTTP request on approval vs. running active scans unapproved | Preserves automated recon/passive detection while guaranteeing explicit human approval before any active test runs. |
| **AD-03** | **Defense-in-Depth Scope Enforcement (`ScopedHttpClient` + Tool Rules)** | Validating only the initial target URL | Pushes scope rules into Playwright `page.route`, ZAP Context exclusions, Nuclei target lists, and redirect checks. |
| **AD-04** | **Provider-Neutral Thin AI Wrapper (`google-genai` + adapter)** | LangChain / LlamaIndex | Keeps prompt templates, secret sanitization, token budgets, and Pydantic JSON validation deterministic. |
| **AD-05** | **Playwright HTML-to-PDF for Report Export** | WeasyPrint / ReportLab | Reuses Playwright already required in the stack with zero extra OS rendering dependencies. |
| **AD-06** | **PostgreSQL JSONB for Flexible Evidence & Schemas** | Separate NoSQL database | Supports heterogeneous scanner evidence alongside relational integrity. |

---

## 8. Frontend Architecture

- **Stack:** React, TypeScript, Vite, Tailwind CSS, Recharts, React Router, TanStack Query, React Hook Form + Zod, Lucide React.
- **Shell:** Fixed collapsible left sidebar + sticky header (breadcrumbs, live assessment status/pause/stop, user menu) + main workspace.
- **Views:** Dashboard, Targets, Assessments (overview + history), Reconnaissance, Assets, Web Assessment, API Assessment, Findings, Approvals, Reports, Audit Logs, Settings.
- **Reusable Components:** `DataTable<T>`, `FormField`, `Card`, `Badge`, `DetailDrawer`, `ConfirmModal`, `SkeletonBlock`, `EmptyState`, `ErrorState`.

---

## 9. Backend Architecture

Layered separation inside `backend/app/`:
- `api/v1/` — Thin FastAPI routers, auth/RBAC dependencies.
- `schemas/` — Pydantic v2 DTOs (`*Create`, `*Update`, `*Read`, `NormalizedFinding`).
- `services/` — Domain logic, state-machine validation, audit triggers.
- `repositories/` — SQLAlchemy 2.0 data access.
- `models/` — SQLAlchemy 2.0 ORM definitions.
- `core/` — `pydantic-settings` config, Argon2id + PyJWT security, Fernet encryption, redacting `structlog`, domain exception handlers.
- `workers/` — Celery tasks & Redis control flags.
- `engines/` — `scope`, `recon`, `web`, `api_security`, `processing`, `ai`, `reporting`.

---

## 10. Database Architecture

PostgreSQL + SQLAlchemy 2.0 + Alembic (UUID primary keys, UTC `TIMESTAMPTZ` timestamps):
- **Phase 1 Essential:** `users` (with `UserRole` enum: `admin`, `analyst`, `viewer`).
- **Phase 2–6 Entities:** `projects` (optional light grouping), `targets`, `target_credentials` (encrypted), `scope_rules`, `assessments`, `assessment_jobs`, `discovered_assets`, `endpoints`, `findings`, `finding_evidence`, `risk_assessments`, `ai_analysis_records`, `approval_records`, `audit_logs`, `reports`.
- **Post-MVP:** Normalized `roles` permission matrix.

---

## 11. Assessment Orchestration

- **Lifecycle:** `draft` → `running` ↔ `paused` → `awaiting_approval` → `running` (validation) → `completed` | `stopped` | `failed`.
- **Pipeline:** `recon_task` → `passive_and_safe_checks` → `normalize_task` → `ai_triage_task` → `awaiting_approval` → `approved_validation_task`.
- **Pause/Stop:** Redis control flags checked between URLs/batches; ZAP scan paused/stopped via API; partial findings preserved.

---

## 12. Reconnaissance Architecture

- Controlled, authorized discovery only (no stealth/evasion or brute-force busting).
- Playwright headless crawler with `context.route("**/*", scope_route_handler)`, DOM/form extractor, XHR/Fetch network tap, header/DOM technology fingerprinter, and OpenAPI 3.x / Swagger 2.0 importer.

---

## 13. Web Security Assessment Architecture

- **OWASP ZAP:** Sibling container controlled via authenticated API; per-assessment Context with Include/Exclude regexes; conservative non-destructive scan policy.
- **Nuclei:** Subprocess (`shell=False`) restricted to `config/nuclei_approved_templates.yaml` (no `dos`, `fuzz`, `bruteforce`, `intrusive`).
- Unified normalization to `NormalizedFinding` with sanitized evidence and confidence levels (`tentative`, `firm`, `confirmed`).

---

## 14. API Security Assessment Architecture

- Custom Python engine (`app/engines/api_security/`) consuming OpenAPI specs and crawled XHR endpoints.
- **Tier 1 (Passive/Read-Only):** Auth presence checks, security headers/CORS, excessive data exposure, input schema surface review.
- **Tier 2 (Human-Approved Lab Validation):** Multi-account replay for BOLA (API1:2023) and BFLA (API5:2023) using encrypted test accounts, plus safe mass-assignment probes.

---

## 15. AI Architecture

- `BaseLlmProvider` abstraction (`GeminiProvider`, `OpenAICompatibleProvider`, `MockLlmProvider`).
- Mandatory `AiPayloadSanitizer` stripping auth headers, cookies, tokens, and PII before external calls.
- Strict Pydantic JSON validation of AI responses; out-of-scope URLs dropped; zero direct network access; all outputs marked `is_advisory = True`.

---

## 16. Human Approval and Audit Architecture

- Every Tier 2 active validation action requires an explicit `ApprovalRecord` (`pending` → `approved` / `rejected`).
- Workers re-verify `ScopeEnforcer` and Redis `RUN` flags immediately before execution.
- Append-only `audit_logs` capture actor, timestamp, action, target, and outcome.

---

## 17. Scope Enforcement Architecture

- Canonical URL normalization (resolving `..`, ports, punycode).
- Unconditional infrastructure denylist (`postgres`, `redis`, `backend`, `zap`, `169.254.169.254`) with explicit allowlist support for registered isolated lab targets.
- `ScopedHttpClient` disables automatic redirects (`follow_redirects=False`) and validates every `3xx Location` before following, backed by Redis token-bucket rate limiting.

---

## 18. Vulnerability Management

- Lifecycle: `open` → `triaged` → (`false_positive` | `accepted_risk` | `remediated`) → `reopened`.
- Deterministic FIRST CVSS v3.1 base score + vector string; separate `risk_assessments` for contextual severity overrides.
- SHA-256 `fingerprint_hash` deduplication across tools and cross-run diff classification (`New`, `Persisting`, `Resolved`).

---

## 19. Reporting Architecture

- Report types: Technical Assessment, Executive Summary, API Security, Vulnerability/Remediation, Asset Inventory.
- Jinja2 HTML templates exported to PDF (via Playwright), HTML, JSON, and Markdown—embedding scope, timestamps, sanitized evidence, and Proposal §6.2 limitations disclaimer.

---

## 20. Security Architecture

- Argon2id password hashing + PyJWT short-lived tokens + RBAC (`admin`, `analyst`, `viewer`).
- Fernet-encrypted target test credentials; `.env` excluded from Git; redacting `structlog` processor; strict CORS and security headers; `shell=False` subprocess execution; parameterized SQLAlchemy queries.

---

## 21. Recommended Folder Structure

`docs/`, `deploy/`, `backend/` (`app/core`, `db`, `models`, `schemas`, `repositories`, `services`, `api/v1`, `workers`, `engines/`), `frontend/` (`src/app`, `components`, `features`, `lib`, `types`).

---

## 22. Technology Stack Evaluation

- **Frontend:** React, TypeScript, Tailwind CSS, Recharts + Vite, React Router, TanStack Query, React Hook Form + Zod, Lucide React.
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (`psycopg` v3), Alembic, `pwdlib`/`argon2-cffi`, `pyjwt`, `structlog`.
- **Queue & Scanners:** Redis 7, Celery 5 (added in Phase 3), Playwright, OWASP ZAP, Nuclei (added in Phases 3–4).
- **AI & Deploy:** `google-genai` behind `BaseLlmProvider`; Git, GitHub, Docker, Docker Compose.

---

## 23. Development Roadmap

1. **Phase 1:** Foundation, Docker Environment, Database & Auth Skeleton *(Weeks 1–4)*
2. **Phase 2:** Target, Scope Enforcement & Audit Foundation *(Weeks 5–6)*
3. **Phase 3:** Assessment Orchestrator & Playwright Reconnaissance *(Weeks 6–7)*
4. **Phase 4:** Web & Custom API Assessment Engines + Normalization *(Weeks 8–10)*
5. **Phase 5:** AI Intelligence & Human Approval Workflow *(Weeks 11–12)*
6. **Phase 6:** Vulnerability Management, Dashboard & Reporting *(Weeks 13–14)*
7. **Phase 7:** Isolated Lab Evaluation (OWASP Juice Shop) & Final Docs *(Weeks 15–16)*

---

## 24. Testing Strategy

- Automated test sources are not retained in the repository. Verification is performed with controlled runtime workflows, migration checks, lint/type/build checks, and isolated operator-reviewed acceptance procedures.

---

## 25. Documentation Strategy

- Living documentation updated per phase (`README.md`, `docs/architecture/*`, `docs/guides/*`, `docs/api/*`, `docs/roadmap.md`), preserving `ReconTact Matrix Project Proposal.docx` untouched.

---

## 26. UI/UX Strategy

- Dark-first SecOps workbench (`#0B0F14` canvas, `#121821` elevated surface, `#171F2B` cards, `#243042` borders, `#3B82F6` primary CTA), `Inter` + `JetBrains Mono` (`tabular-nums`), semantic severity badges, explicit `AI Advisory` badges, and dedicated loading/empty/error states.

---

## 27. Risk Analysis and Mitigation

- Mitigations defined for scope bypass, ZAP resource footprint, AI hallucinations, false positives, credential leakage, Windows/Docker path issues, schema churn, and semester scope creep.

---

## 28. MVP Definition

- Authenticated workbench, target/scope/attestation + `ScopeEnforcer`, Celery orchestration + pause/stop, Playwright recon + OpenAPI import, ZAP + safe Nuclei + custom API engine (auth/exposure/BOLA/BFLA), Normalizer + CVSS v3.1, sanitized Gemini advisory AI, HITL Approval Queue, Findings workbench, and HTML/PDF/JSON/MD reports.

---

## 29. Deferred Features

- GraphQL/WebSocket testing, normalized `roles` matrix, multi-org tenancy, CI/CD webhooks, scheduled scans, multi-agent AI loops, and custom report white-labeling.

---

## 30. Acceptance Criteria and Recommended First Implementation Phase

- Phase 1 establishes Git, `docs/`, Docker Compose (`postgres`, `redis`, `backend`, `frontend`), SQLAlchemy/Alembic `users` foundation, JWT auth, redacting logging, React/Tailwind shell, foundational tests, and setup documentation.
