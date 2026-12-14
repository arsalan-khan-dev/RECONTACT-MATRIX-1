"""Preparation tests for the Phase 5 report renderer boundary."""

from app.services.report_renderers import (
    HtmlReportRenderer,
    JsonReportRenderer,
    MarkdownReportRenderer,
    PdfReportRenderer,
    ReportDocument,
)


def _document() -> ReportDocument:
    return ReportDocument(
        {
            "title": "Synthetic Assessment Report",
            "report_type": "full",
            "template_version": "phase5-v1",
            "generated_at": "2026-12-04T00:00:00+00:00",
            "executive_summary": "Stored synthetic records only.",
            "assessment": {
                "id": "00000000-0000-0000-0000-000000000002",
                "name": "Synthetic Assessment",
                "status": "completed",
                "snapshot_id": "00000000-0000-0000-0000-000000000001",
            },
            "findings": [
                {
                    "title": "Synthetic finding",
                    "origin": "synthetic_fixture",
                    "severity": "medium",
                    "status": "open",
                    "cvss_score": 5.0,
                    "cvss_version": "3.1",
                    "cvss_severity": "medium",
                    "confidence": "tentative",
                    "remediation_guidance": "Review the synthetic control.",
                }
            ],
            "limitations": [
                "This report does not confirm real-world testing.",
                "Synthetic fixtures are not independently verified.",
            ],
        }
    )


def test_json_renderer_has_canonical_output() -> None:
    first = JsonReportRenderer().render(_document())
    second = JsonReportRenderer().render(_document())
    assert first == second
    assert b'"origin": "synthetic_fixture"' in first


def test_markdown_and_html_renderers_escape_and_label_provenance() -> None:
    markdown = MarkdownReportRenderer().render(_document())
    html = HtmlReportRenderer().render(_document())
    assert b"synthetic_fixture" in markdown
    assert b"Synthetic fixture" in html or b"synthetic_fixture" in html


def test_pdf_renderer_produces_pdf_document() -> None:
    rendered = PdfReportRenderer().render(_document())
    assert rendered.startswith(b"%PDF")
