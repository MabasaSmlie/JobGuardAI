from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VERIFICATION_STEPS = (
    "Find the vacancy on the company’s official careers page.",
    "Contact the employer using a phone number or email you find independently.",
    "Confirm the job duties, pay and hiring process in writing before sharing sensitive information or sending money.",
)

NAVY = HexColor("#132536")
MUTED = HexColor("#465f72")
LINE = HexColor("#dce5e9")
RISK_COLOURS = {
    "Low": ("#def3e9", "#146449"),
    "Medium": ("#fff0dc", "#88450f"),
    "High": ("#ffe8ec", "#a22741"),
}
STYLES = {
    "title": ParagraphStyle("Report title", fontName="Helvetica-Bold", fontSize=25, leading=29, textColor=NAVY),
    "heading": ParagraphStyle("Heading", fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=NAVY),
    "body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=14, textColor=NAVY),
    "muted": ParagraphStyle("Supporting text", fontName="Helvetica", fontSize=9, leading=13, textColor=MUTED),
}


def report_page(canvas, document):
    width, height = A4
    margin = document.leftMargin
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 72, width, 72, stroke=0, fill=1)
    canvas.setFillColor(white)
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(margin, height - 34, "JobGuard AI")
    canvas.setFillColor(HexColor("#bce9ff"))
    canvas.setFont("Helvetica", 10)
    canvas.drawString(margin, height - 50, "Risk assessment report")
    canvas.setStrokeColor(LINE)
    canvas.line(margin, 42, width - margin, 42)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(margin, 28, "JobGuard AI  |  Verify the vacancy independently")
    canvas.drawRightString(width - margin, 28, f"Page {document.page}")


def build_risk_report(result, warning_signs):
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=46, rightMargin=46, topMargin=98, bottomMargin=56,
        title="JobGuard AI - Risk Assessment", author="JobGuard AI",
    )
    generated = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    title = escape(result["title"] or "Job advert assessment")
    company = escape(result["company"] or "Company not supplied")
    risk = result["risk"]
    background, foreground = map(HexColor, RISK_COLOURS[risk])
    score_style = ParagraphStyle(
        "Risk score", fontName="Helvetica-Bold", fontSize=21, leading=26, textColor=foreground,
    )
    summary = Table(
        [[Paragraph(f"{risk} risk", score_style), Paragraph(f"{result['score']:.1%}", score_style)],
         [Paragraph("Risk band", STYLES["muted"]), Paragraph("Model-estimated fraud probability", STYLES["muted"])]],
        colWidths=[document.width / 2] * 2,
    )
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 13),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
    ]))
    story = [
        Paragraph(title, STYLES["title"]),
        Spacer(1, 6),
        Paragraph(f"{company} &nbsp;|&nbsp; Generated {generated}", STYLES["muted"]),
        Spacer(1, 16),
        summary,
        Spacer(1, 8),
        Paragraph(
            "The model estimate is uncalibrated. Verify the vacancy independently before applying.",
            STYLES["muted"],
        ),
        Spacer(1, 17),
        Paragraph("Rule-based warning signs", STYLES["heading"]),
        Paragraph("These checks run separately from the model.", STYLES["muted"]),
        Spacer(1, 7),
    ]
    if warning_signs:
        for item in warning_signs:
            story.extend([
                Paragraph(f"<b>{escape(item['title'])}</b> &mdash; {escape(item['advice'])}", STYLES["body"]),
                Spacer(1, 5),
            ])
    else:
        story.append(Paragraph("No listed warning patterns were found.", STYLES["body"]))

    story.extend([Spacer(1, 12), Paragraph("Verify before applying", STYLES["heading"]), Spacer(1, 5)])
    for index, step in enumerate(VERIFICATION_STEPS, start=1):
        story.extend([Paragraph(f"<b>{index}.</b> {escape(step)}", STYLES["body"]), Spacer(1, 5)])
    document.build(story, onFirstPage=report_page, onLaterPages=report_page)
    output.seek(0)
    return output
