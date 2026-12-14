from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(r"c:\Users\Saad\.copilot\chats\43f3219f-df60-4f1c-89d1-d36c3e889293\RECONTACT-MATRIX-1")
OUT = ROOT / "docs" / "project-report"
OUT.mkdir(parents=True, exist_ok=True)
OUTPUT = OUT / "ReconTact Matrix Project Report.docx"

NAVY = "1F374E"
BLUE = "2B5C7D"
DARK = "25292C"
LIGHT = "EDF2F6"


def make_font(size, bold=False, mono=False):
    if mono:
        try:
            return ImageFont.truetype("cour.ttf", size)
        except Exception:
            pass
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def draw_diagram(filename, title, nodes, arrows, size=(1600, 780)):
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    draw.text((55, 28), title, fill="#1F374E", font=make_font(34, True))
    for cx, cy, lines in nodes:
        width, height = 290, 118
        x1, y1 = cx-width//2, cy-height//2
        x2, y2 = cx+width//2, cy+height//2
        draw.rounded_rectangle((x1,y1,x2,y2), radius=16, fill="#EDF2F6", outline="#2B5C7D", width=4)
        y = y1 + 24
        for line in lines:
            box = draw.textbbox((0,0), line, font=make_font(23))
            tw = box[2]-box[0]
            draw.text((cx-tw/2, y), line, fill="#25292C", font=make_font(23))
            y += 34
    for x1,y1,x2,y2,label in arrows:
        draw.line((x1,y1,x2,y2), fill="#2B5C7D", width=5)
        import math
        dx,dy=x2-x1,y2-y1
        mag=max((dx*dx+dy*dy)**0.5,1)
        ux,uy=dx/mag,dy/mag
        px,py=-uy,ux
        back=24
        tip=(x2,y2)
        left=(x2-ux*back+px*12,y2-uy*back+py*12)
        right=(x2-ux*back-px*12,y2-uy*back-py*12)
        draw.polygon([tip,left,right], fill="#2B5C7D")
        if label:
            lx=(x1+x2)//2
            ly=(y1+y2)//2-30
            draw.text((lx,ly),label,fill="#1F374E",font=make_font(20))
    image.save(OUT / filename)


draw_diagram("architecture.png", "Figure 1 — Overall System Architecture", [
    (170,390,["React / TypeScript","Frontend"]),
    (520,390,["FastAPI","Backend"]),
    (870,220,["PostgreSQL","Persistence"]),
    (870,390,["Redis / Celery","Task Processing"]),
    (870,560,["Assessment","Services"]),
    (1230,390,["Controlled Fixture","and Report Storage"]),
], [
    (315,390,375,390,"HTTP / JSON"),
    (665,390,725,220,"SQLAlchemy"),
    (665,390,725,390,"Broker / Tasks"),
    (665,390,725,560,"Adapter Calls"),
    (1015,390,1085,390,"Fixed Boundary"),
])

draw_diagram("database.png", "Figure 2 — Major Database Relationships", [
    (180,250,["users"]),(470,250,["targets"]),(760,250,["scope_policies"]),(1050,250,["assessments"]),(1370,250,["assessment_runs"]),
    (470,560,["findings"]),(760,560,["finding_evidence"]),(1050,560,["reports"]),(1370,560,["audit_logs"]),
], [
    (325,250,325,250,""),(615,250,615,250,""),(905,250,905,250,""),(1195,250,1225,250,""),
    (1050,395,470,470,"produces"),(470,395,760,470,"supports"),(1050,395,1050,470,"exports"),(1370,395,1370,470,"records"),
])

draw_diagram("workflow.png", "Figure 3 — Complete Assessment Workflow", [
    (150,390,["Target &","Scope"]),(390,390,["Assessment"]),(630,390,["Submit"]),(870,390,["Admin Review"]),(1110,390,["Execution"]),(1350,390,["Findings &","Report"]),
], [
    (295,390,245,390,""),(535,390,485,390,""),(775,390,725,390,""),(1015,390,965,390,""),(1255,390,1205,390,""),
])

draw_diagram("approval.png", "Figure 4 — Run Approval and Execution Lifecycle", [
    (190,390,["Draft"]),(450,390,["Pending Approval"]),(710,390,["Approved"]),(710,620,["Rejected"]),(990,390,["Queued"]),(1240,390,["Running"]),(1450,390,["Completed"]),
], [
    (335,390,305,390,""),(595,390,565,390,""),(595,445,565,575,""),(855,390,845,390,""),(1135,390,1095,390,""),(1360,390,1305,390,""),
])


def set_cell_shading(cell, fill):
    pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def set_repeat_header(row):
    pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    pr.append(el)


def set_page_number(paragraph):
    run = paragraph.add_run("Page ")
    run.font.name = "Times New Roman"
    run.font.size = Pt(9)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r = paragraph.add_run()
    r._r.extend([fld_begin, instr, fld_end])


def add_toc(paragraph):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "Table of Contents — Update field in Microsoft Word"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def setup_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.70)
    section.left_margin = Inches(0.85)
    section.right_margin = Inches(0.85)
    section.header_distance = Inches(0.25)
    section.footer_distance = Inches(0.25)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor(37,41,44)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for name, size, color in [("Title",26,NAVY),("Heading 1",16,NAVY),("Heading 2",14,BLUE),("Heading 3",12,BLUE)]:
        style = styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.space_before = Pt(8)
        style.paragraph_format.space_after = Pt(5)

    header = section.header.paragraphs[0]
    header.text = "ReconTact Matrix"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in header.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(110,120,126)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_page_number(footer)
    for run in footer.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(9)

    settings = doc.settings.element
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)
    return doc


def heading(doc, text, level=1):
    return doc.add_paragraph(text, style=f"Heading {level}")


def para(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if bold_prefix and text.startswith(bold_prefix):
        p.add_run(bold_prefix).bold = True
        p.add_run(text[len(bold_prefix):])
    else:
        p.add_run(text)
    return p


def bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.first_line_indent = Inches(-0.15)
        p.paragraph_format.line_spacing = 1.35
        p.paragraph_format.space_after = Pt(2)
        p.add_run(item)


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_repeat_header(t.rows[0])
    for i,h in enumerate(headers):
        c=t.rows[0].cells[i]
        c.text=h
        set_cell_shading(c,NAVY)
        c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for r in c.paragraphs[0].runs:
            r.bold=True
            r.font.color.rgb=RGBColor(255,255,255)
            r.font.size=Pt(8.5)
            r.font.name="Times New Roman"
    for ri,row in enumerate(rows):
        cells=t.add_row().cells
        for i,v in enumerate(row):
            cells[i].text=str(v)
            cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
            for r in cells[i].paragraphs[0].runs:
                r.font.size=Pt(8.5)
                r.font.name="Times New Roman"
    if widths:
        for row in t.rows:
            for i,w in enumerate(widths):
                row.cells[i].width=Inches(w)
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t


def code(doc, path, snippet, explanation):
    p=doc.add_paragraph()
    p.paragraph_format.space_before=Pt(3)
    p.paragraph_format.space_after=Pt(2)
    r=p.add_run(path)
    r.bold=True
    r.font.name="Times New Roman"
    r.font.size=Pt(9)
    r.font.color.rgb=RGBColor.from_string(BLUE)
    t=doc.add_table(rows=1,cols=1)
    t.style="Table Grid"
    c=t.cell(0,0)
    set_cell_shading(c,"F4F6F8")
    cp=c.paragraphs[0]
    cp.paragraph_format.left_indent=Inches(0.05)
    cp.paragraph_format.right_indent=Inches(0.05)
    cp.paragraph_format.space_after=Pt(0)
    cr=cp.add_run(snippet)
    cr.font.name="Courier New"
    cr.font.size=Pt(8)
    cp=doc.add_paragraph(explanation)
    cp.paragraph_format.space_after=Pt(3)
    cp.runs[0].italic=True
    cp.runs[0].font.size=Pt(9)


def figure(doc, filename, caption):
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(OUT/filename),width=Inches(6.65))
    c=doc.add_paragraph(caption)
    c.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for r in c.runs:
        r.italic=True
        r.font.size=Pt(9)


def page(doc):
    doc.add_page_break()


doc=setup_document()

# Title page
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before=Inches(0.65)
r=p.add_run("RECONTACT MATRIX")
r.bold=True;r.font.name="Times New Roman";r.font.size=Pt(28);r.font.color.rgb=RGBColor.from_string(NAVY)
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run("A Local-First, Governance-Oriented\nWeb and REST API Security Assessment Platform")
r.font.name="Times New Roman";r.font.size=Pt(16);r.font.color.rgb=RGBColor.from_string(BLUE)
p=doc.add_paragraph("University Project Report")
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.runs[0].bold=True;p.runs[0].font.size=Pt(13)
for text in [
    "Submitted by: Aleena Malik",
    "Registration Number: BsCys25F-0201",
    "Department: Cyber Security",
    "Institution: Shifa Tameer e Millat University",
    "Project Category: Information Security",
    "Academic Session: [Academic Session]",
    "Submission Date: [Submission Date]",
]:
    p=doc.add_paragraph(text)
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.name="Times New Roman"
    p.runs[0].font.size=Pt(11)
page(doc)

# Contents
heading(doc,"Table of Contents")
p=doc.add_paragraph();add_toc(p)
page(doc)

# Abstract
heading(doc,"Abstract")
para(doc,"ReconTact Matrix is a local-first, governance-oriented web and REST API security assessment platform implemented with React, TypeScript, FastAPI, PostgreSQL, Redis and Celery. The project integrates target registration, scope-policy administration, authorization records, assessment runs, maker-checker approval, controlled Playwright and HTTP execution, finding normalization, evidence management, CVSS 3.1 metadata and report export in one application environment.")
para(doc,"The platform addresses the practical difficulty of managing security assessment work across disconnected tools. Its principal design objective is to prevent active testing from proceeding outside an authorized and explicitly pinned execution plan. The system uses server-side role checks, pinned run hashes, scope revalidation, audit events and an allowlisted background-task configuration. Implemented execution is limited to synthetic profiles, the fixed internal controlled fixture and an authorized HTTPS configuration adapter. It does not provide unrestricted penetration testing or live third-party target execution.")
para(doc,"The reported verification environment used PostgreSQL 16, Redis 7, Python 3.12 and a React/Vite frontend. The verification evidence records 186 passing backend tests and 54 passing frontend tests. Backend and frontend lint checks, the frontend production build and previously verified Docker runtime readiness were also reported successful. These results confirm repository and controlled-environment behavior but do not demonstrate complete security, public production readiness or live arbitrary-target testing.")
heading(doc,"Key Terms",2)
bullets(doc,["Governed security assessment: a run bounded by target, scope, authorization and approval records.","Controlled-local execution: activity restricted to the repository's internal fixture service.","Maker-checker workflow: an independent administrator reviews an analyst-created run.","Local intelligence: deterministic advisory logic rather than an external language model."])

# Chapter 1
heading(doc,"Chapter 1: Introduction")
heading(doc,"1.1 Background",2)
para(doc,"Web applications and REST APIs now contain substantial business logic and sensitive data. Security assessment therefore requires an organized process that identifies exposed assets, checks configuration and authentication metadata, records findings, manages remediation and produces reports. In many environments these activities are distributed across separate tools and manual documents, making consistent scope enforcement and evidence handling difficult.")
heading(doc,"1.2 Problem Statement",2)
para(doc,"Disconnected tools may produce inconsistent finding formats and provide insufficient evidence of scope authorization. Active automated testing can also leave the intended target or create disruptive traffic. ReconTact Matrix was developed to centralize the assessment record and ensure that execution remains tied to target, scope, approval and an immutable run plan.")
heading(doc,"1.3 Motivation and Objectives",2)
bullets(doc,["Maintain one governed view of targets, assessments, findings, evidence and reports.","Represent authorization and scope as persistent, reviewable records.","Separate run submission from independent administrative approval.","Provide bounded controlled-local and synthetic execution modes.","Normalize asset and finding records while preserving source provenance.","Support pause, resume, cancellation and audit review.","Generate snapshot-bound report artifacts in supported formats."])
heading(doc,"1.4 Project Scope",2)
para(doc,"The implemented scope includes target and scope management, synthetic and fixture inventory, controlled Playwright crawling, OpenAPI parsing, bounded web configuration observations, local security intelligence, independent run approval, finding and evidence workflows, report generation and assessment history. External AI providers, live ZAP/Nuclei arbitrary-target execution, credential replay, destructive testing and public production deployment remain outside the verified implementation scope.")
heading(doc,"1.5 Intended Users",2)
table(doc,["Role","Implemented Responsibility"],[
["Administrator","Review approvals, dispatch approved runs, manage risk acceptance and perform administrative functions."],
["Analyst","Create targets and assessments, submit runs, import authorized findings and manage findings/evidence."],
["Viewer","Read permitted application records and reports."],
],[1.4,5.2])
page(doc)

# Chapter 2
heading(doc,"Chapter 2: System Overview and Technology Stack")
heading(doc,"2.1 Technology Stack",2)
table(doc,["Component","Technology","Project Responsibility"],[
["Frontend","React 18, TypeScript 5, Vite 6","Protected UI, navigation and API integration"],
["State and Data","React Query, React Hook Form, Zod","Server-state caching, mutations and form validation"],
["Styling and Charts","Tailwind CSS, Recharts, Lucide","Responsive interface, charts and icons"],
["Backend","Python 3.12, FastAPI, Pydantic","REST API, validation and dependency enforcement"],
["Persistence","PostgreSQL 16, SQLAlchemy 2","Transactions, relationships and ORM persistence"],
["Migration","Alembic","Schema revision and merge-head management"],
["Queue","Redis 7, Celery 5","Broker, task routing and background execution"],
["Browser","Playwright","Fixed-fixture controlled crawling"],
["Security","Argon2, PyJWT, cryptography","Password hashing, JWTs and credential encryption"],
["Reporting","Jinja2, ReportLab","HTML and PDF report rendering"],
["Deployment","Docker Compose, Docker, Nginx","Local isolated services and frontend serving"],
],[1.2,2.1,3.3])
heading(doc,"2.2 Technology Interaction",2)
para(doc,"The React frontend communicates with FastAPI through JSON HTTP requests. The API attaches the bearer JWT and calls Pydantic schemas, role dependencies and service classes. SQLAlchemy accesses PostgreSQL, while dispatch operations publish allowlisted Celery task names through Redis. Workers open independent database sessions and execute only supported adapters.")
heading(doc,"2.3 Local Deployment",2)
para(doc,"Docker Compose isolates PostgreSQL and Redis on an internal network. The backend and worker use named volumes and environment settings. The controlled fixture runs on an internal service address. ZAP and Nuclei are optional profile services and are not attached to normal run dispatch. The frontend development server or Nginx production build provides the browser interface.")
page(doc)

# Chapter 3
heading(doc,"Chapter 3: System Architecture and Design")
figure(doc,"architecture.png","Figure 1 — Overall system architecture")
heading(doc,"3.1 Frontend Layer",2)
para(doc,"The frontend uses React Router to protect application routes and React Query to retrieve server state. `AuthContext` restores the authenticated user from `sessionStorage` and exposes login, logout and registration operations.")
heading(doc,"3.2 API and Authentication Layer",2)
para(doc,"FastAPI exposes versioned routes under `/api/v1`. Pydantic validates request and response payloads. JWT dependency resolution identifies the user, while role dependencies permit only the configured role set.")
heading(doc,"3.3 Persistence and Queueing",2)
para(doc,"PostgreSQL stores governance, assessment, run, finding, evidence, report and audit records. Redis is the Celery broker and result backend. The Celery worker is limited to explicitly allowlisted task names.")
heading(doc,"3.4 Assessment, Evidence and Reporting",2)
para(doc,"Assessment adapters convert fixture or configuration observations into normalized finding records. Evidence retains provenance and a canonical integrity hash. Report assembly uses a completed snapshot, ensuring that report content is bound to captured assessment state.")
page(doc)

# Chapter 4 - Modules I
heading(doc,"Chapter 4: Functional Modules and Implementation")
heading(doc,"4.1 Target Management and Scope Configuration",2)
para(doc,"This module establishes a registered target, authorization state and approved scope before any assessment run. A target stores name, description, type, base URL, lab reference and authorization confirmation. Scope policies specify allowed lab identifiers, path prefixes, exclusions, authorization status, policy status and expiry.")
para(doc,"The frontend provides target search, creation, editing, lifecycle controls and scope-policy review. The backend routes include `GET /targets`, `POST /targets`, target activation/deactivation/archive operations, scope-policy routes and `POST /targets/{target_id}/scope-evaluate`. Scope evaluation performs a zero-network simulation and rejects protected infrastructure hosts.")
para(doc,"The actual model is `targets`, with foreign keys for creator and updater. `scope_policies` is related to the target and stores versioned governance data. An active target, confirmed authorization and active, approved, unexpired policy are required for later execution.")
heading(doc,"4.2 Reconnaissance and Attack-Surface Discovery",2)
para(doc,"Reconnaissance is implemented in two forms: bounded synthetic asset/OpenAPI imports and Playwright crawling of the fixed `controlled-fixture:8081` service. The synthetic UI imports JSON assets, OpenAPI operations, GraphQL SDL and WebSocket metadata. It does not perform internet discovery.")
para(doc,"The controlled crawler allows only `/web/config` and `/api/openapi.json`, disables JavaScript and service workers, blocks downloads and redirects, validates private DNS resolution and limits execution to two pages and two requests. Live verification recorded two pages and two observations, with zero redirects and zero external links.")
para(doc,"Asset and protocol inventory are stored in `asset_import_batches`, `discovered_assets`, `openapi_import_batches`, `api_operations` and `protocol_inventory_imports`. These records preserve fixture provenance and are not evidence of external discovery.")
page(doc)

# Chapter 4 - Modules II
heading(doc,"4.3 Web Application Security Assessment",2)
para(doc,"The implemented web module inspects fixed-fixture security headers and cookie attributes. It may identify missing CSP, X-Content-Type-Options, Referrer-Policy or Permissions-Policy values and missing cookie attributes. These observations describe configuration metadata rather than confirmed exploitability.")
heading(doc,"4.4 REST API Security Assessment and Inventory",2)
para(doc,"The REST API module imports and validates bounded OpenAPI fixtures. It inventories paths, methods, operation IDs, summaries, parameters and response metadata. It can also inspect whether authentication schemes are declared and whether authorization-denial responses are documented.")
para(doc,"Credential replay and live BOLA/BFLA testing are not implemented. Protected operations are not requested, and authentication or access-control findings are based on metadata where explicitly documented.")
heading(doc,"4.5 Security Intelligence and Finding Normalization",2)
para(doc,"The security intelligence service imports structured findings, preserves source provenance, creates duplicate fingerprints and calculates CVSS 3.1 metadata. A finding fingerprint combines normalized category, title and affected-component values.")
para(doc,"The local advisory provider is deterministic. It constructs a summary and remediation guidance from category, severity and supplied remediation text. It does not send data to an external model and cannot independently verify exploitability. Gemini/OpenAI integration is deferred.")
heading(doc,"4.6 Implementation Status",2)
table(doc,["Module Area","Actual Status","Boundary"],[
["Targets and scope","Implemented","Simulation and persisted policy enforcement"],
["Reconnaissance","Fixture verified","Fixed internal Playwright crawl"],
["Web checks","Partially implemented","Headers, cookies and fixture metadata"],
["REST inventory","Implemented for fixture/import","No credential replay or protected requests"],
["Security intelligence","Implemented locally","Deterministic advisory logic"],
],[1.7,1.8,3.1])
page(doc)

# Chapter 4 - Modules III
heading(doc,"4.7 Human Approval and Controlled Execution",2)
para(doc,"Assessment runs are separate from assessments and store an exact pinned plan. The plan includes assessment, target, scope-policy version, authorization, hostname, execution mode, adapter, fixture/profile and synthetic fixture values. A SHA-256 hash commits the pinned plan to a single 64-character value.")
para(doc,"An analyst creates and submits a run. An independent administrator approves or rejects it. The creator or submitter cannot review their own run. Dispatch is possible only for an approved run and is repeated by the worker only after scope revalidation.")
heading(doc,"4.8 Vulnerability Management, Evidence and Reporting",2)
para(doc,"Findings use severity, status, risk priority, risk score, origin and affected-component fields. Finding status transitions are constrained from open to triage and then to remediation, false-positive or risk acceptance. Risk acceptance is restricted to administrators, and the finding creator cannot accept their own risk.")
para(doc,"Evidence retains the evidence reference, type, description, provenance, origin and execution mode. Report generation requires a completed assessment snapshot and supports PDF, HTML, JSON and Markdown formats. Report artifacts are sanitized, stored and associated with immutable report metadata.")
heading(doc,"4.9 Module Interaction",2)
para(doc,"Target and scope records feed assessment creation. Assessment runs pin target and authorization state. Adapters create normalized findings and evidence. Findings feed status and risk management. Snapshots preserve report inputs and assessment history. Audit records receive important authentication and governance events throughout the workflow.")
page(doc)

# Chapter 5
heading(doc,"Chapter 5: Database Design")
figure(doc,"database.png","Figure 2 — Major database relationships")
heading(doc,"5.1 Identity and Governance",2)
para(doc,"`users` stores unique email addresses, Argon2 password hashes, role values and active status. `bootstrap_state` tracks first-administrator bootstrapping. `targets` stores target metadata and authorization confirmation. `scope_policies` stores versioned scope, authorization and expiry information. `target_credentials` stores encrypted credential data with separate key identifiers and write-only handling.")
heading(doc,"5.2 Assessments and Runs",2)
para(doc,"`assessments` links a target and scope policy to a named assessment. `assessment_runs` pins the exact execution plan and run state. `run_approvals` records approval or rejection decisions. `run_events` stores ordered lifecycle events. `run_dispatch_outbox` and `run_dispatch_attempts` provide durable dispatch and retry records.")
heading(doc,"5.3 Findings and Evidence",2)
para(doc,"`findings` belongs to an assessment and target. `finding_evidence` belongs to a finding and stores evidence metadata and integrity hashes. `assessment_authorizations`, `finding_import_batches`, `finding_sources`, `finding_score_assessments`, `finding_intelligence_runs` and `finding_review_items` support authorization and security-intelligence workflows.")
heading(doc,"5.4 Inventory, History and Reports",2)
para(doc,"Asset and API inventory is stored in the synthetic and protocol inventory tables. Assessment snapshots and finding snapshots support history and comparison. `report_records` stores report lifecycle and metadata, while `report_artifacts` stores MIME type, size and storage digest. `audit_logs` records append-only governance events.")
heading(doc,"5.5 Migration Head",2)
para(doc,"Alembic migration revisions progress through a merge of API schema, credential-vault and protocol-inventory branches. The current head is `0013_merge_heads`. The migration merge file revises `0012_api_schema`, `0012_target_vault` and `0012_protocol_inventory`.")
page(doc)

# Chapter 6
heading(doc,"Chapter 6: Complete System Workflow")
figure(doc,"workflow.png","Figure 3 — Complete end-to-end assessment workflow")
heading(doc,"6.1 Startup and Authentication",2)
para(doc,"Docker starts PostgreSQL and Redis. The backend entrypoint applies `alembic upgrade head` before starting Uvicorn. The frontend loads authentication configuration and protected routes. A successful login verifies the Argon2 password, creates a JWT and stores the bearer token in `sessionStorage`. The frontend subsequently calls `/auth/me` to restore or invalidate the session.")
heading(doc,"6.2 Target and Scope",2)
para(doc,"An administrator or analyst creates a target, confirms authorization metadata and creates a scope policy. The policy is reviewed and activated. Scope evaluation rejects infrastructure targets and invalid or unapproved policy states without making network requests.")
heading(doc,"6.3 Assessment and Approval",2)
para(doc,"The user creates an assessment linked to an active target and policy, then creates a run. The run is pinned and submitted. An independent administrator may approve or reject it. Approval is not execution: dispatch is a separate Admin action.")
heading(doc,"6.4 Worker Execution",2)
para(doc,"Dispatch creates a Redis/Celery outbox and task attempt. The worker opens a database session, rechecks approval and scope, sets the run to running and calls the allowlisted adapter. Synthetic tasks persist fixture findings. Controlled-local tasks may access only the fixed fixture. Authorized configuration tasks may perform one bounded HTTPS homepage request.")
heading(doc,"6.5 Findings, Reports and Audit",2)
para(doc,"The adapter returns normalized observations. The backend creates findings and evidence, updates the run and records events. A completed assessment is snapshotted. Report generation uses that snapshot and writes sanitized PDF, HTML, JSON or Markdown artifacts. Audit events record important actions and denials throughout the process.")
figure(doc,"approval.png","Figure 4 — Run approval and execution lifecycle")
page(doc)

# Chapter 7
heading(doc,"Chapter 7: Authentication and Security Controls")
heading(doc,"7.1 Password and JWT Authentication",2)
para(doc,"Passwords are hashed using Argon2. The JWT contains subject, role, access-token type, issue time and expiry. Token decoding requires these claims and verifies the configured signing algorithm.")
heading(doc,"7.2 Role-Based Access Control",2)
para(doc,"FastAPI dependencies require the correct role set for protected routes. Admin and Analyst users can perform configured write operations. Viewer access is read-oriented. Unauthorized routes write denied audit events and return authorization errors.")
heading(doc,"7.3 Scope and Maker-Checker Controls",2)
para(doc,"Scope validation is fail-closed. Target activation requires authorization confirmation, policy review and active status. A run cannot be approved or executed if it has changed after submission. Independent review blocks self-approval by the run creator or submitter.")
heading(doc,"7.4 Pinned Plan and Worker Allowlisting",2)
para(doc,"A SHA-256 plan hash is created from the assessment, target, scope, authorization, execution mode, adapter and profile fields. Worker dispatch accepts only synthetic, controlled-local and authorized-configuration task names. ZAP and Nuclei live execution are not attached to normal dispatch.")
heading(doc,"7.5 Additional Protections",2)
bullets(doc,["Credentials use AES-256-GCM storage with a separate 32-byte base64 key.","Pydantic validates request structure and constrained values.","Sanitization removes or redacts secret-like fields and limits metadata size.","Database constraints validate execution modes, plan lengths and status relationships.","Correlation IDs connect request, audit and run events.","Report and evidence data are sanitized before serialization."])
page(doc)

# Chapter 8
heading(doc,"Chapter 8: Implementation Examples and Code Explanation")
code(doc,"backend/app/main.py",
'''app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.APP_ENV != "production" else None,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS)
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)''',
"This creates the application, configures environment-dependent documentation and registers all API v1 routers.")
code(doc,"backend/app/core/security.py",
'''_password_hasher = PasswordHasher()

def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return _password_hasher.verify(plain_password, hashed_password)''',
"Argon2 creates the password hash during registration and verifies the password during login.")
code(doc,"backend/app/api/deps.py",
'''if current_user.role not in allowed_roles:
    audit_service.record_event(
        event_type="auth.access_denied",
        outcome=AuditOutcome.DENIED,
        actor=current_user,
    )
    raise AuthorizationError("You do not have permission to perform this action.")''',
"This role guard rejects unauthorized route operations and writes a denied audit event.")
code(doc,"backend/app/services/scope_governance_service.py",
'''if _is_infrastructure_protected(host_only) or _is_infrastructure_protected(
    lab_id.split(":")[0]
):
    return self._record_decision(
        allowed=False,
        reason_code="DENY_INFRASTRUCTURE_PROTECTED",
    )''',
"This fail-closed check protects internal infrastructure before any target or policy match is attempted.")

# Chapter 8 continued
heading(doc,"Chapter 8: Implementation Examples (continued)")
code(doc,"backend/app/services/controlled_browser_crawler.py",
'''FIXTURE_BASE_URL = "http://controlled-fixture:8081"
FIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json"})
MAX_CRAWL_PAGES = 2
MAX_CRAWL_REQUESTS = 2
MAX_PAGE_BYTES = 64 * 1024''',
"These constants keep browser crawling fixed to the internal fixture and bounded by strict resource limits.")
code(doc,"backend/app/services/assessment_adapters.py",
'''operations = self._validate_openapi_fixture(api_document)
endpoint_inventory = self._normalize_endpoint_inventory(operations)
auth_metadata = self._authentication_metadata(endpoint_inventory)
access_control_metadata = self._access_control_metadata(endpoint_inventory)''',
"The OpenAPI document is normalized and reviewed for metadata only; credentials are not replayed.")
code(doc,"backend/app/services/assessment_run_service.py",
'''if run.created_by == admin.id or run.submitted_by == admin.id:
    raise AuthorizationError(
        "Run creators and submitters cannot approve or reject it."
)''',
"This server-side check enforces independent maker-checker review.")
code(doc,"backend/app/workers/controlled_local_tasks.py",
'''payload = validate_controlled_local_run_payload({...})
db = get_session_factory()()
try:
    return execute_controlled_local_run(db, payload)
finally:
    db.close()''',
"The worker validates the JSON task payload, opens a database session and executes only the fixed controlled-local executor.")
code(doc,"backend/app/services/report_renderers.py",
'''safe = sanitize_mapping(document)
return (json.dumps(safe, sort_keys=True,
               ensure_ascii=False, indent=2) + "\\n").encode("utf-8")''',
"This JSON renderer sanitizes report data before serialization. Other renderers use equivalent sanitization boundaries.")
page(doc)

# Chapter 9
heading(doc,"Chapter 9: Testing and Verification")
heading(doc,"9.1 Backend Verification",2)
para(doc,"The reported backend suite contains 186 passing tests with 12 warnings. The suite covers authentication and RBAC, database identity, target and scope governance, assessments and runs, dispatch/outbox infrastructure, findings and evidence, CVSS, audit logs, synthetic inventory, OpenAPI parsing, controlled browser behavior and report structures.")
heading(doc,"9.2 Frontend Verification",2)
para(doc,"The frontend suite contains 54 passing tests across 16 test files. Coverage includes login and authentication state, navigation, target and scope pages, assessment and run workflows, findings, audit logs, security intelligence, inventory interfaces, history/comparison/report pages and API-client behavior.")
heading(doc,"9.3 Build and Runtime Status",2)
table(doc,["Verification","Reported Result","Interpretation"],[
["Backend Ruff","Passed","Backend source lint is clean according to Ruff"],
["Frontend TypeScript/lint","Passed","Frontend types and lint validation succeeded"],
["Frontend production build","Passed","Vite production output compiled successfully"],
["Docker services","Previously healthy","PostgreSQL, Redis, backend, worker, frontend and fixture containers were healthy"],
["Readiness endpoints","Database, Redis and storage OK","Controlled local runtime dependencies were ready"],
["Migration head","`0013_merge_heads`","Database schema reached the merged revision"],
["Live Playwright fixture","2 pages, 2 observations","Zero redirects and zero external links were observed"],
],[1.8,2.2,2.6])
heading(doc,"9.4 Verification Boundaries",2)
para(doc,"Passing tests do not establish that the platform is free from vulnerabilities or ready for unrestricted public deployment. They do not prove arbitrary live penetration testing, external AI behavior, credential replay or third-party scanner effectiveness.")

# Chapter 10
heading(doc,"Chapter 10: Limitations and Future Enhancements")
heading(doc,"10.1 Current Limitations",2)
bullets(doc,["External Gemini/OpenAI integration is deferred; the local security intelligence provider remains deterministic and advisory.","Live ZAP/Nuclei execution is disabled in normal dispatch and is not capable of arbitrary caller-defined targets.","Credential replay for BOLA/BFLA testing is deferred.","The controlled browser crawler is restricted to the fixed local fixture.","GraphQL and WebSocket operations are fixture/inventory based rather than live network testing.","Public production deployment and external TLS ingress have not been verified.","Authorized HTTPS configuration checks perform only one bounded homepage request and do not crawl or submit credentials."])
heading(doc,"10.2 Reasonable Future Enhancements",2)
para(doc,"Future development could add independently reviewed external scanner runners, a provider-interface implementation for a carefully controlled external AI service, stronger credential-replay test profiles and isolated public-target infrastructure. Before such integration, the project would require legal authorization, target allowlisting, strict egress controls, non-production credentials, scanner isolation, TLS and operational monitoring.")
para(doc,"GraphQL and WebSocket live testing could be added only as explicitly authorized adapters with bounded queries, fixed targets and independent approvals. The existing synthetic fixture parsers provide a foundation for future inventory but should not be described as live protocol testing.")
heading(doc,"10.3 Production Readiness Boundary",2)
para(doc,"The repository demonstrates a safe, verified local implementation. It should not be presented as a complete autonomous penetration-testing platform or as a production vulnerability-management service until future deployment and security controls are separately implemented and verified.")
page(doc)

# Conclusion
heading(doc,"Conclusion")
para(doc,"ReconTact Matrix is a database-backed, governance-oriented assessment platform that integrates target registration, scope policy, independent run approval, controlled execution, finding normalization, evidence management and reporting. Its modules operate around persistent PostgreSQL records and bounded adapters rather than unrestricted autonomous scanning.")
para(doc,"The project demonstrates that authorization and execution can be separated through pinned plans, independent approval, scope revalidation and worker allowlisting. These controls are the project's most important technical achievement. The frontend presents the workflow through React and TypeScript, while FastAPI, SQLAlchemy, Redis, Celery and Playwright implement the server-side processing and controlled runtime boundaries.")
para(doc,"The implemented scope has been verified through automated backend and frontend tests, lint and build checks and controlled runtime work. Remaining limitations, including external AI integration, live ZAP/Nuclei execution and public-target scanning, are clearly separated from implemented functionality. With future authorized runner isolation and independently verified production controls, the architecture can be extended without obscuring the existing safety boundaries.")
heading(doc,"Project Source References",2)
bullets(doc,["Original project proposal: `docs/ReconTact Matrix Project Proposal.docx`.","Completion and traceability reports in `docs/`.","Backend application: `backend/app/main.py`, `backend/app/api/v1/`, `backend/app/services/`, `backend/app/workers/`.","Database models: `backend/app/models/`.","Alembic migrations: `backend/alembic/versions/`.","Frontend: `frontend/src/`, including `frontend/src/App.tsx` and `frontend/src/features/`.","Deployment: `deploy/docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`.","Tests: `backend/tests/` and `frontend/src/test/`."])

# Save
doc.save(OUTPUT)
print(OUTPUT)
