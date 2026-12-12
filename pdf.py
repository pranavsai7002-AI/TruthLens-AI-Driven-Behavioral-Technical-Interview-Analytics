"""
TruthLens PDF Report Engine
===========================

Generates professional PDF behavioral & technical interview reports in memory
(BytesIO) so they can be uploaded directly to Supabase Storage without relying
on Render's ephemeral local filesystem.
"""

from datetime import datetime
import io
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_report_pdf_bytes(
    stress: float,
    confidence: float,
    truth: float,
    emotion_distribution: Optional[Dict[str, float]] = None,
    name: str = "Candidate",
    interviewer_name: str = "Interviewer",
    position: str = "Software Engineer",
    code: str = "N/A",
    duration: int = 0,
    total_frames: int = 0,
    dominant_emotion: str = "neutral",
    consistency_score: float = 0.0,
    technical_score: Optional[float] = None,
    communication_score: Optional[float] = None,
    final_feedback: str = "",
    emotion_history: Optional[List[Dict[str, Any]]] = None,
    questions: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """
    Renders a TruthLens PDF report into bytes in memory.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
    )

    styles = getSampleStyleSheet()
    subtitle_style = ParagraphStyle(
        "TruthLensSubtitle",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
    )
    disclaimer_style = ParagraphStyle(
        "TruthLensDisclaimer",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#334155"),
        backColor=colors.HexColor("#f1f5f9"),
        borderPadding=8,
    )

    content: List[Any] = []

    # Header
    content.append(Paragraph("TRUTHLENS — Behavioral & Technical Interview Report", styles["Title"]))
    content.append(Paragraph("CNN-BiLSTM + Squeeze-Excitation + Temporal Attention Analytics", subtitle_style))
    content.append(Spacer(1, 14))

    # Session Metadata Table
    mins, secs = divmod(max(0, int(duration or 0)), 60)
    meta_rows = [
        ["Candidate", str(name or "Candidate"), "Session Code", str(code or "N/A")],
        ["Interviewer", str(interviewer_name or "Interviewer"), "Position", str(position or "N/A")],
        ["Generated", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"), "Duration", f"{mins}m {secs}s"],
        ["Dominant Expression", str(dominant_emotion or "neutral").capitalize(), "Frames Analyzed", str(total_frames)],
    ]
    meta_table = Table(meta_rows, colWidths=[100, 175, 100, 155])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#0f172a")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#38bdf8")),
                ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#38bdf8")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#f8fafc")),
                ("BACKGROUND", (3, 0), (3, -1), colors.HexColor("#f8fafc")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    content.append(meta_table)
    content.append(Spacer(1, 16))

    # Summary Metrics Table
    content.append(Paragraph("<b>Behavioral & Interview Metrics Summary</b>", styles["Heading2"]))
    content.append(Spacer(1, 6))

    truth_pct = int(round(max(0.0, min(1.0, float(truth or 0))) * 100))
    conf_pct = int(round(max(0.0, min(1.0, float(confidence or 0))) * 100))
    stress_pct = int(round(max(0.0, min(1.0, float(stress or 0))) * 100))
    cons_pct = int(round(max(0.0, min(1.0, float(consistency_score or 0))) * 100))

    summary_rows = [
        ["Metric", "Value", "Interpretation"],
        [
            "Behavioral Stability Index (TruthScore)",
            f"{truth_pct}%",
            "High composure" if truth_pct >= 65 else "Moderate composure" if truth_pct >= 35 else "Elevated facial tension",
        ],
        [
            "Expression Confidence Level",
            f"{conf_pct}%",
            "Strong engaged expression" if conf_pct >= 65 else "Moderate engagement" if conf_pct >= 40 else "Low / guarded expression",
        ],
        [
            "Estimated Stress Indicator",
            f"{stress_pct}%",
            "Low tension" if stress_pct <= 30 else "Moderate tension" if stress_pct <= 60 else "Elevated tension",
        ],
        [
            "Temporal Consistency",
            f"{cons_pct}%",
            "Consistent baseline" if cons_pct >= 65 else "Variable affect",
        ],
    ]
    if technical_score is not None:
        summary_rows.append(["Technical Evaluation Score", f"{float(technical_score):.1f} / 100", "Interviewer assessment"])
    if communication_score is not None:
        summary_rows.append(["Communication Score", f"{float(communication_score):.1f} / 100", "Interviewer assessment"])

    summary_table = Table(summary_rows, colWidths=[210, 90, 230])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    content.append(summary_table)
    content.append(Spacer(1, 16))

    # Emotion Distribution
    if emotion_distribution:
        content.append(Paragraph("<b>7-Class Facial Expression Distribution</b>", styles["Heading2"]))
        content.append(Spacer(1, 6))
        total_val = sum(float(v) for v in emotion_distribution.values()) or 1.0
        dist_rows = [["Emotion Class", "Share / Count", "Percentage"]]
        for emo, val in sorted(emotion_distribution.items(), key=lambda kv: kv[1], reverse=True):
            pct = (float(val) / total_val) * 100.0 if total_val > 1.01 else float(val) * 100.0
            dist_rows.append([str(emo).capitalize(), f"{val:.3f}" if isinstance(val, float) and val <= 1.0 else str(int(val)), f"{pct:.1f}%"])
        dist_table = Table(dist_rows, colWidths=[180, 175, 175])
        dist_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        content.append(dist_table)
        content.append(Spacer(1, 16))

    # Questions & Candidate Notes
    if questions:
        content.append(Paragraph("<b>Interview Questions & Responses</b>", styles["Heading2"]))
        content.append(Spacer(1, 6))
        q_rows = [["#", "Type", "Question", "Answer / Notes"]]
        for idx, q in enumerate(questions[:20], start=1):
            q_text = Paragraph(str(q.get("question", "")), styles["Normal"])
            a_text = Paragraph(str(q.get("candidate_answer") or q.get("candidateAnswer") or "—"), styles["Normal"])
            q_type = str(q.get("question_type") or q.get("questionType") or "behavioral").capitalize()
            q_rows.append([str(idx), q_type, q_text, a_text])
        q_table = Table(q_rows, colWidths=[25, 75, 215, 215])
        q_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        content.append(q_table)
        content.append(Spacer(1, 16))

    # Timeline sample
    if emotion_history:
        content.append(Paragraph(f"<b>Emotion Timeline Sample (Latest {min(len(emotion_history), 25)} Intervals)</b>", styles["Heading2"]))
        content.append(Spacer(1, 6))
        t_rows = [["Time", "Emotion", "Behavioral Index", "Confidence", "Stress"]]
        for entry in emotion_history[-25:]:
            t_rows.append([
                str(entry.get("label", "")),
                str(entry.get("emotion", "neutral")).upper(),
                f"{entry.get('truth', 0)}%",
                f"{entry.get('confidence', 0)}%",
                f"{entry.get('stress', 0)}%",
            ])
        t_table = Table(t_rows, colWidths=[90, 110, 110, 110, 110])
        t_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        content.append(t_table)
        content.append(Spacer(1, 16))

    # Assessment & Ethical Disclaimer
    content.append(Paragraph("<b>Interviewer Summary & Assessment</b>", styles["Heading2"]))
    content.append(Spacer(1, 6))
    if final_feedback:
        content.append(Paragraph(str(final_feedback), styles["Normal"]))
        content.append(Spacer(1, 8))
    else:
        if truth_pct >= 65:
            auto_summary = "Candidate demonstrated steady composure and positive facial-expression engagement throughout the analyzed frames."
        elif truth_pct >= 35:
            auto_summary = "Candidate displayed moderate facial composure with occasional expressions associated with cognitive load or tension."
        else:
            auto_summary = "Candidate displayed frequent facial-expression indicators associated with stress or uncertainty during the analyzed interval."
        content.append(Paragraph(auto_summary, styles["Normal"]))
        content.append(Spacer(1, 12))

    content.append(
        Paragraph(
            "<b>Ethical & Technical Notice:</b> TruthLens emotion outputs represent estimated facial-expression "
            "classifications produced by a CNN-BiLSTM with Squeeze-Excitation and Temporal Attention network. "
            "They are advisory engagement/composure metrics only and must not be interpreted as proof of honesty, "
            "deception, or psychological state.",
            disclaimer_style,
        )
    )

    doc.build(content)
    return buffer.getvalue()


def create_pdf(
    stress,
    confidence,
    truth,
    emotion_distribution=None,
    name="Candidate",
    code="N/A",
    output_path="report.pdf",
):
    """Backwards-compatible helper that writes PDF bytes to a path if requested."""
    pdf_bytes = generate_report_pdf_bytes(
        stress=stress,
        confidence=confidence,
        truth=truth,
        emotion_distribution=emotion_distribution,
        name=name,
        code=code,
    )
    if output_path:
        with open(output_path, "wb") as f:
            f.write(pdf_bytes)
    return pdf_bytes
