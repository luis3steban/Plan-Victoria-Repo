#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pdf_report.py - Generador de PDF mejorado.
- Acepta executive_summary y top_results (lista).
- Omite conversación completa por defecto.
"""
import os
from datetime import datetime
import json
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import mm

def _normalize_text(s):
    if not isinstance(s, str):
        return str(s)
    return s.replace("*", "").strip()

def _paragraphs_from_text(text: str):
    if not text:
        return []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines

def _format_top_results(top_results, max_items=30):
    if not top_results:
        return []
    lines = []
    for i, r in enumerate(top_results[:max_items], start=1):
        name = r.get("name") or "—"
        score = r.get("score")
        date = r.get("date")
        line = f"{i}. {name}"
        extras = []
        if score is not None:
            extras.append(f"score: {score}")
        if date:
            extras.append(f"fecha: {date}")
        if extras:
            line += " — " + " | ".join(extras)
        lines.append(line)
    return lines

def generate_pdf_from_data(query_text: str,
                           executive_summary: str,
                           conversational_text: str,
                           raw_response: object,
                           filename: str = None,
                           include_raw: bool = False,
                           bullet_char: str = "•",
                           out_dir: str = "reports",
                           top_results: list = None) -> str:
    os.makedirs(out_dir, exist_ok=True)
    if not filename:
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"reporte_{timestamp}.pdf"
    path = os.path.join(out_dir, filename)

    doc = SimpleDocTemplate(path, pagesize=A4, rightMargin=22*mm, leftMargin=22*mm, topMargin=18*mm, bottomMargin=18*mm)
    styles = getSampleStyleSheet()
    story = []

    title_style = styles['Title']
    title_style.fontSize = 18
    h2 = ParagraphStyle(name='H2', parent=styles['Heading2'], fontSize=12, spaceAfter=6, leading=14)
    normal = styles['BodyText']
    normal.fontSize = 10
    normal.leading = 12
    small = ParagraphStyle(name='Small', parent=styles['BodyText'], fontSize=9, leading=11)

    # Title & metadata
    story.append(Paragraph("Reporte ejecutivo", title_style))
    story.append(Spacer(1, 6))
    meta = f"Generado: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}"
    story.append(Paragraph(meta, small))
    story.append(Spacer(1, 8))

    # Query
    story.append(Paragraph("Consulta", h2))
    story.append(Paragraph(_normalize_text(query_text), normal))
    story.append(Spacer(1, 8))

    # Executive summary
    story.append(Paragraph("Resumen ejecutivo", h2))
    exec_text = executive_summary or conversational_text or ""
    for para in _paragraphs_from_text(exec_text):
        if para.startswith("•") or para.startswith("- "):
            p = para.replace("- ", f"{bullet_char} ", 1)
            story.append(Paragraph(p, normal))
        else:
            story.append(Paragraph(para, normal))
        story.append(Spacer(1, 4))
    story.append(Spacer(1, 10))

    # Top results
    if top_results:
        story.append(Paragraph("Resultados destacados", h2))
        for line in _format_top_results(top_results, max_items=50):
            story.append(Paragraph(line, small))
            story.append(Spacer(1, 3))
        story.append(Spacer(1, 8))

    # Optional: condensed technical extract (if conversational_text provided)
    if conversational_text:
        story.append(Paragraph("Resumen técnico (extracto)", h2))
        conv_excerpt = "\n".join(_paragraphs_from_text("\n".join(_paragraphs_from_text(conversational_text))[:1200]))
        for para in _paragraphs_from_text(conv_excerpt):
            story.append(Paragraph(para, small))
            story.append(Spacer(1, 3))
        story.append(Spacer(1, 8))

    # Optional raw snippet
    if include_raw:
        try:
            raw_snip = json.dumps(raw_response, default=str, ensure_ascii=False)[:2000]
            story.append(Spacer(1, 8))
            story.append(Paragraph("Datos (extracto)", h2))
            story.append(Paragraph(raw_snip.replace("\n", "<br/>"), small))
            story.append(Spacer(1, 6))
        except Exception:
            pass

    story.append(Spacer(1, 14))
    story.append(Paragraph("Generado por ReportesPV", small))

    doc.build(story)
    return path
