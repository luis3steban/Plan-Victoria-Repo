"""
Query processing and execution engine
"""
import json
import re
from typing import Dict, Any, Optional

from app.core.heuristics import heuristics_engine
from app.services import mcp_service, mongo_service, llm_service
from app.utils.helpers import log_verbose, safe_json_loads
from app.utils.graph_memory import graph_memory_manager
from config import settings


class QueryProcessor:
    """Main query processing and execution engine"""
    
    def __init__(self):
        self.allowed_collections = settings.allowed_collections
    
    def decide_and_execute(self, user_input: str) -> Dict[str, Any]:
        """Decide and execute a query using the same logic as CLI"""
        ui = user_input.strip()
        if not ui:
            return {"error": "Input vacío"}
        
        log_verbose(f"Processing query: '{ui}'")
        
        # Handle memory commands
        memory_result = self._handle_memory_commands(ui)
        if memory_result:
            return memory_result
        
        # Handle direct MCP commands
        if ui.startswith("mcp:"):
            return self._handle_direct_mcp_command(ui)
        
        # 1) Try local heuristics first
        try:
            local_payload = heuristics_engine.build_mcp_payload_local(ui)
            if local_payload:
                log_verbose("Using local heuristics")
                return self._execute_payload(local_payload, ui)
        except Exception as e:
            log_verbose(f"Local heuristics failed: {e}")
        
        # 2) Try LLM to generate payload
        try:
            if llm_service.is_available():
                log_verbose("Using LLM to generate payload")
                llm_payload = llm_service.generate_payload(ui)
                return self._execute_payload(llm_payload, ui)
            else:
                log_verbose("LLM not available")
        except Exception as e:
            log_verbose(f"LLM payload generation failed: {e}")
        
        # 3) If LLM fails and is available, try generating Mongo query directly
        if llm_service.is_available():
            try:
                log_verbose("Using LLM to generate Mongo query")
                mongo_query = llm_service.generate_mongo_query(ui)
                return self._execute_payload(mongo_query, ui)
            except Exception as e:
                log_verbose(f"Mongo query generation failed: {e}")
        
        # If we reached here, all fallbacks failed
        if not llm_service.is_available():
            return {
                "error": "LLM no configurado. Define OPENAI_API_KEY en el servidor o usa 'mcp:<tool> <payload_json>' para comandos manuales.",
                "code": "llm_not_configured"
            }

        # LLM is available but all attempts failed - provide guidance
        return {
            "error": "No fue posible procesar la consulta. Los servicios de backend (MCP, MongoDB) pueden no estar disponibles. Intenta con 'mcp:<tool> <payload_json>' para comandos manuales o verifica la conectividad.",
            "code": "backend_services_unavailable",
            "hint": "Ejemplo: mcp:list_surveys {\"payload\": {\"limit\": 5}}"
        }
    
    def _handle_memory_commands(self, ui: str) -> Optional[Dict[str, Any]]:
        """Handle memory-related commands"""
        ui_low = ui.lower()
        
        # Record memory
        if ui_low.startswith(("record:", "remember:", "recuerda:")):
            to_store = ui.split(":", 1)[1].strip()
            try:
                entry = graph_memory_manager.record(to_store)
                return {
                    "conversational": f"He guardado esto en tu memoria: \"{to_store}\" ✅",
                    "meta": entry
                }
            except ValueError:
                return {
                    "conversational": "No hay sesión activa para guardar memoria. Crea una sesión primero.",
                    "meta": {}
                }
        
        # Forget memory
        if ui_low.startswith(("forget:", "olvida:", "borrar:")):
            arg = ui.split(":", 1)[1].strip()
            try:
                ok = graph_memory_manager.forget(arg)
                if ok:
                    return {
                        "conversational": f"Listo — olvidé la memoria con ID: {arg}.",
                        "meta": {"forgot_memory_id": arg}
                    }
                else:
                    return {
                        "conversational": f"No encontré la memoria con ID: {arg}.",
                        "meta": {}
                    }
            except Exception:
                return {
                    "conversational": "Dime 'forget:<memory_id>' con el ID de la memoria.",
                    "meta": {}
                }
        
        # Show memory
        if ui_low in ("show memory", "mostrar memoria", "memoria"):
            memory_text = graph_memory_manager.show()
            return {
                "conversational": memory_text,
                "meta": {"memory_text": memory_text}
            }
        
        # Handle memory preferences
        if re.search(r"(recuerda|remember|from now on|preferir|prefer)", ui, re.IGNORECASE):
            m = re.search(r"(recuerda|remember|from now on|preferir|prefer)\s*[:\-]?\s*(.*)", ui, re.IGNORECASE)
            if m:
                pref = m.group(2).strip()
                if pref:
                    try:
                        graph_memory_manager.set_preference("last_pref", pref)
                        return {
                            "conversational": "Perfecto — lo tendré en cuenta. → " + pref,
                            "meta": {"preference": pref}
                        }
                    except ValueError:
                        return {
                            "conversational": "No hay sesión activa para guardar preferencias. Crea una sesión primero.",
                            "meta": {}
                        }
        
        return None
    
    def _handle_direct_mcp_command(self, ui: str) -> Dict[str, Any]:
        """Handle direct MCP commands like 'mcp:list_surveys {...}'"""
        rest = ui[len("mcp:"):].strip()
        parts = rest.split(" ", 1)
        
        if not parts:
            return {"error": "Uso: mcp:<tool> <payload_json>"}
        
        tool = parts[0]
        payload = {}
        
        if len(parts) > 1:
            try:
                payload = safe_json_loads(parts[1])
            except Exception as e:
                return {"error": f"No se pudo parsear JSON en mcp: {e}"}
        
        try:
            return {"mcp_result": mcp_service.call(tool, payload)}
        except Exception as e:
            return {"error": f"Error llamando MCP: {e}"}
    
    def _execute_payload(self, payload_obj: Dict[str, Any], user_input: str) -> Dict[str, Any]:
        """Execute a payload (MCP or Mongo)"""
        if not isinstance(payload_obj, dict):
            return {"error": "Payload no es un dict válido."}
        
        tool = payload_obj.get("tool")
        intent = payload_obj.get("intent")
        
        # MCP tool execution
        if mcp_service.is_valid_tool(tool):
            try:
                mcp_payload = payload_obj.get("payload", {})
                result = mcp_service.call(tool, mcp_payload)
                
                # Propagate intent if present
                if isinstance(result, dict) and intent:
                    result["_intent"] = intent
                
                return {"mcp_result": result, "intent": intent}
                
            except Exception as e:
                log_verbose(f"MCP execution failed: {e}")
                
                # Fallback to Mongo query if LLM is available
                if llm_service.is_available():
                    try:
                        log_verbose("Falling back to Mongo query generation")
                        mongo_query = llm_service.generate_mongo_query(user_input)
                        return mongo_service.execute_query(mongo_query)
                    except Exception as e2:
                        log_verbose(f"Mongo fallback failed: {e2}")
                        return {"error": f"MCP local falló ({e}) y generación de consulta Mongo falló ({e2})"}
                else:
                    return {"error": f"MCP local falló ({e}) y LLM no disponible para generar consulta Mongo."}
        
        # MongoDB query execution
        elif tool == "mongo" or tool is None:
            try:
                mongo_query = {
                    "collection": payload_obj.get("collection", "answers"),
                    "filter": payload_obj.get("filter", payload_obj.get("query", {})),
                    "projection": payload_obj.get("projection"),
                    "sort": payload_obj.get("sort", {}),
                    "limit": payload_obj.get("limit", 5)
                }
                return mongo_service.execute_query(mongo_query)
                
            except Exception as e:
                return {"error": f"Error ejecutando Mongo: {e}"}
        
        else:
            return {"error": f"Herramienta desconocida retornada por heurística/LLM: {tool}"}


# Global query processor instance
query_processor = QueryProcessor()