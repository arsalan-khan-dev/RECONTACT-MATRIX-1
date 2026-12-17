from pathlib import Path
from datetime import date

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Image as RLImage,
    Table, TableStyle, Preformatted, KeepTogether
)

ROOT = Path(r"c:\Users\Saad\.copilot\chats\43f3219f-df60-4f1c-89d1-d36c3e889293\RECONTACT-MATRIX-1")
OUT = ROOT / "docs" / "project-report"
OUT.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(31, 55, 78)
BLUE = RGBColor(43, 92, 125)
DARK = RGBColor(40, 44, 48)
LIGHT = "EDF2F6"


def font(size=10, bold=False, name="Aptos"):
    return ImageFont.truetype("arial.ttf", size=size) if name == "Aptos" else ImageFont.truetype("cour.ttf", size=size)


def draw_diagram(name, title, boxes, arrows, size=(1500, 760)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    title_font = font(34, True)
    box_font = font(25)
    d.text((70, 35), title, fill=(31, 55, 78), font=title_font)
    box_w, box_h = 260, 110
    for i, (cx, cy, label) in enumerate(boxes):
        x1, y1 = cx - box_w // 2, cy - box_h // 2
        x2, y2 = cx + box_w // 2, cy + box_h // 2
        d.rounded_rectangle((x1, y1, x2, y2), radius=12, fill=(237, 242, 246), outline=(43, 92, 125), width=3)
        words = label.split("\n")
        y = y1 + 28
        for word in words:
            bbox = d.textbbox((0, 0), word, font=box_font)
            tw = bbox[2] - bbox[0]
            d.text((cx - tw / 2, y), word, fill=(40, 44, 48), font=box_font)
            y += 38
    arrow_font = font(21)
    for x1, y1, x2, y2, label in arrows:
        d.line((x1, y1, x2, y2), fill=(43, 92, 125), width=5)
        angle = (x2 - x1, y2 - y1)
        import math
        mag = max((angle[0] ** 2 + angle[1] ** 2) ** 0.5, 1)
        ux, uy = angle[0] / mag, angle[1] / mag
        px, py = -uy, ux
        back = 22
        tip = (x2, y2)
        left = (x2 - ux * back + px * back / 2, y2 - uy * back + py * back / 2)
        right = (x2 - ux * back - px * back / 2, y2 - uy * back - py * back / 2)
        d.polygon([tip, left, right], fill=(43, 92, 125))
        if label:
            lx, ly = (x1 + x2) // 2, (y1 + y2) // 2 - 28
            d.text((lx, ly), label, fill=(31, 55, 78), font=arrow_font)
    im.save(OUT / name)


draw_diagram("architecture.png", "Figure 1 - High-Level Architecture", [
    (180, 390, "React / TypeScript\nFrontend"),
    (560, 390, "FastAPI\nBackend"),
    (940, 230, "PostgreSQL"),
    (940, 390, "Redis / Celery"),
    (940, 550, "Assessment Services"),
    (1320, 390, "Controlled Fixture\nand Worker"),
], [
    (310, 390, 430, 390, "HTTPS / JSON"),
    (690, 390, 810, 230, "SQL / ORM"),
    (690, 390, 810, 390, "Queue / Lock"),
    (690, 390, 810, 550, "Execution"),
    (1070, 390, 1190, 390, "Fixed task"),
])

draw_diagram("lifecycle.png", "Figure 2 - Assessment Lifecycle", [
    (130, 390, "Target"),
    (350, 390, "Scope"),
    (570, 390, "Assessment"),
    (790, 390, "Approval"),
    (1010, 390, "Execution"),
    (1230, 390, "Findings"),
    (1430, 390, "Report"),
], [(240,390,300,390,""),(460,390,520,390,""),(680,390,740,390,""),(900,390,960,390,""),(1120,390,1180,390,""),(1340,390,1400,390,"")])

draw_diagram("approval.png", "Figure 3 - Approval and Controlled Execution", [
    (220, 390, "Analyst\nCreates / Submits"),
    (550, 390, "Independent\nAdmin Review"),
    (880, 390, "Approved"),
    (880, 600, "Rejected"),
    (1210, 390, "Revalidate Scope\nDispatch"),
], [(350,390,420,390,""),(680,390,750,390,""),(680,420,750,550,""),(1010,390,1080,390,""),(550,280,220,280,"Rejection ends lifecycle")])

draw_diagram("database.png", "Figure 4 - Simplified Database Relationships", [
    (180, 280, "users"),
    (480, 280, "targets"),
    (780, 280, "scope_policies"),
    (1080, 280, "assessments"),
    (1320, 280, "assessment_runs"),
    (480, 570, "findings"),
    (780, 570, "evidence"),
    (1080, 570, "reports"),
    (1320, 570, "audit_logs"),
], [(300,280,350,280,""),(600,280,650,280,""),(900,280,950,280,""),(1200,280,1190,280,""),(1080,400,480,500,""),(480,400,780,500,""),(1080,400,1080,500,""),(300,280,1320,500,"")], size=(1500, 760))


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:fill'), fill)
    tc_pr.append(shd)


def set_repeat_table_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement('w:tblHeader')
    tblHeader.set(qn('w:val'), 'true')
    trPr.append(tblHeader)


def set_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Page ")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(110, 120, 126)
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText')
    instrText.set(qn('xml:space'), 'preserve')
    instrText.text = 'PAGE'
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(qn('w:fldCharType'), 'end')
    r = paragraph.add_run()
    r._r.append(fldChar1)
    r._r.append(instrText)
    r._r.append(fldChar2)


def add_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    set_page_number(p)


def add_header(section):
    header = section.header
    p = header.paragraphs[0]
    p.text = "ReconTact Matrix | Technical Project Report"
    p.style = None
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in p.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(110, 120, 126)


def setup_doc():
    doc = Document()
    sec = doc.sections[0]
    sec.page_height = Inches(11.69)
    sec.page_width = Inches(8.27)
    sec.top_margin = Inches(0.55)
    sec.bottom_margin = Inches(0.55)
    sec.left_margin = Inches(0.65)
    sec.right_margin = Inches(0.65)
    sec.header_distance = Inches(0.25)
    sec.footer_distance = Inches(0.25)
    add_header(sec)
    add_footer(sec)
    styles = doc.styles
    styles['Normal'].font.name = 'Aptos'
    styles['Normal'].font.size = Pt(9)
    styles['Normal'].font.color.rgb = DARK
    styles['Normal'].paragraph_format.space_after = Pt(4)
    styles['Normal'].paragraph_format.line_spacing = 1.05
    for s in ('Title', 'Heading 1', 'Heading 2'):
        styles[s].font.name = 'Aptos'
    styles['Heading 1'].font.size = Pt(20)
    styles['Heading 1'].font.bold = True
    styles['Heading 1'].font.color.rgb = NAVY
    styles['Heading 1'].paragraph_format.space_after = Pt(8)
    styles['Heading 2'].font.size = Pt(11)
    styles['Heading 2'].font.bold = True
    styles['Heading 2'].font.color.rgb = BLUE
    styles['Heading 2'].paragraph_format.space_before = Pt(5)
    styles['Heading 2'].paragraph_format.space_after = Pt(3)
    return doc


def add_title(doc, text):
    p = doc.add_paragraph(style='Heading 1')
    p.add_run(text)
    return p


def add_h2(doc, text):
    p = doc.add_paragraph(style='Heading 2')
    p.add_run(text)


def add_para(doc, text):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.keep_together = True
    return p


def add_bullets(doc, items, level=0):
    for item in items:
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.left_indent = Inches(0.20 + level * 0.15)
        p.paragraph_format.space_after = Pt(2)
        p.add_run(item)


def add_code(doc, path, code, explanation):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(path)
    r.bold = True
    r.font.size = Pt(8)
    r.font.color.rgb = BLUE
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Inches(6.8)
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F4F6F8")
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    cp = cell.paragraphs[0]
    cp.paragraph_format.left_indent = Inches(0.05)
    cp.paragraph_format.right_indent = Inches(0.05)
    cp.paragraph_format.space_after = Pt(0)
    cr = cp.add_run(code)
    cr.font.name = 'Courier New'
    cr.font.size = Pt(7.2)
    ex = doc.add_paragraph(explanation)
    ex.paragraph_format.space_after = Pt(3)
    ex.runs[0].italic = True
    ex.runs[0].font.size = Pt(8)


def add_table(doc, headers, rows, widths=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, h in enumerate(headers):
        hdr.cells[i].text = h
        set_cell_shading(hdr.cells[i], "1F374E")
        for run in hdr.cells[i].paragraphs[0].runs:
            run.font.bold = True
            run.font.color.rgb = RGBColor(255,255,255)
            run.font.size = Pt(8)
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value)
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for run in cells[i].paragraphs[0].runs:
                run.font.size = Pt(7.8)
    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Inches(width)
    return table


def add_image(doc, name, width=6.7):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(OUT / name), width=Inches(width))
    cap = doc.add_paragraph(p.text)
    cap.clear()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(name.rsplit('.',1)[0].replace('_',' ').title())
    r.font.size = Pt(8)
    r.italic = True


def page_break(doc):
    doc.add_page_break()


doc = setup_doc()

# 1 - Title
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Inches(0.75)
r = p.add_run("RECONTACT MATRIX")
r.bold = True
r.font.size = Pt(30)
r.font.color.rgb = NAVY
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("An Integrated Web and REST API Security Assessment Platform")
r.font.size = Pt(15)
r.font.color.rgb = BLUE
p = doc.add_paragraph("Technical Project Report")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.runs[0].bold = True
p.runs[0].font.size = Pt(13)

for text in [
    "Prepared by: Aleena Malik",
    "Registration: BsCys25F-0201",
    "Department: Cyber Security",
    "Institution: Shifa Tameer e Millat University",
    "Supervisor: ",
    "Submission date: December 2026",
]:
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(10)

add_h2(doc, "Table of Contents")
for item in [
    "1 Abstract and Overview  |  2 Problem, Objectives and Scope",
    "3 System Architecture  |  4 Technology and Structure",
    "5 Target and Scope  |  6 Reconnaissance",
    "7 Web and REST API Assessment  |  8 Security Intelligence",
    "9 Approval and Controlled Testing  |  10 Vulnerability and Reporting",
    "11 Database and APIs  |  12 End-to-End Workflow",
    "13 Security and Testing  |  14 Verification",
    "15 Limitations and Conclusion",
]:
    p = doc.add_paragraph(item)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(8)

page_break(doc)
# 2
add_title(doc, "Abstract and Project Overview")
add_h2(doc, "Abstract")
add_para(doc, "ReconTact Matrix is an implemented governance-oriented security assessment platform that integrates a React and TypeScript interface, a FastAPI backend, PostgreSQL, Redis/Celery background workers, controlled Playwright browser inventory, local assessment adapters, finding normalization, CVSS 3.1 scoring, evidence handling and report generation. The platform is designed to organize authorized web and REST API assessment work without granting an arbitrary target execution capability.")
add_para(doc, "The project addresses fragmented assessment tooling, inconsistent finding records, unclear authorization boundaries and insufficient audit trails. Its implemented scope centralizes targets, scope policies, authorization evidence, assessments, approval-controlled runs, findings, evidence, history, snapshots and reports. The users are administrators, analysts and viewers. Admin and Analyst roles perform configuration and operational actions; Viewer access is read-oriented.")
add_h2(doc, "Implementation Scope")
add_bullets(doc, [
    "Implemented: target and scope metadata, maker-checker run review, synthetic and controlled-local execution, OpenAPI inventory, local finding intelligence, reporting and audit records.",
    "Fixture-verified: the fixed internal browser/API fixture and bounded authorized-configuration checks.",
    "Deferred: external Gemini/OpenAI calls, live ZAP/Nuclei execution against arbitrary targets, destructive or credential-replay authorization testing and public production deployment.",
])
add_h2(doc, "Technology Summary")
add_table(doc, ["Area","Verified Technology"],[
    ["Frontend","React 18, TypeScript, Vite, Tailwind CSS, React Query, Recharts"],
    ["Backend","Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic"],
    ["Data / Queue","PostgreSQL 16, Redis 7, Celery"],
    ["Evidence / Browser","Playwright, ReportLab, Jinja2, cryptographic hashes"],
])

page_break(doc)
# 3
add_title(doc, "Problem Statement, Objectives and Scope")
add_h2(doc, "Problem Statement")
add_para(doc, "Web and API assessments often require separate tools for inventory, request analysis, finding triage and reporting. Their outputs may use incompatible schemas, and active testing can accidentally exceed authorization or affect protected infrastructure. ReconTact Matrix replaces this fragmented flow with governed records and bounded execution boundaries.")
add_h2(doc, "Project Objectives")
add_bullets(doc, [
    "Create one interface for target, scope, assessment, finding and report management.",
    "Represent authorization and scope as persisted, reviewable policy records.",
    "Prevent target execution unless an active, approved, pinned plan remains valid.",
    "Normalize controlled observations into findings with evidence and provenance.",
    "Support pause, resume, cancel, report export and audit review.",
])
add_h2(doc, "Actual Scope")
add_table(doc,["Capability","Status","Boundary"],[
["Target / scope","Implemented","Metadata and simulated or controlled scope evaluation"],
["Reconnaissance","Fixture-verified","Fixed two-page controlled browser/API fixture"],
["Web checks","Partially implemented","Headers, cookies and fixture metadata; live ZAP/Nuclei disabled"],
["REST inventory","Implemented","OpenAPI fixture/import, operation and parameter schemas"],
["Intelligence","Implemented locally","Deterministic advisory rules; no external model"],
["Approval","Implemented","Independent Admin review and plan revalidation"],
])
add_h2(doc, "Users and Roles")
add_bullets(doc,["Admin: administer users and targets, review approvals, accept risk and perform dispatch.","Analyst: create assessments and runs, submit plans, create authorization records and manage findings.","Viewer: read approved application data and reports where route permissions allow."])

page_break(doc)
# 4
add_title(doc, "System Architecture")
add_image(doc,"architecture.png",6.75)
add_h2(doc, "Component Responsibilities")
add_table(doc,["Component","Responsibility"],[
["React / TypeScript","Dashboard, authenticated navigation, feature pages and API calls"],
["FastAPI","Request validation, JWT authentication, RBAC, route orchestration"],
["PostgreSQL","Persistent targets, scope, runs, findings, evidence, reports and audit"],
["Redis / Celery","Queue transport and bounded worker task dispatch"],
["Playwright","Headless, JavaScript-disabled crawler for the fixed internal fixture"],
["Assessment Services","Scope revalidation, adapters, normalization, CVSS and reports"],
])
add_para(doc, "Communication is browser to FastAPI over HTTP/JSON, FastAPI to PostgreSQL through SQLAlchemy, and FastAPI to Redis/Celery for controlled task dispatch. The worker opens a new database session and executes only allowlisted payloads. Report artifacts are stored through a filesystem-backed report storage service.")

page_break(doc)
# 5
add_title(doc, "Technology Stack and Project Structure")
add_table(doc,["Component","Technology","Purpose"],[
["Frontend","React 18.3, TypeScript 5.6, Vite 6","Interactive UI and API integration"],
["Styling","Tailwind CSS 3.4","Utility-based responsive presentation"],
["Frontend state","React Query 5, React Hook Form 7","Server state and form handling"],
["Backend","Python 3.12, FastAPI 0.115","REST API and dependency enforcement"],
["Persistence","PostgreSQL 16, SQLAlchemy 2, Alembic","Tables, transactions and migrations"],
["Queue","Redis 7, Celery 5","Background controlled task transport"],
["Browser","Playwright 1.48","Fixture-only bounded browser inventory"],
["Reports","Jinja2, ReportLab","HTML, Markdown, PDF and JSON rendering"],
["Testing","pytest, Ruff, Vitest, Testing Library","Backend and frontend verification"],
["Deployment","Docker Compose, Nginx","Local multi-service environment"],
])
add_h2(doc, "Repository Structure")
add_bullets(doc,["backend/app/api/v1: authentication and resource endpoints.","backend/app/models and schemas: PostgreSQL entities and Pydantic contracts.","backend/app/services and repositories: business logic and persistence boundaries.","backend/app/workers: allowlisted Celery tasks and dispatch logic.","backend/alembic/versions: revision history to merge head 0013_merge_heads.","frontend/src/features: route-level React feature modules.","frontend/src/lib/apiClient.ts: centralized bearer-token API integration.","deploy/: local, acceptance and production Compose definitions."])

page_break(doc)
# 6
add_title(doc, "Module 1 - Target Management and Scope Configuration")
add_h2(doc, "Target and Authorization Lifecycle")
add_para(doc, "A target stores name, description, type, base URL, lab reference, authorization reference and confirmation state. Targets move through draft, active and archived lifecycle states. Scope policies contain approved host/lab identifiers, path prefixes, exclusions, authorization status, policy status and expiry.")
add_code(doc,"backend/app/api/v1/targets.py",
'''@router.post("/{target_id}/scope-evaluate", response_model=ScopeDecisionRead)
def evaluate_simulated_scope(target_id: UUID, payload: ScopeEvaluationRequest,
                            operator: Annotated[User, Depends(require_roles(*_WRITE_ROLES))],
                            governance: Annotated[ScopeGovernanceService,
                                                 Depends(_get_governance_service)]) -> ScopeDecisionRead:
    """Simulate internal scope governance evaluation (zero network requests)."""
    return governance.evaluate_simulated(target_id, payload, actor=operator)''',
"This route requires Analyst or Admin access and delegates to a zero-network scope simulator.")
add_code(doc,"backend/app/services/scope_governance_service.py",
'''if _is_infrastructure_protected(host_only) or _is_infrastructure_protected(
    lab_id.split(":")[0]
):
    return self._record_decision(... reason_code="DENY_INFRASTRUCTURE_PROTECTED")''',
"Protected platform and metadata infrastructure is denied before target or policy matching.")
add_h2(doc,"Access Control and Audit")
add_para(doc,"Reads allow Admin, Analyst and Viewer roles. Target creation and mutation allow Admin and Analyst only. Scope decisions are fail-closed and are recorded as audit events. Activation requires an explicit authorization confirmation in the target record.")

page_break(doc)
# 7
add_title(doc, "Module 2 - Reconnaissance and Attack-Surface Discovery")
add_h2(doc,"Controlled Playwright Workflow")
add_para(doc,"Reconnaissance is implemented for a fixed Docker fixture. The crawler resolves controlled-fixture to private addresses, allows only http://controlled-fixture:8081/web/config and /api/openapi.json, disables JavaScript and subresources, blocks redirects and external links, and caps pages, requests and response size.")
add_code(doc,"backend/app/services/controlled_browser_crawler.py",
'''FIXTURE_BASE_URL = "http://controlled-fixture:8081"
FIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json"})
MAX_CRAWL_PAGES = 2
MAX_CRAWL_REQUESTS = 2
MAX_PAGE_BYTES = 64 * 1024
PAGE_TIMEOUT_MS = 2_000''',
"The fixture and resource budgets are constants, not caller-controlled values.")
add_code(doc,"backend/app/services/controlled_browser_crawler.py",
'''context = browser.new_context(
    java_script_enabled=False,
    service_workers="block",
    accept_downloads=False,
)
page.set_default_navigation_timeout(PAGE_TIMEOUT_MS)''',
"The browser is deliberately headless and cannot execute site scripts or use service workers.")
add_h2(doc,"Capture and Limitations")
add_bullets(doc,["Captured observations: page inventory, response metadata and fixed OpenAPI inventory.","Live verified fixture crawl: 2 pages, 2 observations, 0 redirects and 0 external links.","No arbitrary crawling, JavaScript interaction, form submission or third-party network discovery is enabled."])

page_break(doc)
# 8
add_title(doc, "Modules 3 and 4 - Web and REST API Assessment")
add_h2(doc,"Web Application Checks")
add_para(doc,"The active controlled-local adapter checks security-header presence, cookie attributes and response metadata. It can produce observations for missing CSP, X-Content-Type-Options, Referrer-Policy or Permissions-Policy and incomplete cookie attributes. These observations are metadata findings, not proof of exploitability.")
add_h2(doc,"REST API Inventory")
add_para(doc,"OpenAPI fixture/import processing limits path, operation and parameter counts. It validates local references, supported HTTP methods and parameter locations. It can inventory operations and parameter schemas, while authentication and access-control metadata are inspected only as declared information.")
add_code(doc,"backend/app/services/assessment_adapters.py",
'''operations = self._validate_openapi_fixture(api_document)
endpoint_inventory = self._normalize_endpoint_inventory(operations)
auth_metadata = self._authentication_metadata(endpoint_inventory)
access_control_metadata = self._access_control_metadata(endpoint_inventory)''',
"A fixed fixture response is parsed, normalized and inspected without replaying credentials or protected requests.")
add_code(doc,"backend/app/services/inventory_parsers.py",
'''MAX_OPENAPI_PATHS = 500
MAX_OPENAPI_OPERATIONS = 2_000
MAX_OPENAPI_PARAMETERS = 100
_SUPPORTED_METHODS = {method.value for method in ApiOperationMethod}''',
"Pydantic-facing parser constants bound document size and accepted operation methods.")
add_h2(doc,"Implemented / Deferred")
add_table(doc,["Check","Status"],[
["Header and cookie metadata","Fixture-verified"],["OpenAPI operation/parameter inventory","Fixture/import-verified"],["Authentication metadata presence","Metadata-only"],["BOLA/BFLA credential replay","Deferred"],["ZAP/Nuclei live execution","Disabled scaffold only"]])

page_break(doc)
# 9
add_title(doc, "Module 5 - AI-Assisted Security Intelligence")
add_h2(doc,"Finding Normalization and Local Intelligence")
add_para(doc,"The SecurityIntelligenceService supports authorized finding imports, duplicate fingerprints, CVSS assessment records, review items and deterministic advisory generation. A finding fingerprint uses normalized category, title and affected component values. The local provider has no network or mutation handle.")
add_code(doc,"backend/app/services/security_intelligence_service.py",
'''class LocalAdvisoryProvider:
    name = "local-rule-based-advisory-v1"

    def analyze(self, *, category: str, severity: str,
                remediation: str) -> dict[str, object]:
        return {
            "is_advisory": True,
            "summary": f"Review the {severity} {category} finding and verify supplied evidence.",
            "limitations": "Deterministic local analysis; not an LLM or independent verification.",
        }''',
"This is a deterministic local advisory provider, not a connected external language model.")
add_h2(doc,"Capabilities")
add_bullets(doc,["Imports findings and links evidence while retaining source provenance.","Deduplicates records by a category/title/component fingerprint.","Calculates CVSS 3.1 base scores and stores vectors and metadata.","Creates record-only review and remediation recommendation workflows.","Sanitizes report input and labels local guidance as advisory."])
add_h2(doc,"Explicit Limitations")
add_para(doc,"Gemini/OpenAI integration is not configured. The provider-neutral interface does not transmit data externally. Local output cannot independently confirm exploitability, rank organizational risk or replace human review.")

page_break(doc)
# 10
add_title(doc, "Module 6 - Approval and Controlled Testing")
add_h2(doc,"Roles and Maker-Checker")
add_para(doc,"An assessment run is pinned to the assessment, target, scope policy version, authorization and execution profile. An Analyst submits it. An independent Admin reviews it. The creator and submitter cannot approve or reject their own run.")
add_code(doc,"backend/app/api/deps.py",
'''if current_user.role not in allowed_roles:
    audit_service.record_event(
        event_type="auth.access_denied", resource_type="route",
        resource_id=request.url.path[:64], action=request.method,
        outcome=AuditOutcome.DENIED, actor=current_user,
    )
    raise AuthorizationError("You do not have permission to perform this action.")''',
"Route dependencies reject unauthorized roles and write a denied audit event.")
add_code(doc,"backend/app/services/assessment_run_service.py",
'''if run.created_by == admin.id or run.submitted_by == admin.id:
    raise AuthorizationError(
        "Run creators and submitters cannot approve or reject it."
)
# Revalidate the pinned target, policy, authorization and execution context before approval.''',
"Maker-checker separation is enforced in business logic, not only in the interface.")
add_h2(doc,"Lifecycle and Dispatch")
add_bullets(doc,["Draft or pending approval: immutable pinned plan creation and submission.","Approved/rejected: independent review decision and valid-until metadata.","Queued/running/completed: worker dispatch and result persistence.","Paused/resumed/cancelled: explicit state transitions with audit events.","Dispatch: JSON-only Celery payload, stale approval rejection and race-condition revalidation."])
add_image(doc,"approval.png",6.7)

page_break(doc)
# 11
add_title(doc, "Module 7 - Vulnerability Management and Reporting")
add_h2(doc,"Finding Lifecycle")
add_para(doc,"Findings have title, category, severity, status, risk priority, CVSS metadata, source and affected component. Open findings may become triaged, then remediated, false positive or accepted-risk. Risk acceptance is Admin-only; users cannot accept risk on findings they created. Evidence entries retain type, description, provenance and canonical integrity hash.")
add_code(doc,"backend/app/services/finding_service.py",
'''_ALLOWED_STATUS_TRANSITIONS: dict[FindingStatus, set[FindingStatus]] = {
    FindingStatus.OPEN: {FindingStatus.TRIAGED},
    FindingStatus.TRIAGED: {
        FindingStatus.REMEDIATED,
        FindingStatus.FALSE_POSITIVE,
        FindingStatus.ACCEPTED_RISK,
    },
}''',
"Finding status transitions are centrally bounded to prevent invalid lifecycle jumps.")
add_h2(doc,"Report Generation")
add_para(doc,"The ReportService assembles an assessment snapshot, finding set, execution provenance and limitations. Renderers create sanitized PDF, HTML, Markdown or JSON artifacts. Files are associated with report records and retrievable by authorized users.")
add_code(doc,"backend/app/services/report_renderers.py",
'''class JsonReportRenderer:
    format = "json"

    def render(self, document: ReportDocument) -> bytes:
        safe = sanitize_mapping(document)
        return (json.dumps(safe, sort_keys=True,
                           ensure_ascii=False, indent=2) + "\n").encode("utf-8")''',
"Report data is sanitized before serialization; the other renderers apply the same sanitization boundary.")
add_code(doc,"backend/app/api/v1/reports.py",
'''@router.post("/assessments/{assessment_id}/reports", response_model=ReportRead)
def create_assessment_report(assessment_id: UUID, payload: ReportCreate,
    actor: Annotated[User, Depends(require_roles(*_WRITE_ROLES))],
    service: Annotated[ReportService, Depends(_service)]) -> ReportRead:
    return ReportRead.model_validate(service.create_report(
        assessment_id, payload.report_type, payload.format,
        payload.snapshot_id, actor))''',
"Creating a report requires an Analyst or Admin and delegates snapshot/report assembly to the service.")

page_break(doc)
# 12
add_title(doc, "Database Design and API Communication")
add_image(doc,"database.png",6.75)
add_h2(doc,"Important Tables")
add_table(doc,["Domain","Tables"],[
["Identity","users, bootstrap_state"],["Governance","targets, scope_policies, assessment_authorizations"],
["Assessment","assessments, assessment_runs, run_approvals, run_events"],
["Results","findings, finding_evidence, finding_import_batches, finding_sources"],
["Reporting","assessment_snapshots, assessment_finding_snapshots, assessment_comparisons, report_records, report_artifacts"],
["Operations","run_dispatch_outbox, run_dispatch_attempts, audit_logs"],
["Inventory","asset_import_batches, discovered_assets, openapi_import_batches, api_operations, protocol_inventory_imports"],
])
add_h2(doc,"Relationships and Migration")
add_para(doc,"Assessments reference one target and one scope policy. Findings reference assessments and targets. Runs reference assessments and record pinned policy/authorization fields. Evidence belongs to findings. Reports reference assessments and optional snapshots. The migration history reaches merge head 0013_merge_heads.")
add_code(doc,"frontend/src/lib/apiClient.ts",
'''const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\\/$/, "")
    ?? "http://localhost:8000/api/v1";
const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { ...headers, Authorization: `Bearer ${token}` },
});''',
"The React client derives the API base URL from the environment and attaches a bearer token to authenticated requests.")

page_break(doc)
# 13
add_title(doc, "Complete End-to-End System Workflow")
add_image(doc,"lifecycle.png",6.75)
add_h2(doc,"Actual User Journey")
add_table(doc,["Step","Application Action","Persisted / Operational Effect"],[
["1","Open frontend; authenticate","JWT issued, user resolved"],["2","Dashboard loads","Read-only summaries and trends"],["3","Admin/Analyst manages target","Target metadata and audit event"],["4","Configure scope and authorization","Scope policy and authorization records"],["5","Create assessment","Assessment linked to target/policy"],["6","Create and submit run","Pinned plan and submitted state"],["7","Independent Admin reviews","Approval/rejection plus audit"],["8","Dispatch approved run","Queued Celery payload and outbox"],["9","Worker executes adapter","Controlled fixture or approved config only"],["10","Normalize observations","Findings and evidence stored"],["11","Review and remediate","Status updates and risk-control audit"],["12","Generate report","Sanitized artifact and report record"],
])
add_h2(doc,"Implementation Note")
add_para(doc,"The full journey is implemented for the local controlled fixture. Arbitrary internet reconnaissance, live ZAP/Nuclei testing, credential replay and external AI steps are not part of the live workflow.")

page_break(doc)
# 14
add_title(doc, "Security, Testing and Verification")
add_h2(doc,"Implemented Security Mechanisms")
add_table(doc,["Mechanism","Evidence in Implementation"],[
["Authentication","Bearer JWT login, password hashing and active-user resolution"],
["RBAC","Role dependencies for Admin, Analyst and Viewer routes"],
["Secret handling","Argon2 password hashing and AES-256-GCM credential vault"],
["Scope enforcement","Fail-closed policy evaluation and protected infrastructure denial"],
["Maker-checker","Independent review, stale-plan checks and immutable dispatch hash"],
["Input validation","Pydantic, bounded parsers and fixed adapter payload schemas"],
["Audit","Strict audit writes for authentication, operations and results"],
["Evidence integrity","Canonical hashing and sanitized report serialization"],
["Worker restrictions","Allowlisted tasks and fixed fixture/config boundaries"],
])
add_h2(doc,"Latest Verified Results")
add_table(doc,["Verification","Result"],[
["Backend pytest","186 passed, 12 warnings"],["Frontend Vitest","54 passed"],["Backend Ruff","Passed"],["Frontend TS/lint","Passed"],["Frontend production build","Passed"],["Docker services","PostgreSQL, Redis, backend, worker, frontend and fixture healthy"],["Migration","0013_merge_heads"],["Live readiness","database=ok, Redis=ok, report storage=ok"],["Live Playwright fixture","2 pages, 2 observations, 0 redirects, 0 external links"],
])
add_para(doc,"These results verify the repository test suite and the specified local environment. They do not prove arbitrary live third-party scanning, credential replay or external AI behavior.")

page_break(doc)
# 15
add_title(doc, "Limitations, Future Scope and Conclusion")
add_h2(doc,"Deferred and Excluded Functionality")
add_bullets(doc,["External Gemini/OpenAI integration: provider-neutral records exist locally; no external model, API key or data transfer is configured.","Live ZAP/Nuclei execution: bounded Compose adapters and fixtures exist, but dispatch does not enable public-target scanner execution.","Credential replay: target credentials are encrypted and RBAC-controlled, but BOLA/BFLA replay and exploitative authorization testing are intentionally excluded.","Advanced live crawling: only fixed fixture crawling is implemented; arbitrary JavaScript crawling and public ingestion are not enabled.","Public production deployment: not performed. TLS ingress, production CORS, persistent secrets and externally reviewed worker networking remain required.","GraphQL/WebSocket live testing: fixture parsers are implemented; live network testing is not enabled."])
add_h2(doc,"Future Production Requirements")
add_para(doc,"A future authorized environment would require a separately reviewed runner, legal and operational authorization, a non-public target allowlist, signed and pinned plans, stricter network egress controls, secret vault infrastructure, scanner licensing and isolation, and independent performance and penetration validation.")
add_h2(doc,"Conclusion")
add_para(doc,"ReconTact Matrix currently delivers an integrated, database-backed security assessment workflow with target governance, scope enforcement, fixed browser/API reconnaissance, normalized findings, local intelligence, independent run approval, evidence integrity, pause/resume/cancel operations, audit logging and sanitized report exports. The 186-backend-test and 54-frontend-test suites, lint/build checks, Docker readiness checks and live controlled fixture verification establish that the safe implementation scope works.")
add_para(doc,"The platform's practical value is in making authorized assessments repeatable, reviewable and auditable while keeping network execution deliberately bounded. The main future value lies in replacing or adding reviewed runners for external assessment engines and external AI providers, only within a production authorization and isolation model.")

# DOCX cleanup and save
doc.core_properties.title = "ReconTact Matrix Technical Project Report"
doc.core_properties.author = "Aleena Malik"
doc.core_properties.subject = "Integrated Web and REST API Security Assessment Platform"
doc.save(OUT / "ReconTact_Matrix_Technical_Project_Report.docx")

# PDF export - direct, reliable A4 rendering
pdf_path = OUT / "ReconTact_Matrix_Technical_Project_Report.pdf"
styles = getSampleStyleSheet()
body = ParagraphStyle('body', parent=styles['Normal'], fontName='Helvetica', fontSize=8.8, leading=12, alignment=4, textColor=colors.HexColor('#282c30'), spaceAfter=5)
small = ParagraphStyle('small', parent=body, fontSize=7.5, leading=9.5)
title_style = ParagraphStyle('title', parent=styles['Title'], fontName='Helvetica-Bold', fontSize=24, leading=28, textColor=colors.HexColor('#1f374e'), alignment=1, spaceAfter=18)
subtitle = ParagraphStyle('subtitle', parent=title_style, fontSize=13, leading=16, textColor=colors.HexColor('#2b5c7d'))
heading = ParagraphStyle('heading', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=16, leading=20, textColor=colors.HexColor('#1f374e'), spaceAfter=10)
code_style = ParagraphStyle('code', parent=small, fontName='Courier', fontSize=6.8, leading=8.2, backColor=colors.HexColor('#F4F6F8'), leftIndent=6, rightIndent=6, borderPadding=5)

pdf_doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, rightMargin=1.7*cm, leftMargin=1.7*cm, topMargin=1.5*cm, bottomMargin=1.5*cm, title='ReconTact Matrix Technical Project Report')
story=[]

def P(text, style=body):
    return Paragraph(text.replace('&','&amp;'), style)

def H(text):
    return Paragraph(text, heading)

def B(items):
    for item in items:
        story.append(Paragraph('• ' + item, body))

def pdf_table(headers, rows):
    data=[[Paragraph(str(h), small) for h in headers]]
    for row in rows:
        data.append([Paragraph(str(v).replace('&','&amp;'), small) for v in row])
    t=Table(data, repeatRows=1, colWidths=[None]*len(headers))
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#1f374e')),
        ('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('GRID',(0,0),(-1,-1),0.35,colors.HexColor('#aab3ba')),
        ('VALIGN',(0,0),(-1,-1),'TOP'),
        ('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),
        ('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),
    ]))
    story.append(t)
    story.append(Spacer(1,6))

def pdf_page(title, blocks):
    story.append(H(title))
    for kind, payload in blocks:
        if kind=='p': story.append(P(payload))
        if kind=='h': story.append(Paragraph(payload, subtitle))
        if kind=='b': B(payload)
        if kind=='table': pdf_table(payload[0], payload[1])
        if kind=='code':
            story.append(Paragraph(payload[0], small))
            story.append(Preformatted(payload[1].strip(), code_style))
            story.append(Paragraph(payload[2], small))
        if kind=='image':
            story.append(RLImage(str(OUT/payload), width=17.5*cm, height=8.4*cm))
    story.append(PageBreak())

# PDF title page
story.append(Spacer(1,3*cm)); story.append(Paragraph('RECONTACT MATRIX',title_style)); story.append(Paragraph('An Integrated Web and REST API Security Assessment Platform',subtitle)); story.append(Spacer(1,0.5*cm)); story.append(Paragraph('Technical Project Report', subtitle)); story.append(Spacer(1,1*cm))
for line in ['Prepared by: Aleena Malik','Registration: BsCys25F-0201','Department: Cyber Security','Institution: Shifa Tameer e Millat University','Supervisor: ','Submission date: December 2026']:
    story.append(Paragraph(line, ParagraphStyle('c',parent=body,alignment=1,fontSize=9)))
story.append(PageBreak())

pdf_page('Abstract and Project Overview',[
 ('h','Abstract'),('p','ReconTact Matrix is an implemented governance-oriented security assessment platform integrating React and TypeScript, FastAPI, PostgreSQL, Redis/Celery, Playwright, local assessment adapters, finding normalization, CVSS 3.1, evidence handling and report generation. Its implementation scope is safe and authorized; it is not a public arbitrary-target scanning system.'),
 ('h','Main Capabilities'),('b',['Target and scope management','Independent maker-checker approval','Controlled browser/API fixture inventory','Finding, evidence and CVSS management','Sanitized PDF, HTML, Markdown and JSON reports']),
 ('h','Scope Boundary'),('p','External AI calls, live ZAP/Nuclei execution, credential replay and public production deployment are deferred or excluded. The platform is verified in local Docker and fixture environments.'),
 ('table',( ['Area','Verified Technology'], [['Frontend','React 18, TypeScript, Vite, Tailwind CSS'],['Backend','Python 3.12, FastAPI, Pydantic, SQLAlchemy'],['Data/Queue','PostgreSQL 16, Redis 7, Celery'],['Browser/Reports','Playwright, Jinja2, ReportLab']]))
])
pdf_page('Problem, Objectives and Scope',[
 ('h','Problem Statement'),('p','Disconnected security tools create inconsistent records and can allow active testing to exceed scope. ReconTact Matrix centralizes governance and binds execution plans to persisted authorization.'),
 ('h','Objectives'),('b',['Centralize assessment records','Enforce scope and authorization','Separate maker and checker','Normalize findings and evidence','Support review, history and reporting']),
 ('h','Actual Scope'),('table',( ['Capability','Status','Boundary'], [['Target/scope','Implemented','Metadata and controlled simulation'],['Reconnaissance','Fixture-verified','Fixed internal two-page fixture'],['Web checks','Partial','Headers/cookies metadata'],['REST inventory','Implemented','OpenAPI fixture/import'],['Intelligence','Implemented locally','Deterministic advisory'],['Approval','Implemented','Independent Admin review']]))
])
pdf_page('System Architecture',[
 ('image','architecture.png'),
 ('h','Component Responsibilities'),('table',( ['Component','Responsibility'], [['Frontend','React UI and API calls'],['FastAPI','Auth, RBAC and route orchestration'],['PostgreSQL','Persistent records'],['Redis/Celery','Controlled background dispatch'],['Playwright','Fixed-fixture browser crawl'],['Services','Scope, adapters, CVSS and reports']])),
 ('p','Browser traffic reaches FastAPI over HTTP/JSON. SQLAlchemy persists state in PostgreSQL, Redis/Celery carries bounded worker tasks, and report storage writes artifacts locally.')
])
pdf_page('Technology Stack and Project Structure',[
 ('table',( ['Component','Technology','Purpose'], [['Frontend','React 18.3, TypeScript 5.6, Vite 6','UI'],['Backend','Python 3.12, FastAPI','REST API'],['Database','PostgreSQL 16, SQLAlchemy, Alembic','Persistence'],['Queue','Redis 7, Celery 5','Workers'],['Browser','Playwright','Fixture crawl'],['Reporting','Jinja2, ReportLab','Exports'],['Testing','pytest, Ruff, Vitest','Quality'],['Deployment','Docker Compose, Nginx','Local stack']])),
 ('h','Repository Structure'),('b',['backend/app/api/v1 - resource routes','backend/app/models and schemas - entities/contracts','backend/app/services and repositories - logic/persistence','backend/app/workers - allowlisted Celery tasks','frontend/src/features - React feature modules','frontend/src/lib/apiClient.ts - bearer API client','deploy - Docker Compose environments','docs - project documentation'])
])
pdf_page('Module 1 - Target and Scope',[
 ('p','Targets store metadata, lab reference, authorization reference and confirmation state. Scope policies contain allowed lab identifiers, path prefixes, exclusions, authorization status, policy status and expiry.'),
 ('code',('backend/app/api/v1/targets.py','@router.post("/{target_id}/scope-evaluate", response_model=ScopeDecisionRead)\ndef evaluate_simulated_scope(target_id: UUID, payload: ScopeEvaluationRequest,\n                            governance: ScopeGovernanceService) -> ScopeDecisionRead:\n    return governance.evaluate_simulated(target_id, payload)','Zero-network route delegation; Analyst or Admin role is required.')),
 ('code',('backend/app/services/scope_governance_service.py','if _is_infrastructure_protected(host_only) or _is_infrastructure_protected(\n    lab_id.split(":")[0]\n):\n    return self._record_decision(reason_code="DENY_INFRASTRUCTURE_PROTECTED")','The protected infrastructure denylist and loopback/link-local checks are fail-closed.')),
 ('h','Access'),('p','Admin and Analyst can write targets; Viewer can read. Activation requires authorization confirmation. Decisions are audit-recorded.')
])
pdf_page('Module 2 - Reconnaissance',[
 ('p','The Playwright crawler is restricted to controlled-fixture:8081. It uses private-address validation, fixed paths, JavaScript-disabled documents, blocked redirects/subresources and hard budgets.'),
 ('code',('backend/app/services/controlled_browser_crawler.py','FIXTURE_BASE_URL = "http://controlled-fixture:8081"\nFIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json"})\nMAX_CRAWL_PAGES = 2\nMAX_CRAWL_REQUESTS = 2\nMAX_PAGE_BYTES = 64 * 1024','Fixture and resource budgets are constants.')),
 ('code',('backend/app/services/controlled_browser_crawler.py','context = browser.new_context(\n    java_script_enabled=False,\n    service_workers="block",\n    accept_downloads=False,\n)','No scripts, downloads or service workers are executed.')),
 ('h','Verified Result'),('p','Live fixture crawl: 2 pages, 2 observations, 0 redirects and 0 external links. Arbitrary internet crawling is not implemented.')
])
pdf_page('Modules 3 and 4 - Web and REST Assessment',[
 ('h','Web Checks'),('p','The controlled adapter inspects security headers, cookie attributes and HTTP metadata. Missing headers and incomplete cookie attributes produce configuration observations, not exploit-confirmed findings.'),
 ('h','REST API'),('p','OpenAPI fixtures are validated and normalized into endpoint, method, parameter and schema records. Authentication and access-control checks inspect metadata only; credentials are not replayed.'),
 ('code',('backend/app/services/assessment_adapters.py','operations = self._validate_openapi_fixture(api_document)\nendpoint_inventory = self._normalize_endpoint_inventory(operations)\nauth_metadata = self._authentication_metadata(endpoint_inventory)\naccess_control_metadata = self._access_control_metadata(endpoint_inventory)','Fixture responses are parsed and normalized without protected runtime requests.')),
 ('table',( ['Check','Status'], [['Headers/cookies','Fixture-verified'],['OpenAPI inventory','Implemented'],['Auth metadata','Metadata-only'],['BOLA/BFLA replay','Deferred'],['ZAP/Nuclei live execution','Disabled scaffold']] ))
])
pdf_page('Module 5 - AI-Assisted Intelligence',[
 ('p','The SecurityIntelligenceService supports finding imports, source provenance, duplicate fingerprints, CVSS records and local advisory review.'),
 ('code',('backend/app/services/security_intelligence_service.py','class LocalAdvisoryProvider:\n    name = "local-rule-based-advisory-v1"\n    def analyze(self, *, category: str, severity: str, remediation: str):\n        return {"is_advisory": True,\n                "limitations": "Deterministic local analysis; not an LLM."}','Local deterministic rules provide advisory text only.')),
 ('h','Capabilities'),('b',['Normalized finding imports','Deduplication fingerprint','CVSS 3.1 base score storage','Evidence integrity and review records','Sanitized remediation summaries']),
 ('h','Limitation'),('p','Gemini/OpenAI is not connected. Local output does not independently confirm exploitability or replace human review.')
])
pdf_page('Module 6 - Approval and Controlled Testing',[
 ('p','Runs are pinned to assessment, target, scope-policy version, authorization and execution profile. Analysts submit; independent Admins approve or reject. Creators and submitters cannot review their own run.'),
 ('code',('backend/app/api/deps.py','if current_user.role not in allowed_roles:\n    audit_service.record_event(event_type="auth.access_denied",\n        resource_type="route", outcome=AuditOutcome.DENIED, actor=current_user)\n    raise AuthorizationError("You do not have permission to perform this action.")','Unauthorized roles are denied and audited.')),
 ('code',('backend/app/services/assessment_run_service.py','if run.created_by == admin.id or run.submitted_by == admin.id:\n    raise AuthorizationError("Run creators and submitters cannot approve or reject it.")','Maker-checker separation is enforced server-side.')),
 ('h','Lifecycle'),('b',['Draft/pending approval','Approved/rejected','Queued/running/completed','Paused/resumed/cancelled','JSON Celery dispatch with revalidation']),
 ('image','approval.png')
])
pdf_page('Module 7 - Vulnerability and Reporting',[
 ('p','Findings have severity, status, risk priority, source, affected component, evidence and remediation guidance. Status transitions are constrained, and risk acceptance is Admin-only.'),
 ('code',('backend/app/services/finding_service.py','_ALLOWED_STATUS_TRANSITIONS: dict[FindingStatus, set[FindingStatus]] = {\n    FindingStatus.OPEN: {FindingStatus.TRIAGED},\n    FindingStatus.TRIAGED: {FindingStatus.REMEDIATED,\n                           FindingStatus.FALSE_POSITIVE,\n                           FindingStatus.ACCEPTED_RISK},\n}','Finding state transitions are centralized.')),
 ('h','Report Workflow'),('p','A report request creates a snapshot-backed document, sanitizes data and writes a PDF, HTML, Markdown or JSON artifact to report storage.'),
 ('code',('backend/app/api/v1/reports.py','@router.post("/assessments/{assessment_id}/reports", response_model=ReportRead)\ndef create_assessment_report(assessment_id: UUID, payload: ReportCreate,\n    actor: User, service: ReportService) -> ReportRead:\n    return ReportRead.model_validate(service.create_report(\n        assessment_id, payload.report_type, payload.format, payload.snapshot_id, actor))','Report creation requires Analyst or Admin access.'))
])
pdf_page('Database Design and API Communication',[
 ('image','database.png'),
 ('table',( ['Domain','Tables'], [['Identity','users, bootstrap_state'],['Governance','targets, scope_policies, assessment_authorizations'],['Assessment','assessments, runs, approvals, events'],['Results','findings, evidence, import batches, sources'],['Reporting','snapshots, comparisons, report records/artifacts'],['Operations','dispatch outbox/attempts, audit_logs'],['Inventory','asset/OpenAPI/protocol inventory tables']])),
 ('p','Assessments link target and policy. Findings link assessment and target. Runs store pinned governance fields. Reports link assessment and optional snapshots. Migration head: 0013_merge_heads.'),
 ('code',('frontend/src/lib/apiClient.ts','const API_BASE_URL = import.meta.env.VITE_API_BASE_URL\n    ?? "http://localhost:8000/api/v1";\nheaders.set("Authorization", `Bearer ${token}`);','The React client attaches bearer authentication to API requests.'))
])
pdf_page('Complete End-to-End Workflow',[
 ('image','lifecycle.png'),
 ('table',( ['Step','Action','Effect'], [['1','Authenticate','JWT / active user'],['2','Dashboard','Read summaries'],['3','Manage target','Target/audit'],['4','Configure scope','Policy/authorization'],['5','Create assessment','Linked governance record'],['6','Submit run','Pinned approved plan'],['7','Admin review','Approved/rejected'],['8','Dispatch','Queued task/outbox'],['9','Worker execute','Fixed fixture/config'],['10','Persist results','Findings/evidence'],['11','Update remediation','Status/audit'],['12','Generate report','Sanitized artifact']])),
 ('p','The complete user journey is implemented for controlled fixtures. Arbitrary internet scanning and external AI are excluded.')
])
pdf_page('Security, Testing and Verification',[
 ('table',( ['Mechanism','Evidence'], [['Authentication','JWT, Argon2, active-user resolution'],['RBAC','Admin, Analyst and Viewer dependencies'],['Scope','Fail-closed policy and protected denylist'],['Maker-checker','Independent review and plan revalidation'],['Input','Pydantic and bounded parsers'],['Audit','Strict authenticated operation events'],['Evidence','Canonical integrity hashes'],['Worker','Allowlisted payload and fixed boundary']])),
 ('h','Verified Results'),('table',( ['Verification','Result'], [['Backend pytest','186 passed, 12 warnings'],['Frontend Vitest','54 passed'],['Backend Ruff','Passed'],['Frontend TypeScript/lint','Passed'],['Frontend build','Passed'],['Docker','All named services healthy'],['Migration','0013_merge_heads'],['Live readiness','Database, Redis, report storage OK'],['Playwright fixture','2 pages, 2 observations, 0 redirects, 0 external links']])),
 ('p','These results do not prove untested live third-party scanning or external AI behavior.')
])
pdf_page('Limitations, Future Scope and Conclusion',[
 ('h','Deferred and Excluded'),('b',['External Gemini/OpenAI integration','Live ZAP/Nuclei arbitrary-target execution','Credential replay and BOLA/BFLA exploitation','Public production deployment','Arbitrary-target live browser crawling','GraphQL/WebSocket live network testing']),
 ('h','Future Production Requirements'),('p','A future production environment requires a reviewed runner, legal authorization, target allowlisting, signed plans, strict egress controls, secret vault operations, scanner isolation/licensing and independent validation.'),
 ('h','Conclusion'),('p','ReconTact Matrix currently provides a database-backed, governance-oriented workflow for targets, scope, assessments, independent approval, controlled execution, findings, evidence, audit and report export.'),
 ('p','The local Docker suite and controlled fixture verification establish practical value for repeatable and auditable authorized assessments. Live third-party engines and external AI remain clearly separated as future integration work.')
])

# Remove extra trailing page break from last page
if story and isinstance(story[-1], PageBreak):
    story.pop()


def pdf_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica',7)
    canvas.setFillColor(colors.HexColor('#6e787e'))
    canvas.drawRightString(A4[0]-1.7*cm, 0.8*cm, f"ReconTact Matrix | Page {doc.page}")
    canvas.restoreState()

pdf_doc.build(story, onFirstPage=pdf_footer, onLaterPages=pdf_footer)

print(OUT / 'ReconTact_Matrix_Technical_Project_Report.docx')
print(OUT / 'ReconTact_Matrix_Technical_Project_Report.pdf')
