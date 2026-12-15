"""Sanitized PDF, HTML, JSON, and Markdown report renderers."""

import html
import json
from typing import Protocol

from jinja2 import Environment, select_autoescape
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

from app.core.sanitization import sanitize_mapping, sanitize_string

TEMPLATE_VERSION = "phase5-v2"


class ReportDocument(dict[str, object]):
    pass


class ReportRenderer(Protocol):
    format: str

    def render(self, document: ReportDocument) -> bytes: ...


class JsonReportRenderer:
    format = "json"

    def render(self, document: ReportDocument) -> bytes:
        safe = sanitize_mapping(document, max_bytes=None)
        return (json.dumps(safe, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode(
            "utf-8"
        )


class MarkdownReportRenderer:
    format = "markdown"

    def render(self, document: ReportDocument) -> bytes:
        def esc(value: object) -> str:
            return sanitize_string(str(value), max_length=4000).replace("|", "\\|")

        safe = sanitize_mapping(document, max_bytes=None)
        assessment = safe.get("assessment", {})
        findings = safe.get("findings", [])
        if not isinstance(assessment, dict):
            assessment = {}
        lines = [
            f"# {esc(safe.get('title', 'Security Report'))}",
            "",
            f"Generated: `{esc(safe.get('generated_at', 'unknown'))}`",
            f"Template: `{esc(safe.get('template_version', 'unknown'))}`",
            "",
            "## Executive summary",
            "",
            esc(safe.get("executive_summary", "")),
            "",
            "## Assessment metadata",
            "",
            f"- Assessment: `{esc(assessment.get('name', 'unknown'))}`",
            f"- Status: `{esc(assessment.get('status', 'unknown'))}`",
            f"- Snapshot: `{esc(assessment.get('snapshot_id', 'unknown'))}`",
            "",
            "## Execution modes and provenance",
            "",
        ]
        execution = safe.get("execution", {})
        if isinstance(execution, dict):
            for mode, count in (execution.get("modes", {}) or {}).items():
                lines.append(f"- {esc(mode)}: {esc(count)} run(s)")
            for run in execution.get("runs", []):
                if isinstance(run, dict):
                    lines.append(
                        f"- Run #{esc(run.get('run_number', 'unknown'))}: "
                        f"{esc(run.get('execution_mode', 'unknown'))} / "
                        f"{esc(run.get('status', 'unknown'))} / "
                        f"provenance `{esc(run.get('provenance', 'not_executed'))}` / "
                        f"{esc(run.get('request_count', 0))} request(s)"
                    )
        lines.extend(
            [
                "",
                "## Methodology and limitations",
                "",
            ]
        )
        for item in safe.get("limitations", []):
            lines.append(f"- {esc(item)}")
        lines.extend(["", "## Findings", ""])
        for finding in findings:
            finding = finding if isinstance(finding, dict) else {}
            lines.append(f"### {esc(finding.get('title', 'Finding'))}")
            lines.append("")
            lines.append(
                f"- Origin: `{esc(finding.get('origin', 'unknown'))}`"
                f" | Severity: `{esc(finding.get('severity', 'unknown'))}`"
                f" | Status: `{esc(finding.get('status', 'unknown'))}`"
            )
            lines.append(f"- Execution mode: `{esc(finding.get('execution_mode', 'unknown'))}`")
            if finding.get("check_id"):
                lines.append(
                    f"- Check: `{esc(finding['check_id'])}` "
                    f"v{esc(finding.get('check_version', 'unknown'))} "
                    f"| Affected URL: `{esc(finding.get('affected_url', 'unknown'))}` "
                    f"| Observed: `{esc(finding.get('observed_at', 'unknown'))}`"
                )
            if finding.get("cvss_score") is not None:
                lines.append(
                    f"- CVSS v{esc(finding.get('cvss_version'))}: "
                    f"`{esc(finding['cvss_score'])}` ({esc(finding.get('cvss_severity'))})"
                )
            if finding.get("confidence"):
                lines.append(f"- Confidence: `{esc(finding['confidence'])}`")
            lines.append(f"- Remediation: {esc(finding['remediation_guidance'])}")
            lines.append("")
        return ("\n".join(lines)).encode("utf-8")


class HtmlReportRenderer:
    format = "html"

    def render(self, document: ReportDocument) -> bytes:
        safe = sanitize_mapping(document, max_bytes=None)
        execution = safe.get("execution", {})
        if not isinstance(execution, dict):
            execution = {}
        execution.setdefault("modes", {})
        execution.setdefault("runs", [])
        safe["execution"] = execution
        env = Environment(
            autoescape=select_autoescape(["html", "xml"]),
            enable_async=False,
        )
        template = env.from_string(
            """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>{{ title | e }}</title></head>
<body><h1>{{ title | e }}</h1>
<p>Generated: {{ generated_at | e }}</p><p>Template: {{ template_version | e }}</p>
<h2>Executive summary</h2><p>{{ executive_summary | e }}</p>
<h2>Assessment metadata</h2><dl>
<dt>Assessment</dt><dd>{{ assessment.name | e }}</dd>
<dt>Status</dt><dd>{{ assessment.status | e }}</dd>
<dt>Snapshot</dt><dd>{{ assessment.snapshot_id | e }}</dd></dl>
<h2>Execution modes and provenance</h2><ul>
{% for mode, count in execution.modes.items() %}
<li>{{ mode | e }}: {{ count | e }} run(s)</li>
{% endfor %}
{% for run in execution.runs %}
<li>Run #{{ run.run_number | e }}: {{ run.execution_mode | e }} /
{{ run.status | e }} / {{ run.provenance | e }} /
{{ run.request_count | e }} request(s)</li>
{% endfor %}
</ul>
<h2>Methodology and limitations</h2>
<ul>{% for item in limitations %}<li>{{ item | e }}</li>{% endfor %}</ul>
<h2>Findings</h2>{% for finding in findings %}
<section><h3>{{ finding.title | e }}</h3>
<p>Origin: {{ finding.origin | e }} |
Severity: {{ finding.severity | e }} |
Status: {{ finding.status | e }}</p>
<p>Execution mode: {{ finding.execution_mode | e }}</p>
{% if finding.check_id %}
<p>Check: {{ finding.check_id | e }} v{{ finding.check_version | e }} |
Affected URL: {{ finding.affected_url | e }} |
Observed: {{ finding.observed_at | e }}</p>
{% endif %}
{% if finding.get('cvss_score') is not none %}
<p>CVSS v{{ finding.cvss_version | e }}: {{ finding.cvss_score | e }} ({{ finding.cvss_severity | e }})</p>
{% endif %}
{% if finding.confidence %}
<p>Confidence: {{ finding.confidence | e }}</p>
{% endif %}
<p>Remediation: {{ finding.remediation_guidance | e }}</p>
</section>{% endfor %}</body></html>"""
        )
        return template.render(**safe).encode("utf-8")


class PdfReportRenderer:
    format = "pdf"

    def render(self, document: ReportDocument) -> bytes:
        from io import BytesIO

        safe = sanitize_mapping(document, max_bytes=None)
        execution = safe.get("execution", {})
        if not isinstance(execution, dict):
            execution = {}
        modes = execution.get("modes", {})
        runs = execution.get("runs", [])
        if not isinstance(modes, dict):
            modes = {}
        if not isinstance(runs, list):
            runs = []
        output = BytesIO()
        canvas = Canvas(output, pagesize=letter)
        y = 720

        def line(text: str, size: int = 10) -> None:
            nonlocal y
            escaped = html.escape(sanitize_string(str(text), max_length=3000))
            canvas.setFont("Helvetica", size)
            for start in range(0, len(escaped), 100):
                canvas.drawString(40, y, escaped[start:start + 100])
                y -= size + 6
                if y < 40:
                    canvas.showPage()
                    y = 720

        line(str(safe["title"]), 16)
        line(f"Generated: {safe['generated_at']}")
        line(f"Template: {safe['template_version']}")
        assessment = safe.get("assessment", {})
        if isinstance(assessment, dict):
            if assessment.get("id"):
                line(f"Assessment ID: {assessment['id']}")
            if assessment.get("snapshot_id"):
                line(f"Snapshot ID: {assessment['snapshot_id']}")
        line(str(safe["executive_summary"]))
        line("Execution modes and provenance")
        for mode, count in modes.items():
            line(f"{mode}: {count} run(s)")
        for run in runs:
            if not isinstance(run, dict):
                continue
            line(
                f"Run #{run['run_number']}: {run['execution_mode']} / {run['status']} / "
                f"{run['provenance']} / {run['request_count']} request(s)"
            )
        line("Methodology and limitations")
        for item in safe["limitations"]:
            line(f"- {item}")
        line("Findings")
        for finding in safe["findings"]:
            line(
                f"{finding['title']} | origin={finding['origin']} "
                f"| mode={finding.get('execution_mode', 'unknown')} "
                f"| severity={finding['severity']} | status={finding['status']}"
            )
            if finding.get("check_id"):
                line(
                    f"Check: {finding['check_id']} "
                    f"v{finding.get('check_version', 'unknown')} "
                    f"| affected={finding.get('affected_url', 'unknown')} "
                    f"| observed={finding.get('observed_at', 'unknown')}"
                )
            if finding.get("cvss_score") is not None:
                line(
                    f"CVSS {finding.get('cvss_version')}: "
                    f"{finding['cvss_score']} ({finding.get('cvss_severity')})"
                )
            if finding.get("confidence"):
                line(f"Confidence: {finding['confidence']}")
            line(f"Remediation: {finding['remediation_guidance']}")
        canvas.save()
        return output.getvalue()
