"""
Main API application
"""
import os
import traceback
from datetime import datetime
from typing import Optional, Any

from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from config import settings
from app.models import ChatRequest, PDFRequest, ChatResponse, PDFResponse, HealthResponse
from app.core import query_processor, response_formatter
from app.services import pdf_service, notification_service, neo4j_service
from app.utils import make_json_response, is_generate_pdf_command, get_current_datetime_formatted

# API state for PDF generation (separate from CLI state)
api_last_raw = None
api_last_conversational = None
api_last_query_text = None

# Ensure PDF directory exists
os.makedirs(settings.pdf_dir, exist_ok=True)

# Create FastAPI app
app = FastAPI(
    title=settings.api_title,
    description=settings.api_description,
    version=settings.api_version
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)

# Serve generated PDFs
app.mount("/reports", StaticFiles(directory=settings.pdf_dir), name="reports")


@app.get("/", response_model=HealthResponse)
async def root():
    """Root endpoint"""
    return HealthResponse(
        status="healthy",
        timestamp=get_current_datetime_formatted(),
        version=settings.api_version,
        dependencies={
            "mcp": settings.mcp_url,
            "mongo": settings.mongo_uri,
            # "neo4j": settings.neo4j_uri,
            "llm": "available" if settings.openai_api_key else "not_configured",
            "pdf": "available" if pdf_service.is_available() else "not_available",
            "email": "configured" if notification_service.is_email_configured() else "not_configured",
            "drive": "configured" if notification_service.is_drive_configured() else "not_configured"
        }
    )


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        timestamp=get_current_datetime_formatted(),
        version=settings.api_version,
        dependencies={
            "mcp": settings.mcp_url,
            "mongo": settings.mongo_uri,
            # "neo4j": settings.neo4j_uri,
            "llm": "available" if settings.openai_api_key else "not_configured",
            "pdf": "available" if pdf_service.is_available() else "not_available",
            "email": "configured" if notification_service.is_email_configured() else "not_configured",
            "drive": "configured" if notification_service.is_drive_configured() else "not_configured"
        }
    )


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    """Main chat endpoint - EXACT SAME LOGIC AS CLI"""
    global api_last_raw, api_last_conversational, api_last_query_text
    
    msg = (req.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Input vacío")
    
    # Handle PDF generation commands (EXACT same logic as CLI)
    if is_generate_pdf_command(msg):
        return await _handle_pdf_generation_command(req, msg)
    
    # --- Normal flow: EXACT same logic as CLI agent
    try:
        raw_resp = query_processor.decide_and_execute(msg)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error al ejecutar la consulta: {e}")
    
    # Produce conversational output using EXACT same function as CLI
    try:
        conv_agent_text = response_formatter.conversational_format(raw_resp, msg)
    except Exception:
        # fallback: stringify raw_resp in readable JSON (same as CLI fallback)
        from fastapi.encoders import jsonable_encoder
        from bson import ObjectId
        conv_agent_text = jsonable_encoder(raw_resp, custom_encoder={ObjectId: str})
        conv_agent_text = str(conv_agent_text)
    
    # Update API state for PDF generation
    api_last_raw = raw_resp
    api_last_conversational = conv_agent_text
    api_last_query_text = msg
    
    # Build response: return ONLY the conversational text (EXACT same as CLI output)
    response_data = {
        "conversational_agent": conv_agent_text
    }
    
    # Only include raw data if explicitly requested (same as CLI's optional raw output)
    if req.show_raw:
        response_data["raw"] = raw_resp
    
    return make_json_response(response_data)


@app.post("/generate_pdf", response_model=PDFResponse)
async def generate_pdf_endpoint(req: Optional[PDFRequest] = None):
    """Explicit PDF generation endpoint"""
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
        exec_summary = response_formatter.refine_executive_summary_llm(
            api_last_conversational, 
            api_last_query_text or "(consulta anterior)"
        )
    except Exception:
        exec_summary = api_last_conversational
    
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = req.filename or f"reporte_{ts}.pdf"
    
    if not pdf_service.is_available():
        raise HTTPException(status_code=500, detail="PDF generation not available")
    
    try:
        pdf_path = pdf_service.generate_pdf_from_data(
            query_text=api_last_query_text or "(consulta anterior)",
            executive_summary=exec_summary,
            conversational_text=api_last_conversational,
            raw_response=api_last_raw,
            filename=filename,
            include_raw=False,
            bullet_char="•",
            out_dir=settings.pdf_dir
        )
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error generando PDF: {e}")
    
    public_path = f"/reports/{os.path.basename(pdf_path)}"
    
    # Best-effort email / drive upload (non-blocking) - same as CLI
    try:
        notification_results = notification_service.send_pdf_report(
            pdf_path=pdf_path,
            query_text=api_last_query_text or "consulta"
        )
        
        # Log results (optional)
        if notification_results.get("email_sent"):
            print(f"PDF sent via email")
        if notification_results.get("drive_uploaded"):
            print(f"PDF uploaded to Drive: {notification_results.get('drive_link')}")
            
    except Exception:
        pass  # Silent fail like CLI
    
    return make_json_response({
        "message": "PDF generado", 
        "file_path": public_path,
        "filename": os.path.basename(pdf_path)
    })


async def _handle_pdf_generation_command(req: ChatRequest, msg: str) -> JSONResponse:
    """Handle PDF generation commands from chat endpoint"""
    global api_last_raw, api_last_conversational, api_last_query_text
    
    if api_last_raw is None or api_last_conversational is None:
        conv_text = "No hay un resultado previo para generar el PDF. Ejecuta una consulta primero."
        resp = {"conversational_agent": conv_text}
        if req.show_raw:
            resp["raw"] = {"note": "no previous data"}
        return make_json_response(resp, status_code=200)
    
    # Prepare executive summary (EXACT same logic as CLI)
    try:
        exec_summary = response_formatter.refine_executive_summary_llm(
            api_last_conversational, 
            api_last_query_text or "(consulta anterior)"
        )
    except Exception:
        exec_summary = api_last_conversational
    
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"reporte_{ts}.pdf"
    
    if not pdf_service.is_available():
        return make_json_response({
            "conversational_agent": "Error: PDF generation no está disponible en el servidor."
        }, status_code=500)
    
    try:
        pdf_path = pdf_service.generate_pdf_from_data(
            query_text=api_last_query_text or "(consulta anterior)",
            executive_summary=exec_summary,
            conversational_text=api_last_conversational,
            raw_response=api_last_raw,
            filename=filename,
            include_raw=False,
            bullet_char="•",
            out_dir=settings.pdf_dir
        )
        public_path = f"/reports/{os.path.basename(pdf_path)}"
        resp = {"conversational_agent": f"PDF generado: {public_path}", "file_path": public_path}
        
        if req.show_raw:
            resp["raw"] = {"pdf_internal_path": pdf_path}
        
        # Best-effort email / drive upload (non-blocking) - same as CLI
        try:
            notification_results = notification_service.send_pdf_report(
                pdf_path=pdf_path,
                query_text=api_last_query_text or "consulta"
            )
        except Exception:
            pass  # Silent fail like CLI
        
        return make_json_response(resp)
        
    except Exception as e:
        traceback.print_exc()
        return make_json_response({
            "conversational_agent": f"Error generando PDF: {e}"
        }, status_code=500)


# Session Management Endpoints
@app.post("/sessions")
async def create_session(payload: dict = Body(None)):
    """Create a new chat session. Accepts JSON body with {"title": "..."}."""
    try:
        title = None
        if isinstance(payload, dict):
            title = payload.get("title")
        if not title:
            title = "Nueva conversación"

        session = neo4j_service.create_session(title)
        return make_json_response(session)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating session: {e}")


@app.get("/sessions")
async def get_sessions():
    """Get all chat sessions"""
    try:
        sessions = neo4j_service.get_sessions()
        return make_json_response(sessions)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting sessions: {e}")


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """Get a specific session with its messages"""
    try:
        session = neo4j_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        return make_json_response(session)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting session: {e}")


@app.put("/sessions/{session_id}/title")
async def update_session_title(session_id: str, payload: dict = Body(None)):
    """Update session title. Accepts JSON body {"title": "..."}."""
    try:
        title = None
        if isinstance(payload, dict):
            title = payload.get("title")
        if not title:
            raise HTTPException(status_code=400, detail="Missing title in request body")

        success = neo4j_service.update_session_title(session_id, title)
        if not success:
            raise HTTPException(status_code=404, detail="Session not found")
        return make_json_response({"message": "Session title updated"})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating session title: {e}")


@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and all its messages"""
    try:
        success = neo4j_service.delete_session(session_id)
        if not success:
            raise HTTPException(status_code=404, detail="Session not found")
        return make_json_response({"message": "Session deleted"})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting session: {e}")


@app.post("/sessions/{session_id}/messages")
async def add_message(session_id: str, payload: dict = Body(...)):
    """Add a message to a session. Accepts JSON body {"content": "...", "role": "user"}."""
    try:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON body")
        content = payload.get("content")
        role = payload.get("role", "user")
        if not content:
            raise HTTPException(status_code=400, detail="Missing content in request body")

        message = neo4j_service.add_message(session_id, content, role)
        return make_json_response(message)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error adding message: {e}")


@app.get("/sessions/{session_id}/memories")
async def get_memories(session_id: str):
    """Get all memories for a session"""
    try:
        memories = neo4j_service.get_memories(session_id)
        return make_json_response(memories)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting memories: {e}")


@app.post("/sessions/{session_id}/memories")
async def create_memory(session_id: str, payload: dict = Body(...)):
    """Create a memory for a session. Accepts JSON body {"content": "...", "memory_type": "fact"}."""
    try:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON body")
        content = payload.get("content")
        memory_type = payload.get("memory_type", payload.get("type", "fact"))
        if not content:
            raise HTTPException(status_code=400, detail="Missing content in request body")

        memory = neo4j_service.create_memory(session_id, content, memory_type)
        return make_json_response(memory)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating memory: {e}")


@app.delete("/memories/{memory_id}")
async def delete_memory(memory_id: str):
    """Delete a memory"""
    try:
        success = neo4j_service.delete_memory(memory_id)
        if not success:
            raise HTTPException(status_code=404, detail="Memory not found")
        return make_json_response({"message": "Memory deleted"})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting memory: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True
    )