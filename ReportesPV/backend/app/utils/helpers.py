"""
Core utilities for MCP Chat Backend
"""
import json
import re
import ast
from typing import Any, Dict, Optional, Tuple, List
from datetime import datetime
from config import settings


def safe_json_loads(s: str) -> Any:
    """Safely parse JSON string with fallback to ast.literal_eval"""
    if not isinstance(s, str):
        raise ValueError("safe_json_loads expects a string")
    
    s2 = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE).strip()
    
    try:
        return json.loads(s2)
    except Exception:
        try:
            return ast.literal_eval(s2)
        except Exception as exc:
            raise ValueError(f"No se pudo parsear JSON: {exc}\nPreview: {s2[:400]}")


def make_json_response(obj: Any, status_code: int = 200) -> Dict[str, Any]:
    """Create JSON response with ObjectId handling"""
    from fastapi.responses import JSONResponse
    from fastapi.encoders import jsonable_encoder
    from bson import ObjectId
    
    return JSONResponse(
        content=jsonable_encoder(obj, custom_encoder={ObjectId: str}),
        status_code=status_code
    )


def parse_month_year(text: str) -> Tuple[Optional[int], Optional[int]]:
    """Parse month and year from text"""
    months = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
        "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
    }
    
    text_low = (text or "").lower()
    month = None
    year = None
    
    # Parse month
    for name, num in months.items():
        if re.search(r"\b" + re.escape(name) + r"\b", text_low):
            month = num
            break
    
    # Parse year
    ym = re.search(r"\b(20\d{2})\b", text_low)
    if ym:
        year = int(ym.group(1))
    
    # Handle relative dates
    if ("este mes" in text_low or "mes actual" in text_low) and month is None:
        month = datetime.utcnow().month
    
    if ("este año" in text_low or "año actual" in text_low or "this year" in text_low) and year is None:
        year = datetime.utcnow().year
    
    return month, year


def is_generate_pdf_command(text: str) -> bool:
    """Check if text is a PDF generation command"""
    if not text:
        return False
    
    t = text.lower().strip()
    return any(t.startswith(x) for x in (
        "genera pdf", "genera reporte", "exporta pdf", "exporta reporte",
        "generar pdf", "generar reporte", "exportar pdf", "exportar reporte"
    ))


def format_llm_readable(text: str, max_line_length: int = 120) -> str:
    """Format LLM text for better readability"""
    if not text:
        return ""
    
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    formatted = []

    for para in paragraphs:
        if para.startswith(("•", "-", "*")):
            lines = [l.strip() for l in re.split(r"\n|;|,", para) if l.strip()]
            for l in lines:
                bullet = "•" if not l.startswith("•") else ""
                formatted.append(f"{bullet} {l}".strip())
        else:
            if len(para) > max_line_length:
                words = para.split()
                line = ""
                for w in words:
                    if len(line) + len(w) + 1 > max_line_length:
                        formatted.append(line)
                        line = w
                    else:
                        line = f"{line} {w}".strip()
                if line:
                    formatted.append(line)
            else:
                formatted.append(para)
        formatted.append("")
    
    return "\n".join(formatted).strip()


def normalize_text(s: str) -> str:
    """Normalize text for PDF generation"""
    if not isinstance(s, str):
        return str(s)
    return s.replace("*", "").strip()


def paragraphs_from_text(text: str) -> List[str]:
    """Extract paragraphs from text"""
    if not text:
        return []
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def format_top_results(top_results: List[Dict[str, Any]], max_items: int = 30) -> List[str]:
    """Format top results for PDF generation"""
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


def log_verbose(message: str) -> None:
    """Log message if verbose mode is enabled"""
    if settings.verbose:
        print(f"VERBOSE: {message}")


def get_current_timestamp() -> str:
    """Get current timestamp in ISO format"""
    return datetime.utcnow().isoformat()


def get_current_datetime_formatted() -> str:
    """Get current datetime in human-readable format"""
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")