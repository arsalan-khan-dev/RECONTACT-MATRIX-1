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


def test_all_renderers_include_cvss_score_and_confidence(monkeypatch) -> None:
    doc = _document()

    json_out = JsonReportRenderer().render(doc).decode("utf-8")
    assert '"cvss_score": 5.0' in json_out
    assert '"confidence": "tentative"' in json_out

    md_out = MarkdownReportRenderer().render(doc).decode("utf-8")
    assert "CVSS v3.1: `5.0` (medium)" in md_out
    assert "Confidence: `tentative`" in md_out

    html_out = HtmlReportRenderer().render(doc).decode("utf-8")
    assert "CVSS v3.1: 5.0 (medium)" in html_out
    assert "Confidence: tentative" in html_out

    drawn_lines: list[str] = []
    from reportlab.pdfgen.canvas import Canvas

    orig_draw_string = Canvas.drawString

    def capture_draw_string(self, x: float, y: float, text: str, *args, **kwargs) -> None:
        drawn_lines.append(text)
        orig_draw_string(self, x, y, text, *args, **kwargs)

    monkeypatch.setattr(Canvas, "drawString", capture_draw_string)
    pdf_out = PdfReportRenderer().render(doc)
    assert pdf_out.startswith(b"%PDF")
    assert any("CVSS 3.1: 5.0 (medium)" in line for line in drawn_lines)
    assert any("Confidence: tentative" in line for line in drawn_lines)
