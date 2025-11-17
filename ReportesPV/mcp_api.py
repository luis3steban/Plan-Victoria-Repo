#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Enhanced MCP Chat API - FastAPI wrapper that uses EXACT same logic as CLI agent
Features:
- Uses the exact same conversational_format function as CLI
- Uses the exact same build_mcp_payload_local function as CLI
- Uses the exact same decide_and_execute function as CLI
- No extra processing that could break the response formatting
- Simple and reliable API that mirrors CLI behavior
"""

import os
import traceback
import json
from datetime import datetime
from typing import Optional, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from bson import ObjectId

# Import EXACT same functions as CLI agent
from mcp_chat import (
    conversational_format,
    build_mcp_payload_local,
    decide_and_execute,
    refine_executive_summary_llm
)

# API state for PDF generation (separate from CLI state)
api_last_raw = None
api_last_conversational = None
api_last_query_text = None

# Ensure PDF directory exists
PDF_DIR = os.path.join(os.getcwd(), "reports")
os.makedirs(PDF_DIR, exist_ok=True)

app = FastAPI(
    title="MCP Chat API (CLI-Compatible)",
    description="API that uses exact same logic as CLI agent for consistent responses",
    version="2.0.0"
)

# CORS configuration for frontend compatibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve generated PDFs
app.mount("/reports", StaticFiles(directory=PDF_DIR), name="reports")

# Request models
class ChatRequest(BaseModel):
    message: str
    show_raw: Optional[bool] = False
    use_llm: Optional[bool] = False

class PDFRequest(BaseModel):
    filename: Optional[str] = None

# JSON helper to safely encode ObjectId
def make_json_response(obj: Any, status_code: int = 200):
    return JSONResponse(
        content=jsonable_encoder(obj, custom_encoder={ObjectId: str}),
        status_code=status_code
    )

# PDF command detection (EXACT same as CLI)
def is_generate_pdf_command(text: str) -> bool:
    if not text:
        return False
    t = text.lower().strip()
    return any(t.startswith(x) for x in (
        "genera pdf", "genera reporte", "exporta pdf", "exporta reporte",
        "generar pdf", "generar reporte", "exportar pdf", "exportar reporte"
    ))


# -----------------------
# /chat endpoint - EXACT SAME LOGIC AS CLI
# -----------------------
@app.post("/chat")
async def chat_endpoint(req: ChatRequest):
    global api_last_raw, api_last_conversational, api_last_query_text
    
    msg = (req.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Input vacío")

    # Handle PDF generation commands (EXACT same logic as CLI)
    if is_generate_pdf_command(msg):
        if api_last_raw is None or api_last_conversational is None:
            conv_text = "No hay un resultado previo para generar el PDF. Ejecuta una consulta primero."
            resp = {"conversational_agent": conv_text}
            if req.show_raw:
                resp["raw"] = {"note": "no previous data"}
            return make_json_response(resp, status_code=200)

        # Prepare executive summary (EXACT same logic as CLI)
        try:
            exec_summary = refine_executive_summary_llm(api_last_conversational, api_last_query_text or "(consulta anterior)")
        except Exception:
            exec_summary = api_last_conversational

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"reporte_{ts}.pdf"

        # Import pdf_report dynamically (same as CLI)
        try:
            import pdf_report
        except ImportError:
            return make_json_response({"conversational_agent": "Error: pdf_report no está disponible en el servidor."}, status_code=500)

        try:
            pdf_path = pdf_report.generate_pdf_from_data(
                query_text=api_last_query_text or "(consulta anterior)",
                executive_summary=exec_summary,
                conversational_text=api_last_conversational,
                raw_response=api_last_raw,
                filename=filename,
                include_raw=False,
                bullet_char="•",
                out_dir=PDF_DIR
            )
            public_path = f"/reports/{os.path.basename(pdf_path)}"
            resp = {"conversational_agent": f"PDF generado: {public_path}", "file_path": public_path}
            if req.show_raw:
                resp["raw"] = {"pdf_internal_path": pdf_path}
            return make_json_response(resp)
        except Exception as e:
            traceback.print_exc()
            return make_json_response({"conversational_agent": f"Error generando PDF: {e}"}, status_code=500)

    # --- Normal flow: EXACT same logic as CLI agent
    try:
        raw_resp = decide_and_execute(msg)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error al ejecutar la consulta: {e}")

    # Produce conversational output using EXACT same function as CLI
    try:
        conv_agent_text = conversational_format(raw_resp, msg)
    except Exception:
        # fallback: stringify raw_resp in readable JSON (same as CLI fallback)
        conv_agent_text = jsonable_encoder(raw_resp, custom_encoder={ObjectId: str})
        conv_agent_text = str(conv_agent_text)

    # Update API state for PDF generation
    api_last_raw = raw_resp
    api_last_conversational = conv_agent_text
    api_last_query_text = msg

    # Build response: return ONLY the conversational text (EXACT same as CLI output)
    response = {
        "conversational_agent": conv_agent_text
    }

    # Only include raw data if explicitly requested (same as CLI's optional raw output)
    if getattr(req, "show_raw", False):
        response["raw"] = raw_resp

    return make_json_response(response)

# -----------------------
# /generate_pdf endpoint (explicit)
# -----------------------
@app.post("/generate_pdf")
async def generate_pdf_endpoint(req: Optional[PDFRequest] = None):
    global api_last_raw, api_last_conversational, api_last_query_text
    
    # Handle case where no body is sent (frontend compatibility)
    if req is None:
        req = PDFRequest()
    
    # Check if we have previous results to generate PDF from
    if api_last_raw is None or api_last_conversational is None:
        # Return a 200 with a message instead of 400 error for better UX
        return make_json_response({
            "message": "No hay resultados previos para generar PDF. Ejecuta una consulta primero.",
            "error": "no_previous_data"
        }, status_code=200)

    try:
        exec_summary = refine_executive_summary_llm(api_last_conversational, api_last_query_text or "(consulta anterior)")
    except Exception:
        exec_summary = api_last_conversational

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = req.filename or f"reporte_{ts}.pdf"

    # Import pdf_report dynamically (same as CLI)
    try:
        import pdf_report
    except ImportError:
        raise HTTPException(status_code=500, detail="pdf_report no disponible en el servidor.")

    try:
        pdf_path = pdf_report.generate_pdf_from_data(
            query_text=api_last_query_text or "(consulta anterior)",
            executive_summary=exec_summary,
            conversational_text=api_last_conversational,
            raw_response=api_last_raw,
            filename=filename,
            include_raw=False,
            bullet_char="•",
            out_dir=PDF_DIR
        )
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error generando PDF: {e}")

    public_path = f"/reports/{os.path.basename(pdf_path)}"

    # Best-effort email / drive upload (non-blocking) - same as CLI
    try:
        # Import email/drive helpers dynamically (same as CLI)
        try:
            from pdf_send_drive import send_email_smtp, upload_file_to_drive
        except ImportError:
            send_email_smtp = None
            upload_file_to_drive = None

        # Email (same as CLI)
        if send_email_smtp:
            try:
                send_email_smtp(
                    smtp_server="smtp.gmail.com",
                    smtp_port=587,
                    smtp_user=os.environ.get("SMTP_USER", ""),
                    smtp_password=os.environ.get("SMTP_PASSWORD", ""),
                    sender=os.environ.get("SMTP_USER", ""),
                    recipient=os.environ.get("RECIPIENT_EMAIL", ""),
                    subject=f"Reporte: {api_last_query_text or 'consulta'}",
                    body_text="Adjunto encontrarás el reporte solicitado. Saludos.",
                    attachment_path=pdf_path
                )
            except Exception:
                pass  # Silent fail like CLI

        # Drive upload (same as CLI)
        if upload_file_to_drive:
            try:
                upload_file_to_drive(
                    os.environ.get("SERVICE_ACCOUNT_FILE", ""),
                    pdf_path,
                    os.environ.get("DRIVE_FOLDER_ID", "")
                )
            except Exception:
                pass  # Silent fail like CLI
    except Exception:
        pass  # Silent fail like CLI

    return make_json_response({"message": "PDF generado", "file_path": public_path})

@app.get("/")
async def root():
    return {"message": "MCP Chat API (CLI-Compatible) corriendo correctamente"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
