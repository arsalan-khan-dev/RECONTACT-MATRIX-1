# ReconTact Matrix - Mukammal User Guide (Roman Urdu)

## Is Guide Ke Bare Mein

Yeh guide ReconTact Matrix application ko naye aur maujooda operators ke liye samjhati hai. Guide ka maqsad har menu, field, status aur common workflow ko simple Roman Urdu mein explain karna hai, lekin security aur authorization boundaries ko clearly maintain karna hai.

Important: ReconTact Matrix ka default behavior safe aur record-oriented hai. Synthetic, Controlled-Local aur structured finding features fixture ya metadata based ho sakte hain. Bina approved authorization aur separately reviewed operator workflow ke kisi external target ko assess, crawl, brute-force ya exploit nahi karna chahiye.

## Chapter 1: Introduction

### ReconTact Matrix kya hai?

ReconTact Matrix ek authorized web aur REST API security assessment platform hai. Yeh target governance, scope policies, authorization records, assessment records, assessment runs, findings, evidence, reports, audit history aur human review ko ek controlled interface mein manage karta hai.

### Main purpose

Platform ka main purpose security review ko:

- explicitly authorized,
- reviewable,
- provenance-aware,
- audit-friendly,
- aur bounded

rakhta hai.

Application target infrastructure par ad-hoc scanning ke bajaye approved scope, pinned authorization aur server-side execution controls ke upar built hai.

### Users

- **Admin:** governance approval, workspace management aur system-wide restricted actions.
- **Analyst:** target, scope, assessment aur findings ke operational lifecycle mein kaam karta hai.
- **Viewer:** read-only monitoring aur review information dekhta hai.

### Overall workflow

1. Login aur workspace select karein.
2. Target aur scope policy register karein.
3. Authorization record banayein aur admin se independently review karaein.
4. Assessment create, submit aur approve karein.
5. Agar execution mode supported ho, assessment run create aur submit karein.
6. Separate admin run approval aur dispatch governance apply kare.
7. Findings, evidence aur reports review karein.
8. Assessment history aur audit logs se trace karein.

## Chapter 2: Application Setup and Login

### Application open karna

Development Docker deployment mein frontend aam tor par `http://127.0.0.1:5173` aur backend API `http://127.0.0.1:8000` par hoti hai. SecondPC deployment mein actual ports `5175` frontend aur `8010` backend ho sakte hain.

Backend API documentation development environment mein `/docs` par milti hai.

### Login page

![ReconTact Matrix login page](screenshots/user-guide-login.png)

Login page par do fields hoti hain:

- **Email:** registered user ka email.
- **Password:** user ka password.

**Sign In** button par click karne ke baad valid credentials ke saath user `/` par redirect hota hai, jahan se Dashboard khulta hai.

Current implementation development-only registration bhi show kar sakti hai. Login page par `Dev Register` tab sirf tabhi show hota hai jab backend `ALLOW_DEV_REGISTRATION=true` ho. Development account registration ke liye:

- Email,
- Full Name,
- Password

dene hote hain.

### Logout

Header ya operator session area mein **Logout** action available hota hai. Logout ke baad stored token aur active workspace selection clear ho jati hai.

![ReconTact Matrix acceptance frontend](screenshots/acceptance_frontend.png)

Agar ek maujooda session expire ho jaye aur login page dobara nazar aaye, to dobara login karein. Historical login-session evidence ke liye [01-login-session-expired.png](archive/2026-12/first-assessment/evidence/01-login-session-expired.png) dekhein. Yeh current workflow ki live screenshot nahi hai.

### Workspace concept

Workspace logical tenant boundary hai. Har operator active workspace select karta hai, aur target, assessments, findings aur reports workspace context ke mutabiq list hoti hain. Frontend workspace selection akeli authorization nahi hoti; backend independently membership aur role validate karta hai.

### Common login problems

- Invalid email ya password: credentials aur role verify karein.
- Backend unavailable: `/api/v1/health/ready` aur backend container status check karein.
- Session expired: dobara login karein.
- Workspace unavailable: Settings mein active workspace membership check karein.

Never use guide mein actual passwords, tokens, API keys ya database credentials likhne ki zarurat nahi hoti.

## Chapter 3: Dashboard

Sidebar par **Dashboard** open karne se `Security Dashboard` page milta hai. Yeh page stored data aur platform health summary dikhata hai.

### Overview cards

Dashboard par ye cards available hain:

- **Assessments:** total stored assessment records.
- **Findings:** total finding records.
- **Evidence records:** persisted evidence metadata ki ginti.
- **Accepted risk:** accepted-risk status wali findings ki ginti.

Ye cards live target activity ka proof nahi hain. Ye database mein stored records ko summarize karte hain.

### Assessment status chart

Yeh chart assessment lifecycle statuses, jaise draft, approved, in-progress, completed ya cancelled ko count ke saath dikhata hai.

### Finding severity chart

Yeh chart `critical`, `high`, `medium`, `low` aur `info` findings ki distribution dikhata hai. High/critical count ko urgent triage ke liye dekhein, lekin severity alone exploitability ka proof nahi hai.

### CVSS distribution

Is chart mein finding CVSS base score bands hoti hain. CVSS finding ke risk metadata ko explain karta hai; application target exploitation ko prove nahi karta.

### Confidence distribution

Confidence batati hai ki record ko `tentative`, `firm` ya `confirmed` provenance ke basis par kis level par record kiya gaya hai.

### Remediation progress

Yeh finding status aur resolved percentage dikhata hai. `Remediated` findings ki completion ko trended progress ke tor par interpret karein.

### Stored activity trends

Monthly trend chart stored assessments, findings aur remediated findings ki progression dikhata hai.

### Recent assessments aur recent findings

In tables mein newest stored records milte hain. Recent assessment table assessment name, status, type aur creation time dikhati hai. Recent findings table title, severity, status aur origin dikhati hai.

### Architecture Module Readiness

Dashboard ke neeche module readiness table navigation modules ko `Active` ya `Planned` status ke saath dikhati hai. Yeh UI implementation status hai, external execution authorization ka proof nahi.

## Chapter 4: Sidebar and Navigation

Sidebar ke exact menu names aur unka purpose neeche diya gaya hai.

### Overview

- **Dashboard:** stored summary, charts, recent assessments/findings aur module readiness.

### Operations

- **Targets & Scope:** target register karein, target details dekhein, scope policies aur authorization attestation manage karein.
- **Assessments:** assessment records, execution mode, maker-checker lifecycle aur authorization details.
- **Assessment Runs:** server-authoritative run records, status, event history aur dispatch state.

### Surface & Testing

- **Reconnaissance:** local/synthetic asset fixture inventory. Real network discovery feature nahi hai.
- **Assets & Endpoints:** synthetic asset aur endpoint metadata. Real external asset discovery automatically nahi hoti.
- **Web Assessment:** synthetic web-compatible profiles aur fixture findings. Direct live scan nahi hai.
- **API Assessment:** local OpenAPI fixture, GraphQL/SDL aur WebSocket metadata import; static review aur bounded fixture assessment.

### Intelligence & Output

- **Findings:** finding metadata, evidence, CVSS/risk information, status aur remediation.
- **Security Intelligence:** structured finding import; provenance preservation aur server-side CVSS scoring.
- **Finding Review Queue:** advisory recommendations aur finding review records.
- **Reports:** completed assessment snapshots se PDF, HTML, JSON aur Markdown report generation/download.
- **Assessment History:** immutable assessment snapshots aur lifecycle history.
- **Assessment Comparison:** do completed assessments ke finding snapshots compare karna.

### Governance

- **Audit Logs:** append-only, sanitized governance/security events.
- **Settings:** active workspace, session info, runtime boundaries, workspace creation aur membership management.

## Chapter 5: User Roles and Permissions

ReconTact Matrix mein three application roles hain:

| Role | Read access | Write/action access | Approval/restricted access |
|---|---|---|---|
| Viewer | Dashboard, records, findings, reports and permitted history | Generally no mutations | Review, approval and administrative write controls unavailable |
| Analyst | Most workbench data and audit visibility | Create/update targets, scope, assessments, findings and structured imports | Authorization creation allowed; independent approval/review not allowed |
| Admin | Full read access | Workspace, target, scope, findings and report administration | Scope, authorization and run/assessment approvals allowed; self-approval blocked |

### User account creation

User creation ka supported dev flow login page par development registration hota hai, sirf agar backend dev registration enabled ho. Production environment mein account creation deployment/operator-controlled hona chahiye.

### Workspace management

Settings page par Admin global workspace create kar sakta hai aur current workspace ke Admin role wale members ko User ID aur workspace role assign kar sakte hain.

Available workspace roles:

- **Admin**
- **Analyst**
- **Viewer**

Membership remove karne ka control existing member ko remove karta hai aur current user ko self-remove nahi dikhata.

### Maker-checker difference

Creator aur submitter independent approver se different hona chahiye. Assessment, scope policy, authorization aur run review operations backend aur UI dono maker-checker separation enforce karte hain.

## Chapter 6: Targets & Scope

### Target kya hai?

Target ek system, web application ya API surface ka metadata record hai. Target create karte waqt base URL, name, type aur authorization attestation identify ki jati hai.

Target types mein web, API aur hybrid jaise values frontend/backend ke according available hoti hain.

### Target registration

Targets page par:

1. **Create Target** button open karein.
2. Target name dein.
3. Target type select karein.
4. Base URL ya target identifier dein.
5. Lab reference aur authorization reference fields validate karein.
6. Required authorization confirmation complete karein.
7. **Create** ya equivalent save action use karein.

Target listing filters aur target detail page bhi available hain.

### Scope policy

Scope policy target ke allowed hostname, path prefixes, excluded paths, lab identifiers, request rate aur authorization status ko define karti hai.

Important fields:

- **Allowed hostnames:** exact approved hostnames.
- **Allowed path prefixes:** allowed URL path roots.
- **Excluded paths:** explicitly excluded paths.
- **Allowed lab identifiers:** internal/private lab allowlist, agar applicable ho.
- **Max requests per sec:** 1 se 20 requests/second range.
- **Authorization status:** pending ya approved.
- **Policy status:** draft, active, revoked aur lifecycle states.
- **Expires at:** policy expiry time.

### Scope rules

- Hostname exact match aur normalized hostname rules use hoti hain.
- Public live target ke liye private, loopback ya metadata destinations blocked hain.
- Redirect follow disabled hai.
- Safe live execution ke liye HTTPS, public IP aur approved hostname required ho sakte hain.

### Authorization records

Authorization record independent governance evidence hai. Fields mein authorization reference, authorized party, purpose, valid date range, authorized hostnames, evidence metadata aur ownership verification status shamil hoti hain.

Analyst authorization draft create karta hai. Independent Admin ownership verification aur approval karta hai. Self-review backend 403 dena chahiye.

## Chapter 7: Assessments

### Assessment record kya hai?

Assessment target aur scope policy ke against record-management lifecycle hai. Yeh run execution se alag hai.

Assessment mein target, scope policy, name, assessment type, status, submitter aur approver information hoti hai.

### Assessment create karna

Analyst ya Admin:

1. **Assessments** page kholien.
2. **Create Assessment** click karein.
3. Target select karein.
4. Scope policy select karein.
5. Name aur assessment type dein.
6. Form submit karein.

Draft assessment ko edit/review lifecycle milta hai.

### Assessment statuses

Common status labels:

- `draft`
- `pending_approval`
- `approved`
- `in_progress`
- `completed`
- `cancelled`
- `rejected`

Status ka exact meaning UI badge aur backend lifecycle se confirm hota hai.

### Submit aur approval

Analyst ya authorized writer assessment submit karta hai. Independent Admin approve ya reject/return action karta hai. Admin creator ya submitter nahi ho sakta.

**Approve assessment** action automated scan initiate nahi karta. Yeh record-level administrative approval hai.

### Execution modes

- **Synthetic:** data-only fixtures, external network interaction nahi.
- **Controlled Local:** fixed built-in fixture ko max bounded requests ke saath use karta hai.
- **Authorized Config:** ek exact approved HTTPS homepage par bounded configuration inspection.
- **Authorized Live:** 8 read-only modules ke saath approved public HTTPS assessment; explicit run approval aur worker/egress configuration required.
- **Authorized Architecture:** governance-only placeholder; executable nahi.

## Chapter 8: Assessment Runs

### Assessment Run kya hai?

Assessment Run actual server-authoritative execution attempt record hai. Assessment se run alag hai:

- Assessment = governance record.
- Run = execution mode, pinned scope, pinned authorization, plan hash aur lifecycle state.

### Run list aur details

**Assessment Runs** page filter aur status list dikhati hai:

- `draft`
- `pending_approval`
- `approved`
- `queued`
- `dispatching`
- `running`
- `paused`
- `cancelled`
- `completed`
- `failed`
- `expired`
- `rejected`

Run detail page execution mode, target hostname, selected modules, plan hash, approval summary, events aur dispatch status dikhata hai.

### Run workflow

1. Assessment se authorized live/synthetic/controlled-local run create karein.
2. Run draft se `pending_approval` par submit karein.
3. Separate Admin run approve ya reject kare.
4. Approved run dispatch ke eligible hota hai.
5. Worker enabled aur egress approved ho to outbox/worker execution hota hai.

Is guide ka purpose run execute karna nahi hai. External targets ke liye responsible operator approval alag se zaruri hai.

### Findings aur evidence

Completed run ke results findings aur evidence source records se associate ho sakte hain. Evidence records provenance, origin aur integrity hash preserve karte hain.

### Common run errors

- No runs found: run assessment ke liye nahi bana.
- Scope mismatch: target hostname/scope/authorization allowlist match nahi.
- Authorization expired: valid date window recheck karein.
- Maker-checker denial: creator aur approver same person nahi ho sakte.
- Dispatch disabled: worker/egress configuration deliberately disabled ho sakta hai.

## Chapter 9: Reconnaissance

**Reconnaissance** page fixture-only local asset inventory import karta hai. Is par:

- Target select,
- Source label,
- JSON document

fields hain.

**Import synthetic assets** button JSON asset fixture import karta hai. Yeh actual DNS, host discovery ya external probing nahi karta.

Imported assets ki cards asset name, kind aur source_record_id dikhati hain.

Status: **Implemented and limited to synthetic fixtures**.

## Chapter 10: Assets & Endpoints

**Assets & Endpoints** same synthetic inventory surface use karta hai. Assets ko web_application, api, service ya supported asset kinds ke mutabiq list kiya ja sakta hai.

Endpoint records API inventory workflow se aa sakte hain.

Available information:

- Asset name,
- Asset kind,
- description,
- source_record_id,
- API operations,
- protocol inventory,
- GraphQL/WebSocket metadata.

Status: **Implemented for fixture/import metadata only**.

## Chapter 11: Web Assessment

**Web Assessment** page compatible synthetic profiles dikhata hai. Yeh web ya hybrid assessment types ke liye profiles aur fixtures list karta hai.

Page profile name, description, fixture count aur `Fixture only` badge dikhata hai. Profile ko run execute karne ke bajaye Assessment workbench par assessment aur synthetic run lifecycle ke saath use kiya jata hai.

Available: synthetic web profiles.

Not available: unrestricted live web crawling, exploit execution, credential replay, brute force ya active vulnerability scanning.

## Chapter 12: API Assessment

**API Assessment** page local OpenAPI/GraphQL/WebSocket metadata operations provide karta hai.

### Local OpenAPI Import

Fields:

- Target
- Synthetic asset
- Source label
- OpenAPI JSON document

Import ke baad API operations listed ho sakti hain.

### REST fixture assessment

Static fixture document se response headers, CORS, TLS metadata, rate limiting aur error responses analyze kiye ja sakte hain.

### GraphQL/WebSocket

GraphQL SDL aur WebSocket endpoint metadata local fixture document se import hoti hai. Yeh live GraphQL probing ya WebSocket traffic execution nahi hai.

Available checks are configuration and metadata-oriented. Runtime authentication, credential replay aur live vulnerability behavior require separate implementation/authorization and are not enabled here.

## Chapter 13: Findings

Finding ek stored security record hai.

### Finding fields

- Title
- Category
- Severity
- Provenance/origin
- Execution mode
- Affected component
- Description
- Remediation guidance
- Evidence metadata
- CVSS score/vector
- Status
- Confidence and rationale

### Severity levels

- `critical`: highest priority concern, immediate senior review.
- `high`: significant issue, near-term remediation.
- `medium`: meaningful gap or configuration weakness.
- `low`: limited impact or minor improvement.
- `info`: informational observation, confirmed or unconfirmed vulnerability nahi.

### Finding status

Common statuses:

- `open`
- `triaged`
- `remediated`
- `false_positive`
- `accepted_risk`

Finding status transitions admin/analyst role aur backend rules ke mutabiq enforce hoti hain. Admin risk acceptance rationale required kar sakta hai.

### Evidence

Evidence har finding ke liye provenance-preserving metadata record ho sakti hai. Evidence list, integrity hash aur source lineage dekhne ke liye finding detail page use hoti hai.

## Chapter 14: Security Intelligence

**Security Intelligence** page structured finding metadata import karta hai. Iska batch JSON array ke format mein hota hai.

Sample record fields:

- `source_record_id`
- `title`
- `category`
- `severity`
- `affected_component`
- `description`
- `remediation_guidance`
- `cvss_vector` (optional)
- `confidence`
- `confidence_basis`
- `evidence` (optional array)

Submission object fields:

- `assessment_id`
- `origin`
- `source_name`
- `authorization_id` (authorized imports ke liye)
- `records` (direct JSON array)

Records ko direct array ke andar submit karein; poore payload ko JSON textarea mein mat daalein.

Backend strict validation source ID duplicates, raw HTTP/sensitive values, field lengths, evidence references, CVSS/confidence consistency aur authorization validity enforce karta hai.

### Provenance

- Synthetic: fixture-only origin.
- Authorized import: approved authorization se associated origin.

Security Intelligence live scanner nahi hai. Yeh sanitized metadata import aur advisory record processing hai.

## Chapter 15: Finding Review Queue

**Finding Review Queue** pending advisory review items dikhata hai.

Review records mein recommendation, finding details, status aur admin/analyst actions ho sakte hain.

Analyst/advisory review actions backend role rules ke mutabiq available hain. Admin final decisions aur some restricted risk/review actions manage karta hai.

Viewer ko queue read-only ya permission denied behavior mil sakta hai.

Review queue ka purpose finding ko automatically exploit ya remediate karna nahi hai. Yeh human review aur decision traceability ke liye hai.

## Chapter 16: Reports

Reports completed assessment snapshots se generate hoti hain.

Supported types:

- Technical
- Executive
- Remediation
- Full

Supported formats:

- PDF
- HTML
- JSON
- Markdown

### Report generate karna

1. **Reports** page kholien.
2. Completed assessment select karein.
3. Report type select karein.
4. Format select karein.
5. **Generate snapshot-bound report** click karein.

Analyst/Admin generate/retire actions kar sakte hain. Viewer report list/detail/download ke permissions ke mutabiq read-only access rakh sakta hai.

Report status:

- `pending`
- `completed`
- `failed`
- `retired`

Completed report ko Download button se same format mein download kiya ja sakta hai.

## Chapter 17: Assessment History

**Assessment History** immutable snapshots aur lifecycle history dikhata hai.

Har assessment ke liye:

- Assessment name,
- target,
- status,
- completed date,
- snapshot count

available ho sakte hain.

Detail page timeline aur snapshot versions dikhati hai, har snapshot ka capture time, assessment status aur source hash.

History current mutation se overwrite nahi hoti. Isse audit aur longitudinal review mein use kiya jata hai.

## Chapter 18: Assessment Comparison

**Assessment Comparison** two completed assessments ke snapshots compare karta hai.

Fields:

- Baseline assessment
- Current assessment
- Allow cross-target comparison

Comparison backend fingerprints aur snapshot findings ke mutabiq New, Persisting, Resolved ya unmatched records calculate karta hai.

Ambiguous finding matches unmatched rah sakti hain. Cross-target comparison explicitly checkbox se enable hota hai aur default same-scope comparison limitations ko maintain karta hai.

## Chapter 19: Audit Logs

**Audit Logs** append-only governance/security events dikhata hai.

Viewer access restricted hai. Admin aur Analyst audit logs view kar sakte hain.

Filters:

- Event Type
- Resource Type
- Outcome
- Actor ID

Audit table mein:

- Timestamp
- Actor email
- Event type
- Resource type/ID
- Outcome
- Correlation ID

milta hai. Details inspect karne se sanitized metadata/event details mil sakte hain.

Audit logs authentication, authorization, target, scope, run, report aur data-action traceability ke liye important hain.

## Chapter 20: Settings and Operator Workspace

**Settings** page operator session aur runtime boundary dikhata hai.

Operator Session:

- Email
- Role
- User ID

Application Boundary:

- Dev registration enabled/disabled
- Initial admin required
- Execution mode
- Live scanner, credential replay aur external target traffic status

Workspaces:

- Active workspace
- Available workspace count
- Workspace membership list
- Membership roles

Admin actions:

- Create workspace
- Set membership role
- Remove membership

Workspace create karte waqt name aur slug validation follow hoti hai. Slug lower-case letters, numbers aur single hyphens use karta hai.

## Chapter 21: Complete Application Workflow

```mermaid
flowchart TD
    A[Login] --> B[Select Workspace]
    B --> C[Register Target]
    C --> D[Create and Activate Scope Policy]
    D --> E[Create Authorization Record]
    E --> F[Independent Admin Review]
    F --> G[Create Assessment]
    G --> H[Submit Assessment]
    H --> I[Separate Admin Approval]
    I --> J[Create Assessment Run]
    J --> K[Submit Run]
    K --> L[Separate Admin Run Approval]
    L --> M{Execution Mode}
    M -->|Synthetic| N[Data-only Fixture Execution]
    M -->|Controlled Local| O[Bounded Internal Fixture Execution]
    M -->|Authorized Live| P[Approved Public HTTPS Execution]
    N --> Q[Findings and Evidence]
    O --> Q
    P --> Q
    Q --> R[Finding Review]
    R --> S[Completed Assessment Snapshot]
    S --> T[Generate Report]
    T --> U[Audit History and Comparison]
```

External authorized live execution ke liye scope, authorization, run approval aur worker/egress controls separately valid hone chahiye.

## Chapter 22: Common Problems and Solutions

### Login failure

**Problem:** Sign In error.
**Possible reason:** wrong credentials, inactive account, backend unavailable.
**Safe steps:** email/password verify karein, backend health check karein, dobara login trial karein.

### Permission denied

**Problem:** 403 Access Restricted.
**Possible reason:** Viewer role ya maker-checker restriction.
**Safe steps:** active workspace role aur Admin/Analyst permission confirm karein.

### Workspace not selected

**Problem:** no active workspace or empty records.
**Possible reason:** membership unavailable ya workspace revoked.
**Safe steps:** Settings open karein aur active workspace/membership confirm karein.

### Target validation error

**Problem:** invalid hostname, URL ya target.
**Possible reason:** credentials or forbidden URL patterns.
**Safe steps:** exact HTTPS/public hostname, valid authorization reference aur target fields verify karein. Live target ko directly test/dispatch na karein.

### Scope mismatch

**Problem:** hostname/path/scope authorization denied.
**Possible reason:** authorization hostname, scope hostname aur target hostname different hain.
**Safe steps:** exact normalized hostname allowlists align karein; excluded paths aur expiry verify karein.

### Authorization expired

**Problem:** authorization not currently valid.
**Possible reason:** validity window passed ya status not approved.
**Safe steps:** authorization status, valid_from, valid_until aur ownership verification inspect karein.

### Approval required

**Problem:** action pending or denied.
**Possible reason:** assessment/scope/authorization/run approval missing.
**Safe steps:** independent Admin se review karaein, creator/submitter aur reviewer same person na hon.

### Assessment Run not appearing

**Problem:** run list empty.
**Possible reason:** assessment ke liye run created nahi hua, wrong assessment filter, ya no run permission.
**Safe steps:** assessment detail page aur run list filter check karein.

### Report generation failure

**Problem:** report not generated.
**Possible reason:** assessment completed nahi, snapshot missing, format/report backend error.
**Safe steps:** completed assessment aur report status check karein, backend logs/report service inspect karein.

### Backend unavailable

**Problem:** API and data loading failures.
**Safe steps:** `/api/v1/health/live` aur `/api/v1/health/ready` check karein, backend container logs inspect karein.

### Database or Redis unavailable

**Problem:** readiness, queue ya dashboard failures.
**Safe steps:** PostgreSQL/Redis container health inspect karein. Redis required only where queue requirement enabled; database readiness database checks require PostgreSQL and report storage.

## Chapter 23: Glossary

- **Workspace:** logical tenant boundary; data aur membership context.
- **Target:** assessed system ka registered metadata record.
- **Scope:** approved hostname/path/rate/authorization restrictions.
- **Authorization:** externally approved governance record attached to assessment or target.
- **Assessment:** target aur scope ke against governance record and lifecycle.
- **Assessment Run:** server-authoritative execution attempt and status record.
- **Synthetic:** data-only fixture-based finding/workflow.
- **Controlled-Local:** fixed internal fixture against bounded read-only local requests.
- **Authorized Live:** explicit public HTTPS live configuration/assessment capability with bounded modules.
- **Finding:** normalized security observation or metadata record.
- **Evidence:** finding se linked provenance, metadata or integrity record.
- **Severity:** finding priority label: critical, high, medium, low or info.
- **CVSS:** vulnerability severity vector/base score metadata.
- **Reconnaissance:** current implementation mein fixture-based asset inventory.
- **Endpoint:** API or web route/operation metadata record.
- **Asset:** target ke saath associated synthetic/discovered metadata record.
- **Intelligence:** advisory structured finding and correlation information.
- **Audit Log:** append-only actor/action/resource/outcome record.
- **Approval:** independent administrative decision.
- **Report:** completed-assessment snapshot-bound PDF/HTML/JSON/Markdown artifact.
