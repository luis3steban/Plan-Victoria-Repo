"""
PDF generation service
"""
import os
import json
from datetime import datetime
from typing import Optional, List, Dict, Any

# Try to import reportlab
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.units import mm
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

from config import settings
from app.utils.helpers import (
    normalize_text,
    paragraphs_from_text,
    format_top_results,
    get_current_datetime_formatted,
    log_verbose
)


class PDFService:
    """Service for generating PDF reports"""
    
    def __init__(self):
        self.pdf_dir = settings.pdf_dir
        self._ensure_pdf_dir()
    
    def _ensure_pdf_dir(self) -> None:
        """Ensure PDF directory exists"""
        os.makedirs(self.pdf_dir, exist_ok=True)
    
    def is_available(self) -> bool:
        """Check if PDF generation is available"""
        return REPORTLAB_AVAILABLE
    
    def generate_pdf_from_data(
        self,
        query_text: str,
        executive_summary: str,
        conversational_text: str,
        raw_response: Any,
        filename: Optional[str] = None,
        include_raw: bool = False,
        bullet_char: str = "•",
        out_dir: Optional[str] = None,
        top_results: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Generate PDF from data"""
        if not self.is_available():
            raise RuntimeError("PDF generation not available. Install reportlab.")
        
        out_dir = out_dir or self.pdf_dir
        os.makedirs(out_dir, exist_ok=True)
        
        if not filename:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"reporte_{timestamp}.pdf"
        
        path = os.path.join(out_dir, filename)
        
        try:
            doc = SimpleDocTemplate(
                path,
                pagesize=A4,
                rightMargin=22*mm,
                leftMargin=22*mm,
                topMargin=18*mm,
                bottomMargin=18*mm
            )
            
            styles = getSampleStyleSheet()
            story = []
            
            # Styles
            title_style = styles['Title']
            title_style.fontSize = 18
            
            h2 = ParagraphStyle(
                name='H2',
                parent=styles['Heading2'],
                fontSize=12,
                spaceAfter=6,
                leading=14
            )
            
            normal = styles['BodyText']
            normal.fontSize = 10
            normal.leading = 12
            
            small = ParagraphStyle(
                name='Small',
                parent=styles['BodyText'],
                fontSize=9,
                leading=11
            )
            
            # Title & metadata
            story.append(Paragraph("Reporte ejecutivo", title_style))
            story.append(Spacer(1, 6))
            
            meta = f"Generado: {get_current_datetime_formatted()}"
            story.append(Paragraph(meta, small))
            story.append(Spacer(1, 8))
            
            # Query
            story.append(Paragraph("Consulta", h2))
            story.append(Paragraph(normalize_text(query_text), normal))
            story.append(Spacer(1, 8))
            
            # Executive summary
            story.append(Paragraph("Resumen ejecutivo", h2))
            exec_text = executive_summary or conversational_text or ""
            
            for para in paragraphs_from_text(exec_text):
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
                for line in format_top_results(top_results, max_items=50):
                    story.append(Paragraph(line, small))
                    story.append(Spacer(1, 3))
                story.append(Spacer(1, 8))
            
            # Technical extract
            if conversational_text:
                story.append(Paragraph("Resumen técnico (extracto)", h2))
                conv_excerpt = "\n".join(
                    paragraphs_from_text(
                        "\n".join(paragraphs_from_text(conversational_text))[:1200]
                    )
                )
                
                for para in paragraphs_from_text(conv_excerpt):
                    story.append(Paragraph(para, small))
                    story.append(Spacer(1, 3))
                
                story.append(Spacer(1, 8))
            
            # Raw snippet (optional)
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
            
            log_verbose(f"PDF generated successfully: {path}")
            return path
            
        except Exception as e:
            log_verbose(f"PDF generation failed: {e}")
            raise


# Global PDF service instance
pdf_service = PDFService()