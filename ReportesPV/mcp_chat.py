#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mcp_chat.py
Conversational agent that queries MCP/Mongo, summarizes results and can generate PDF reports.
- Prioriza MCP para ahorrar tokens
- Heurística local para consultas comunes
- LLM fallback si está disponible
- Memoria local simple
- Comando 'genera pdf' / 'exporta pdf' para crear, enviar y subir el PDF de la última respuesta
"""
import os
import json
import re
import ast
from datetime import datetime
from typing import Any, Dict, Optional, Tuple, List
import requests
from pymongo import MongoClient

# Optional LLM
try:
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import HumanMessage
except Exception:
    ChatOpenAI = None
    HumanMessage = None

# PDF/email/drive helpers
try:
    import pdf_report
    from pdf_send_drive import send_email_smtp, upload_file_to_drive
except Exception:
    pdf_report = None
    send_email_smtp = None
    upload_file_to_drive = None

# -----------------------------
# Configuración (via env)
# -----------------------------
MCP_URL = os.environ.get("MCP_MONGODB_URL", "http://localhost:8080/tools")
MONGO_URI = os.environ.get("MONGO_URI")
DB_NAME = os.environ.get("DB_NAME", "ssa")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini") 
if not OPENAI_API_KEY:
    print("WARNING: OPENAI_API_KEY not set in environment. LLM features will not work.")

MEMORY_PATH = os.environ.get("MCP_CHAT_MEMORY", "memory.json")
VERBOSE = os.environ.get("MCP_VERBOSE", "0") == "1"

# Email/Drive env (used when generating PDF)
SMTP_SERVER = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD")
SERVICE_ACCOUNT_FILE = os.environ.get("SERVICE_ACCOUNT_FILE")
DRIVE_FOLDER_ID = os.environ.get("DRIVE_FOLDER_ID")
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL")
OUTPUT_DIR = os.environ.get("REPORTS_DIR", "reports")

# -----------------------------
# Inicializar LLM si existe
# -----------------------------
llm = None
if ChatOpenAI is not None and OPENAI_API_KEY and MONGO_URI:
    try:
        # Usar la variable OPENAI_MODEL
        llm = ChatOpenAI(model_name=OPENAI_MODEL, temperature=0)
    except Exception as e:
        print(f"⚠️ Warning: No se pudo inicializar ChatOpenAI ({OPENAI_MODEL}): {e}")
        llm = None

mongo_client = None
mongo_db = None
if MONGO_URI:
    try:
        mongo_client = MongoClient(MONGO_URI)
        # Intentar una operación simple para verificar la conexión
        mongo_client.admin.command('ping') 
        mongo_db = mongo_client[DB_NAME]
    except Exception as e:
        print(f"⚠️ Warning: No se pudo conectar a MongoDB en {MONGO_URI}. Las consultas directas fallarán: {e}")
        mongo_client = None

# -----------------------------
# MCP tool specs (referencia)
# -----------------------------
MCP_TOOL_SPECS = [
    {"name": "get_survey", "description": "Get a survey by Mongo _id or answer_number."},
    {"name": "list_surveys", "description": "List surveys by top-level/timeframe/question filters with cursor pagination."},
    {"name": "list_by_question", "description": "List surveys filtering fields[] by question or answer."},
    {"name": "export_neo4j", "description": "Export matched surveys to Neo4j."},
    {"name": "rag_docs", "description": "Build RAG documents from matched surveys."},
    {"name": "list_customers", "description": "List customers with rich filters and timeframe."},
    {"name": "join_customer_surveys", "description": "Join customers with surveys."}
]
ALLOWED_COLLECTIONS = ["answers", "customers"]

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    "jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12
}

# -----------------------------
# Memoria local
# -----------------------------
def load_memory() -> Dict[str, Any]:
    try:
        if os.path.exists(MEMORY_PATH):
            with open(MEMORY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {"notes": [], "prefs": {}}

def save_memory(mem: Dict[str, Any]):
    try:
        with open(MEMORY_PATH, "w", encoding="utf-8") as f:
            json.dump(mem, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

memory = load_memory()

def mem_record(text: str):
    entry = {"text": text, "when": datetime.utcnow().isoformat()}
    memory["notes"].append(entry)
    save_memory(memory)
    return entry

def mem_forget(index: int) -> bool:
    try:
        if index < 0 or index >= len(memory["notes"]):
            return False
        memory["notes"].pop(index)
        save_memory(memory)
        return True
    except Exception:
        return False

def mem_show() -> str:
    lines = []
    for i, it in enumerate(memory.get("notes", [])):
        lines.append(f"{i}: {it.get('text')} (saved: {it.get('when')})")
    if not lines:
        return "No hay recuerdos guardados."
    return "\n".join(lines)

# -----------------------------
# Helpers
# -----------------------------
def safe_json_loads(s: str) -> Any:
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

def mcp_call(tool_name: str, payload: dict) -> dict:
    url = f"{MCP_URL.rstrip('/')}/{tool_name}"
    if VERBOSE:
        print(f">>> MCP CALL {tool_name} payload:\n{json.dumps(payload, indent=2, default=str)}")
    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()

def parse_month_year(text: str) -> Tuple[Optional[int], Optional[int]]:
    text_low = (text or "").lower()
    month = None
    year = None
    for name, num in MONTHS.items():
        if re.search(r"\b" + re.escape(name) + r"\b", text_low):
            month = num
            break
    ym = re.search(r"\b(20\d{2})\b", text_low)
    if ym:
        year = int(ym.group(1))
    if ("este mes" in text_low or "mes actual" in text_low) and month is None:
        month = datetime.utcnow().month
    if ("este año" in text_low or "año actual" in text_low or "this year" in text_low) and year is None:
        year = datetime.utcnow().year
    return month, year

# -----------------------------
# Heurística local (prioritaria)
# -----------------------------
def build_mcp_payload_local(user_input: str) -> Optional[Dict[str, Any]]:
    ui = user_input.strip()
    ui_low = ui.lower()
    month, year = parse_month_year(ui)

    # Prioritize recent years (2025, then 2024) for all queries
    # But don't override explicit month filters
    if year is None:
        # Default to 2025 if available, otherwise 2024
        year = 2025

    # Consultas sobre clientes
    if re.search(r"\b(cliente|clientes)\b", ui_low):
        # "mejor cliente" -> use list_surveys to get customer performance data and aggregate by customer
        if re.search(r"\b(mejor|top|top 1|top1|número 1|#1)\b", ui_low):
            top_level = {"totalScore": {"$exists": True, "$ne": None}}
            # Apply month filter if specified
            if month is not None:
                top_level["month"] = month
                # If month is specified but year isn't, use recent years
                if year is None:
                    top_level["year"] = {"$in": [2025, 2024]}
                else:
                    top_level["year"] = year
            else:
                # Default to recent years if no month specified
                top_level["year"] = {"$in": [2025, 2024]}
            payload = {"top_level_filter": top_level, "limit": 50, "sort": {"totalScore": -1}}
            return {"tool": "list_surveys", "payload": payload, "intent": "best_client"}
        # "mejores clientes" -> use list_surveys to aggregate customer performance by totalScore
        if (re.search(r"\b(mejores|top clientes|top|mis mejores)\b", ui_low) or
            re.search(r"clientes.*\b(mejores|top)\b", ui_low) or
            re.search(r"mis\s+mejores\s+\d+\s+clientes", ui_low) or
            re.search(r"los\s+mejores\s+\d+\s+clientes", ui_low)):
            top_level = {"totalScore": {"$exists": True, "$ne": None}}
            # Apply month filter if specified
            if month is not None:
                top_level["month"] = month
                # If month is specified but year isn't, use recent years
                if year is None:
                    top_level["year"] = {"$in": [2025, 2024]}
                else:
                    top_level["year"] = year
            else:
                # Default to recent years if no month specified
                top_level["year"] = {"$in": [2025, 2024]}
            payload = {"top_level_filter": top_level, "limit": 200, "sort": {"totalScore": -1}}
            return {"tool": "list_surveys", "payload": payload, "intent": "aggregate_clients"}
        # "clientes con más cajones" -> sort by cajones
        if re.search(r"\b(cajones|cajón|cajon)\b", ui_low) and re.search(r"\b(más|mayor|max|top|mejores)\b", ui_low):
            # Use list_surveys with question filter for cajones
            payload = {"question": {"question_contains": "cajón", "answer_contains": ""}, "limit": 50, "sort": {"totalScore": -1}}
            if month is not None: payload["month"] = month
            if year is not None: payload["year"] = year
            return {"tool": "list_by_question", "payload": payload, "intent": "aggregate_clients"}
        # "clientes por categoría" -> filter by category
        if re.search(r"\b(categoría|categoria|master|senior|premium|aliados)\b", ui_low):
            category_map = {
                "master": "Clientes Master",
                "senior": "Clientes Senior",
                "premium": "Clientes Premium",
                "aliados": "Grandes Aliados"
            }
            for cat_key, cat_value in category_map.items():
                if cat_key in ui_low:
                    payload = {"filter": {"category": cat_value}, "limit": 50}
                    if month is not None: payload["month"] = month
                    if year is not None: payload["year"] = year
                    return {"tool": "list_customers", "payload": payload, "intent": "customers_by_category"}
        # "clientes de <name>"
        m_client = re.search(r"clientes? de\s+([a-z0-9\-_ ]{3,80})", ui_low)
        if m_client:
            nameq = m_client.group(1).strip()
            payload = {"filter": {"name": {"$regex": nameq, "$options":"i"}}, "limit": 50}
            return {"tool": "list_customers", "payload": payload, "intent": "customers_by_name"}
        # "todos los clientes" -> list all customers
        if re.search(r"\b(todos|listar|mostrar)\s+clientes\b", ui_low):
            payload = {"limit": 100}
            if month is not None: payload["month"] = month
            if year is not None: payload["year"] = year
            return {"tool": "list_customers", "payload": payload, "intent": "list_all_customers"}

    # Mejor / top by totalScore (encuestas)
    if re.search(r"\b(mejor|top|highest|best)\b", ui_low) and ("encuesta" in ui_low or "survey" in ui_low or "totalscore" in ui_low or "total score" in ui_low):
        top_level = {"totalScore": {"$exists": True, "$ne": None}, "year": {"$in": [2025, 2024]}}
        if month is not None: top_level["month"] = month
        payload = {"top_level_filter": top_level, "limit": 5, "sort": {"totalScore": -1}}
        return {"tool": "list_surveys", "payload": payload}

    # Peor encuestas
    if re.search(r"\b(peor|worst|lowest)\b", ui_low) and ("encuesta" in ui_low or "survey" in ui_low or "totalscore" in ui_low or "total score" in ui_low):
        top_level = {"totalScore": {"$exists": True, "$ne": None}, "year": {"$in": [2025, 2024]}}
        if month is not None: top_level["month"] = month
        payload = {"top_level_filter": top_level, "limit": 5, "sort": {"totalScore": 1}}
        return {"tool": "list_surveys", "payload": payload}

    # Últimas N encuestas
    m = re.search(r"(?:últim(?:as|os|a)?|last)\s*(\d{1,3})", ui_low)
    if m:
        n = int(m.group(1))
        payload = {"limit": n, "sort": {"date": -1}, "top_level_filter": {"year": {"$in": [2025, 2024]}}}
        return {"tool": "list_surveys", "payload": payload}

    # Comparaciones totalScore
    comp = re.search(r"(?:total\s*score|totalscore|puntaje|score).*?(>=|<=|>|<|mayor que|menor que)\s*([0-9]{1,3})", ui_low)
    if comp:
        op = comp.group(1)
        val = int(comp.group(2))
        cond = {}
        if ">" in op or "mayor" in op:
            cond["$gt"] = val
        elif "<" in op or "menor" in op:
            cond["$lt"] = val
        elif ">=" in op:
            cond["$gte"] = val
        elif "<=" in op:
            cond["$lte"] = val
        top_level = {"totalScore": cond, "year": {"$in": [2025, 2024]}}
        if month is not None: top_level["month"] = month
        payload = {"top_level_filter": top_level, "limit": 50, "sort": {"totalScore": -1}}
        return {"tool": "list_surveys", "payload": payload}

    # Buscar por pregunta y respuesta en fields[]
    m2 = re.search(r"(?:donde|where|pregunta|question)\s*['\"]?([^'\":]{3,80})['\"]?\s*(?:contenga|contiene|contains|contain|con)\s*['\"]?([^'\":]{2,80})['\"]?", ui, re.IGNORECASE)
    if m2:
        question_sub = m2.group(1).strip()
        answer_sub = m2.group(2).strip()
        payload = {"question": {"question_contains": question_sub, "answer_contains": answer_sub}, "limit": 50}
        if month is not None and year is not None:
            start = datetime(year, month, 1).isoformat()
            if month == 12:
                end = datetime(year + 1, 1, 1).isoformat()
            else:
                end = datetime(year, month + 1, 1).isoformat()
            payload["timeframe"] = {"on": "date", "start": start, "end": end}
        return {"tool": "list_by_question", "payload": payload}

    return None

# -----------------------------
# LLM fallback (genera payload si heurística no puede)
# -----------------------------
def call_llm_for_payload(user_input: str) -> Dict[str, Any]:
    if llm is None:
        raise RuntimeError("LLM no disponible. Set OPENAI_API_KEY e instala langchain_openai si quieres LLM fallback.")
    prompt = f"""
Eres un generador de payloads MCP o consultas Mongo. Devuelve SOLO JSON.

Usa campos del schema 'answers': totalScore, month, year, date, fields[].question, fields[].answer, name_customer, category_customer, id_agent.

Formatos válidos:
{{"tool":"list_surveys","payload":{{"top_level_filter":{{...}},"limit":10,"sort":{{"totalScore":-1}}}}}}
{{"tool":"list_by_question","payload":{{"question":{{"question_contains":"...","answer_contains":"..."}}, "limit":50}}}}
O:
{{"tool":"mongo","collection":"answers","filter":{{...}},"projection":{{...}},"sort":{{...}},"limit":N}}

Pregunta: "{user_input}"
"""
    response = llm.generate([[HumanMessage(content=prompt)]])
    llm_text = response.generations[0][0].text
    return safe_json_loads(llm_text)

# -----------------------------
# Text-to-MQL: Generate MongoDB queries from natural language
# -----------------------------
def generate_mongo_query_from_text(user_input: str) -> Dict[str, Any]:
    if llm is None:
        raise RuntimeError("LLM no disponible para generar consultas Mongo.")
    
    prompt = f"""
Eres un experto en MongoDB que convierte consultas en español a consultas MQL (MongoDB Query Language).

Analiza la consulta del usuario y genera una consulta MongoDB válida para la colección 'answers' o 'customers'.

IMPORTANTE: Prioriza datos recientes (2024-2025) y evita datos antiguos.

Campos disponibles en 'answers':
- totalScore (número)
- month, year (números)
- date (fecha)
- name_customer (texto)
- category_customer (texto)
- id_agent (texto)
- municipality (texto)
- fields[] (array de objetos con question, answer)

Campos disponibles en 'customers':
- name (texto)
- category (texto)
- municipality (texto)
- total_surveys (número)
- avg_score (número)

Para consultas sobre cajones, busca en fields[] donde question contenga "cajón", "cajon" o "cajones".

Formato de respuesta SOLO JSON:
{{
  "tool": "mongo",
  "collection": "answers" o "customers",
  "filter": {{...}},
  "projection": {{...}} (opcional),
  "sort": {{...}} (opcional),
  "limit": N (opcional)
}}

Ejemplos:
- "mejor cliente de agosto" -> {{"tool":"mongo","collection":"answers","filter":{{"month":8,"year":2024}},"sort":{{"totalScore":-1}},"limit":1}}
- "mejores clientes de agosto" -> {{"tool":"mongo","collection":"answers","filter":{{"month":8,"year":2024}},"sort":{{"totalScore":-1}},"limit":10}}
- "clientes con más cajones" -> {{"tool":"mongo","collection":"answers","filter":{{"fields":{{"$elemMatch":{{"question":{{"$regex":"cajón|cajon|cajones","$options":"i"}}}}}}}},"sort":{{"totalScore":-1}},"limit":10}}
- "mejores clientes por cajones" -> {{"tool":"mongo","collection":"answers","filter":{{"fields":{{"$elemMatch":{{"question":{{"$regex":"cajón|cajon|cajones","$options":"i"}}}}}}}},"sort":{{"totalScore":-1}},"limit":10}}
- "clientes por categoría master" -> {{"tool":"mongo","collection":"customers","filter":{{"category":"Clientes Master"}},"limit":50}}
- "mejores 3 clientes de mayo" -> {{"tool":"mongo","collection":"answers","filter":{{"month":5,"year":2024}},"sort":{{"totalScore":-1}},"limit":3}}

Consulta: "{user_input}"
"""
    response = llm.generate([[HumanMessage(content=prompt)]])
    llm_text = response.generations[0][0].text
    return safe_json_loads(llm_text)

# -----------------------------
# Ejecutar Mongo local (fallback)
# -----------------------------
def execute_mongo_query(query_json: Dict[str, Any]) -> Dict[str, Any]:
    if not mongo_db:
         return {"error": "Conexión a MongoDB no disponible. Verifica MONGO_URI."}

    db = mongo_db 
    
    collection = query_json.get("collection", "answers")
    if collection not in ALLOWED_COLLECTIONS:
        collection = "answers"
    coll = db[collection]
    filt = query_json.get("filter", query_json.get("query", {})) or {}
    proj = query_json.get("projection")
    sort = query_json.get("sort", {})
    limit = int(query_json.get("limit", 5) or 5)

    if VERBOSE:
        print(f">>> Ejecutando Mongo: collection={collection} filter={json.dumps(filt, default=str)} sort={json.dumps(sort)} limit={limit}")
    cursor = coll.find(filt, proj) if proj else coll.find(filt)
    if isinstance(sort, dict) and sort:
        try:
            sort_list = [(k, int(v)) for k, v in sort.items()]
        except Exception:
            sort_list = []
            for k, v in sort.items():
                try:
                    sort_list.append((k, int(v)))
                except:
                    sort_list.append((k, -1 if str(v).lower() in ("desc","-1") else 1))
        if sort_list:
            cursor = cursor.sort(sort_list)
    if limit:
        cursor = cursor.limit(limit)
    results = list(cursor)
    return {"results": results}

# -----------------------------
# Procesar payload (MCP o Mongo) - preserva intent si viene
# -----------------------------
def process_payload(payload_obj: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload_obj, dict):
        return {"error": "Payload no es un dict válido."}
    tool = payload_obj.get("tool")
    intent = payload_obj.get("intent")
    if tool in [t["name"] for t in MCP_TOOL_SPECS] or tool in ("list_surveys","list_by_question","get_survey","list_customers"):
        mcp_payload = payload_obj.get("payload", {})
        try:
            result = mcp_call(tool, mcp_payload)
            # Propagar intent si se pidió
            if isinstance(result, dict) and intent:
                result["_intent"] = intent
            return {"mcp_result": result, "intent": intent}
        except Exception as e:
            return {"error": f"Error ejecutando MCP ({tool}): {e}", "payload": mcp_payload}
    elif tool == "mongo" or tool is None:
        mongo_q = {
            "collection": payload_obj.get("collection", "answers"),
            "filter": payload_obj.get("filter", payload_obj.get("query", {})),
            "projection": payload_obj.get("projection"),
            "sort": payload_obj.get("sort", {}),
            "limit": payload_obj.get("limit", 5)
        }
        try:
            return execute_mongo_query(mongo_q)
        except Exception as e:
            return {"error": f"Error ejecutando Mongo: {e}", "mongo_q": mongo_q}
    else:
        return {"error": f"Herramienta desconocida retornada por heurística/LLM: {tool}"}

# -----------------------------
# Decide & Execute
# -----------------------------
def decide_and_execute(user_input: str) -> Dict[str, Any]:
    ui = user_input.strip()
    if not ui:
        return {"error": "Input vacío"}

    # Memoria commands
    if ui.lower().startswith(("record:", "remember:", "recuerda:")):
        to_store = ui.split(":", 1)[1].strip()
        ent = mem_record(to_store)
        return {"conversational": f"He guardado esto en tu memoria: \"{to_store}\" ✅", "meta": ent}

    if ui.lower().startswith(("forget:", "olvida:", "borrar:")):
        arg = ui.split(":",1)[1].strip()
        try:
            idx = int(arg)
            ok = mem_forget(idx)
            if ok:
                return {"conversational": f"Listo — olvidé la entrada #{idx}.", "meta": {"forgot_index": idx}}
            else:
                return {"conversational": f"No encontré la entrada #{idx}. Usa 'show memory' para ver índices.", "meta": {}}
        except Exception:
            return {"conversational": "Dime 'forget:N' con el índice que aparece en 'show memory'.", "meta": {}}

    if ui.lower() in ("show memory", "mostrar memoria", "memoria"):
        return {"conversational": "Aquí están tus recuerdos guardados:", "meta": mem_show()}

    # Forzar MCP: "mcp:list_surveys {...}"
    if ui.startswith("mcp:"):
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
            return {"mcp_result": mcp_call(tool, payload)}
        except Exception as e:
            return {"error": f"Error llamando MCP: {e}"}

    # 1) heurística local
    try:
        local = build_mcp_payload_local(ui)
    except Exception:
        local = None

    if local:
        try:
            # si local contenía 'intent', lo propagamos en la respuesta
            mcp_res = mcp_call(local["tool"], local["payload"])
            if isinstance(mcp_res, dict):
                mcp_res["_intent"] = local.get("intent")
            return {"mcp_result": mcp_res, "intent": local.get("intent")}
        except Exception as e:
            # MCP falló; intentar LLM fallback para generar consulta Mongo
            if llm:
                try:
                    if VERBOSE:
                        print(f">>> MCP falló ({e}), generando consulta Mongo desde texto...")
                    mongo_query = generate_mongo_query_from_text(ui)
                    if VERBOSE:
                        print(f">>> Consulta Mongo generada: {json.dumps(mongo_query, default=str)}")
                    return process_payload(mongo_query)
                except Exception as e2:
                    return {"error": f"MCP local falló ({e}) y generación de consulta Mongo falló ({e2})"}
            else:
                return {"error": f"MCP local falló ({e}) y LLM no disponible para generar consulta Mongo."}

    # 2) heurística local no pudo -> usar LLM para generar payload MCP
    try:
        payload_llm = call_llm_for_payload(ui)
    except Exception as e:
        return {"error": f"No fue posible generar payload con LLM: {e}. Usa 'mcp:' para enviar payloads manuales."}

    # 3) Si el payload LLM es para MCP, intentar ejecutarlo y si falla, generar consulta Mongo
    try:
        result = process_payload(payload_llm)
        # Si process_payload devuelve un error, intentar consulta Mongo
        if "error" in result and llm:
            if VERBOSE:
                print(f">>> MCP desde LLM falló, generando consulta Mongo desde texto...")
            mongo_query = generate_mongo_query_from_text(ui)
            return process_payload(mongo_query)
        return result
    except Exception as e:
        # Si process_payload lanza excepción, intentar consulta Mongo
        if llm:
            try:
                if VERBOSE:
                    print(f">>> MCP desde LLM falló con excepción ({e}), generando consulta Mongo desde texto...")
                mongo_query = generate_mongo_query_from_text(ui)
                return process_payload(mongo_query)
            except Exception as e2:
                return {"error": f"MCP desde LLM falló ({e}) y generación de consulta Mongo falló ({e2})"}
        else:
            return {"error": f"MCP desde LLM falló ({e}) y LLM no disponible para generar consulta Mongo."}

# -----------------------------
# Summary & conversational formatting
# -----------------------------
def summarize_surveys(items: List[Dict[str, Any]]) -> str:
    if not items:
        return "📊 RESUMEN EJECUTIVO\n\nNo se encontraron encuestas que coincidan con los criterios de búsqueda.\n\nRecomendaciones:\n• Ampliar el rango de fechas o criterios de búsqueda\n• Verificar que los datos estén disponibles para el período solicitado\n• Probar consultas más generales como 'últimas 50 encuestas'"

    n = len(items)
    months = sorted({it.get("month") for it in items if it.get("month") is not None})
    years = sorted({it.get("year") for it in items if it.get("year") is not None})
    scores = [it.get("totalScore") for it in items if isinstance(it.get("totalScore"), (int, float))]
    
    # Enhanced statistical analysis
    avg_score = round(sum(scores)/len(scores), 1) if scores else None
    max_score = max(scores) if scores else None
    min_score = min(scores) if scores else None
    score_distribution = {}
    for score in scores:
        bucket = (score // 10) * 10
        score_distribution[bucket] = score_distribution.get(bucket, 0) + 1
    
    # Get customer data from customers collection for enhanced agent/municipality info
    if not mongo_db:
        # Si la conexión falló, saltar la mejora de datos de cliente
        customer_data = {}
    else:
        db = mongo_db 
        customers_coll = db["customers"]
    
    # Build customer name mapping for enhanced data
    customer_data = {}
    all_customer_names = set()
    for it in items:
        cust_name = it.get("name_customer") or it.get("name") or it.get("name_customer") or "—"
        if cust_name and cust_name != "—":
            all_customer_names.add(cust_name.strip())
    
    # Query customers collection for enhanced data (agent and municipality only)
    if all_customer_names:
        try:
            # Create case-insensitive matching for customer names
            customer_names_list = list(all_customer_names)
            customer_records = customers_coll.find({"name": {"$in": customer_names_list}})
            
            # Also try case-insensitive regex matching for better coverage
            regex_patterns = [{"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}} for name in customer_names_list]
            if regex_patterns:
                customer_records_regex = customers_coll.find({"$or": regex_patterns})
                customer_records = list(customer_records) + list(customer_records_regex)
            
            for cust in customer_records:
                name = cust.get("name")
                if name:
                    # Normalize agent name - use name_agent first, then executive_gsk
                    agent_name = cust.get("name_agent") or cust.get("executive_gsk")
                    municipality = cust.get("municipality")
                    
                    # Store normalized data
                    customer_data[name] = {
                        "name_agent": agent_name,
                        "executive_gsk": agent_name,  # Use same value for consistency
                        "municipality": municipality
                    }
                    
                    # Also store with normalized key for case-insensitive lookup
                    normalized_name = name.strip().upper()
                    customer_data[normalized_name] = customer_data[name]
        except Exception:
            # If customer collection query fails, continue without enhanced data
            pass
    
    # Enhanced metrics collection
    product_counts = {}
    planometria_ok = 0
    planometria_not = 0
    pop_counts = {}
    navigation_yes = 0
    navigation_no = 0
    observa_examples = []
    boxes_list = []
    agent_performance = {}
    municipality_counts = {}
    customer_categories = {}

    for it in items:
        fields = it.get("fields", []) or []
        
        # Enhanced agent performance tracking with customer data
        cust_name = it.get("name_customer") or it.get("name") or it.get("name_customer") or "—"
        # Try exact match first, then case-insensitive match
        cust_key = cust_name.strip()
        cust_data = customer_data.get(cust_key) or customer_data.get(cust_key.upper(), {})
        
        # Get agent with fallback logic and normalization
        agent = cust_data.get("name_agent") or cust_data.get("executive_gsk") or it.get("id_agent") or "No especificado"
        if agent != "No especificado":
            # Normalize agent name
            agent = agent.strip().title()
        
        score = it.get("totalScore")
        if agent and isinstance(score, (int, float)):
            if agent not in agent_performance:
                agent_performance[agent] = {"scores": [], "count": 0}
            agent_performance[agent]["scores"].append(score)
            agent_performance[agent]["count"] += 1
        
        # Enhanced municipality tracking with customer data
        municipality = cust_data.get("municipality") or it.get("municipality") or "No especificado"
        if municipality != "No especificado":
            # Normalize municipality name
            municipality = municipality.strip().title()
        municipality_counts[municipality] = municipality_counts.get(municipality, 0) + 1
        
        # Enhanced customer category tracking with customer data
        category = it.get("category_customer") or "No especificado"
        customer_categories[category] = customer_categories.get(category, 0) + 1
        
        for f in fields:
            q = (f.get("question") or "").lower()
            ans = f.get("answer")
            if ans is None:
                continue
            
            # Enhanced product analysis
            if "disponibilidad" in q or "producto" in q or "marque los productos" in q or "productos" in q:
                if isinstance(ans, list):
                    for p in ans:
                        if p and p.strip():
                            product_counts[p.strip()] = product_counts.get(p.strip(), 0) + 1
                elif isinstance(ans, str):
                    for p in re.split(r",\s*|\s*\|\s*|;\s*", ans):
                        p = p.strip()
                        if p:
                            product_counts[p] = product_counts.get(p, 0) + 1
            
            # Enhanced planometry analysis
            if "planometria" in q:
                if (isinstance(ans, list) and any("correct" in str(x).lower() or "correcta" in str(x).lower() for x in ans)) or ("correct" in str(ans).lower() or "correcta" in str(ans).lower()):
                    planometria_ok += 1
                else:
                    planometria_not += 1
            
            # Enhanced POP material analysis
            if "pop" in q or "afiche" in q or "material" in q:
                if isinstance(ans, list):
                    for p in ans:
                        if p and p.strip():
                            pop_counts[p.strip()] = pop_counts.get(p.strip(), 0) + 1
                else:
                    pop_counts[str(ans)] = pop_counts.get(str(ans), 0) + 1
            
            # Enhanced navigation analysis
            if "navegaci" in q:
                if isinstance(ans, str) and ans.strip().lower() in ("si", "sí", "yes", "true", "1"):
                    navigation_yes += 1
                else:
                    navigation_no += 1
            
            # Enhanced observations
            if "observ" in q:
                if isinstance(ans, str) and ans.strip():
                    if len(observa_examples) < 5:  # Increased sample size
                        observa_examples.append(ans.strip())
            
            # Enhanced shelf/boxes analysis
            if "caj" in q or "cajón" in q or "cajon" in q or "estante" in q:
                try:
                    if isinstance(ans, list) and ans:
                        boxes_list.append(int(ans[0]))
                    elif isinstance(ans, (int, float)):
                        boxes_list.append(int(ans))
                    elif isinstance(ans, str) and ans.isdigit():
                        boxes_list.append(int(ans))
                except Exception:
                    pass

    # Executive summary formatting
    lines = []
    lines.append("📊 RESUMEN EJECUTIVO")
    lines.append("")
    
    # Header with key metrics
    lines.append(f"Análisis de {n} encuestas")
    if months or years:
        period_parts = []
        if months:
            month_names = {1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
                          7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"}
            period_parts.append(", ".join(month_names.get(m, str(m)) for m in months))
        if years:
            period_parts.append(", ".join(str(y) for y in years))
        lines.append(f"Período: {', '.join(period_parts)}")
    
    # Enhanced score analysis
    if scores:
        lines.append("")
        lines.append("ANÁLISIS DE PUNTUACIONES")
        lines.append(f"• Promedio: {avg_score} | Máximo: {max_score} | Mínimo: {min_score}")
        if score_distribution:
            dist_lines = []
            for bucket, count in sorted(score_distribution.items()):
                percentage = (count / len(scores)) * 100
                dist_lines.append(f"{bucket}-{bucket+9}: {count} ({percentage:.1f}%)")
            lines.append(f"• Distribución: {', '.join(dist_lines)}")
    
    # Enhanced product performance
    if product_counts:
        lines.append("")
        lines.append("ANÁLISIS DE PRODUCTOS")
        top_products = sorted(product_counts.items(), key=lambda x: -x[1])[:10]  # Increased to top 10
        for i, (product, count) in enumerate(top_products, 1):
            percentage = (count / n) * 100
            lines.append(f"{i}. {product}: {count} encuestas ({percentage:.1f}%)")
    
    # Enhanced operational metrics
    lines.append("")
    lines.append("MÉTRICAS OPERACIONALES")
    
    if planometria_ok + planometria_not > 0:
        plan_percentage = (planometria_ok / (planometria_ok + planometria_not)) * 100
        lines.append(f"• Planometría correcta: {planometria_ok}/{planometria_ok + planometria_not} ({plan_percentage:.1f}%)")
    
    if navigation_yes + navigation_no > 0:
        nav_percentage = (navigation_yes / (navigation_yes + navigation_no)) * 100
        lines.append(f"• Navegación implementada: {navigation_yes}/{navigation_yes + navigation_no} ({nav_percentage:.1f}%)")
    
    if boxes_list:
        avg_boxes = round(sum(boxes_list)/len(boxes_list), 1)
        max_boxes = max(boxes_list) if boxes_list else 0
        min_boxes = min(boxes_list) if boxes_list else 0
        lines.append(f"• Cajones promedio: {avg_boxes} (rango: {min_boxes}-{max_boxes})")
    
    # Enhanced POP analysis
    if pop_counts:
        lines.append("")
        lines.append("MATERIAL POP MÁS UTILIZADO")
        pop_top = sorted(pop_counts.items(), key=lambda x: -x[1])[:8]  # Increased to top 8
        for pop, count in pop_top:
            percentage = (count / n) * 100
            lines.append(f"• {pop}: {count} ({percentage:.1f}%)")
    
    # Regional and agent performance
    if municipality_counts:
        lines.append("")
        lines.append("DISTRIBUCIÓN POR MUNICIPIO")
        top_municipalities = sorted(municipality_counts.items(), key=lambda x: -x[1])[:5]
        for mun, count in top_municipalities:
            percentage = (count / n) * 100
            lines.append(f"• {mun}: {count} encuestas ({percentage:.1f}%)")
    
    if agent_performance:
        lines.append("")
        lines.append("DESEMPEÑO POR AGENTE")
        agent_ranking = []
        for agent, data in agent_performance.items():
            if data["scores"]:
                avg_agent_score = round(sum(data["scores"]) / len(data["scores"]), 1)
                agent_ranking.append((agent, avg_agent_score, data["count"]))
        
        agent_ranking.sort(key=lambda x: -x[1])  # Sort by average score
        for agent, avg_score, count in agent_ranking[:5]:
            lines.append(f"• {agent}: {avg_score} (en {count} encuestas)")
    
    # Customer category analysis
    if customer_categories:
        lines.append("")
        lines.append("DISTRIBUCIÓN POR CATEGORÍA DE CLIENTE")
        for category, count in sorted(customer_categories.items(), key=lambda x: -x[1]):
            percentage = (count / n) * 100
            lines.append(f"• {category}: {count} ({percentage:.1f}%)")
    
    # Enhanced observations with actionable insights
    if observa_examples:
        lines.append("")
        lines.append("OBSERVACIONES DESTACADAS")
        for ex in observa_examples:
            lines.append(f"• {ex if len(ex) < 240 else ex[:237] + '...'}")
    
    # Sample survey detail for context
    if items:
        lines.append("")
        lines.append("EJEMPLO DE ENCUESTA DESTACADA")
        first = items[0]
        first_name = first.get("name_customer") or first.get("name") or first.get("name_customer") or "—"
        first_score = first.get("totalScore")
        first_date = first.get("date") or first.get("created")
        lines.append(f"• Cliente: {first_name}")
        lines.append(f"• Puntuación: {first_score if first_score is not None else 'N/A'}")
        lines.append(f"• Fecha: {first_date}")
        
        # Show key business metrics from the example survey
        key_metrics = []
        for f in (first.get("fields") or [])[:8]:
            q = (f.get("question") or "").lower()
            a = f.get("answer")
            if any(keyword in q for keyword in ["cajón", "cajon", "cajones", "planometría", "planometria", "navegación", "navegacion", "pop", "material"]):
                if isinstance(a, list):
                    a_str = ", ".join(str(x) for x in a[:3]) + ("..." if len(a) > 3 else "")
                else:
                    a_str = str(a)
                key_metrics.append(f"  - {f.get('question')}: {a_str}")
        
        if key_metrics:
            lines.append("• Métricas clave:")
            lines.extend(key_metrics)
    
    lines.append("")
    lines.append("PRÓXIMOS PASOS")
    lines.append("• Para análisis más detallado: 'mejores clientes por cajones', 'clientes con totalScore > 80'")
    lines.append("• Para productos específicos: 'productos que contengan SENSODYNE'")
    lines.append("• Para generar reporte: 'genera pdf'")
    
    return "\n".join(lines)

# -----------------------------
# Resumen por clientes y formato de encuesta individual
# -----------------------------
def summarize_customers_from_surveys(surveys: List[Dict[str, Any]], top_n: int = 10) -> str:
    if not surveys:
        return "👥 ANÁLISIS DE CLIENTES\n\nNo se encontraron datos de clientes para mostrar.\n\nRecomendaciones:\n• Ampliar el rango de búsqueda o criterios\n• Verificar que existan encuestas con información de clientes\n• Probar consultas como 'mejores clientes de 2025'"

    # Get customer data from customers collection for enhanced agent/municipality info
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    customers_coll = db["customers"]
    
    # Build customer name mapping for enhanced data
    customer_data = {}
    all_customer_names = set()
    for s in surveys:
        cust_name = s.get("name_customer") or s.get("name") or s.get("name_customer") or "—"
        if cust_name and cust_name != "—":
            all_customer_names.add(cust_name.strip())
    
    # Query customers collection for enhanced data (agent and municipality only)
    if all_customer_names:
        try:
            # Create case-insensitive matching for customer names
            customer_names_list = list(all_customer_names)
            customer_records = customers_coll.find({"name": {"$in": customer_names_list}})
            
            # Also try case-insensitive regex matching for better coverage
            regex_patterns = [{"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}} for name in customer_names_list]
            if regex_patterns:
                customer_records_regex = customers_coll.find({"$or": regex_patterns})
                customer_records = list(customer_records) + list(customer_records_regex)
            
            for cust in customer_records:
                name = cust.get("name")
                if name:
                    # Normalize agent name - use name_agent first, then executive_gsk
                    agent_name = cust.get("name_agent") or cust.get("executive_gsk")
                    municipality = cust.get("municipality")
                    
                    # Store normalized data
                    customer_data[name] = {
                        "name_agent": agent_name,
                        "executive_gsk": agent_name,  # Use same value for consistency
                        "municipality": municipality
                    }
                    
                    # Also store with normalized key for case-insensitive lookup
                    normalized_name = name.strip().upper()
                    customer_data[normalized_name] = customer_data[name]
        except Exception:
            # If customer collection query fails, continue without enhanced data
            pass

    agg = {}
    customer_categories = {}
    customer_municipalities = {}
    customer_agents = {}
    
    for s in surveys:
        cust = s.get("name_customer") or s.get("name") or s.get("name_customer") or "—"
        sc = None
        try:
            sc = float(s.get("totalScore")) if s.get("totalScore") is not None else None
        except Exception:
            sc = None
        
        # Enhanced customer tracking - use customer data only for agent/municipality enhancement
        # Try exact match first, then case-insensitive match
        cust_key = cust.strip()
        cust_data = customer_data.get(cust_key) or customer_data.get(cust_key.upper(), {})
        category = s.get("category_customer") or "No especificado"
        
        # Get municipality with fallback logic
        municipality = cust_data.get("municipality") or s.get("municipality") or "No especificado"
        if municipality != "No especificado":
            # Normalize municipality name
            municipality = municipality.strip().title()
        
        # Get agent with fallback logic and normalization
        agent = cust_data.get("name_agent") or cust_data.get("executive_gsk") or s.get("id_agent") or "No especificado"
        if agent != "No especificado":
            # Normalize agent name
            agent = agent.strip().title()
        
        customer_categories[category] = customer_categories.get(category, 0) + 1
        customer_municipalities[municipality] = customer_municipalities.get(municipality, 0) + 1
        customer_agents[agent] = customer_agents.get(agent, 0) + 1
        
        entry = agg.get(cust, {"count":0, "scores":[], "examples":[], "categories": set(), "municipalities": set(), "agents": set(), "customer_data": cust_data})
        entry["count"] += 1
        if isinstance(sc, (int, float)):
            entry["scores"].append(sc)
        entry["categories"].add(category)
        entry["municipalities"].add(municipality)
        entry["agents"].add(agent)
        if len(entry["examples"]) < 2:
            entry["examples"].append(s)
        agg[cust] = entry

    rank = []
    for cust, v in agg.items():
        avg = round(sum(v["scores"])/len(v["scores"]),1) if v["scores"] else None
        rank.append({
            "customer": cust,
            "count": v["count"],
            "avg_score": avg,
            "examples": v["examples"],
            "categories": list(v["categories"]),
            "municipalities": list(v["municipalities"]),
            "agents": list(v["agents"])
        })
    
    # Enhanced sorting by multiple criteria
    rank_sorted = sorted(rank, key=lambda x: (
        -(x["avg_score"] or 0),  # Primary: average score
        -x["count"],             # Secondary: number of surveys
        -len(x["municipalities"]) # Tertiary: geographic coverage
    ))[:top_n]

    lines = []
    lines.append("👥 ANÁLISIS DE CLIENTES")
    lines.append("")
    lines.append(f"Resumen general: {len(agg)} cliente(s) representados en {len(surveys)} encuestas")
    
    # Enhanced customer category analysis
    if customer_categories:
        lines.append("")
        lines.append("DISTRIBUCIÓN POR CATEGORÍA")
        for category, count in sorted(customer_categories.items(), key=lambda x: -x[1])[:5]:
            percentage = (count / len(surveys)) * 100
            lines.append(f"• {category}: {count} encuestas ({percentage:.1f}%)")
    
    # Enhanced regional analysis
    if customer_municipalities:
        lines.append("")
        lines.append("COBERTURA POR MUNICIPIO")
        top_municipalities = sorted(customer_municipalities.items(), key=lambda x: -x[1])[:5]
        for mun, count in top_municipalities:
            percentage = (count / len(surveys)) * 100
            lines.append(f"• {mun}: {count} encuestas ({percentage:.1f}%)")
    
    lines.append("")
    lines.append("TOP CLIENTES POR DESEMPEÑO")
    lines.append("")
    
    for i, r in enumerate(rank_sorted, start=1):
        avg = r["avg_score"]
        lines.append(f"{i}. {r['customer']}")
        lines.append(f"   Puntuación promedio: {avg if avg is not None else 'N/A'}")
        lines.append(f"   Encuestas realizadas: {r['count']}")
        
        # Use enhanced customer data
        cust_data = r.get("customer_data", {})
        if cust_data:
            agent_name = cust_data.get("name_agent") or cust_data.get("executive_gsk")
            if agent_name and agent_name != "No especificado":
                lines.append(f"   Agente: {agent_name}")
            municipality = cust_data.get("municipality")
            if municipality and municipality != "No especificado":
                lines.append(f"   Municipio: {municipality}")
            region = cust_data.get("region")
            if region and region != "No especificado":
                lines.append(f"   Región: {region}")
        
        if r["categories"] and not cust_data.get("category"):
            lines.append(f"   Categorías: {', '.join(r['categories'][:3])}")
        if r["municipalities"] and not cust_data.get("municipality"):
            lines.append(f"   Municipios: {', '.join(r['municipalities'][:3])}")
        lines.append("")
    
    # Enhanced detailed analysis of top 3 customers
    lines.append("ANÁLISIS DETALLADO DE CLIENTES DESTACADOS")
    lines.append("")
    
    for r in rank_sorted[:3]:
        lines.append(f"{r['customer']}")
        lines.append(f"• Puntuación promedio: {r['avg_score'] if r['avg_score'] else 'N/A'}")
        lines.append(f"• Total encuestas: {r['count']}")
        
        # Show key performance indicators from example survey
        if r["examples"]:
            ex = r["examples"][0]
            lines.append("• Métricas clave de ejemplo:")
            
            key_metrics = []
            for f in (ex.get("fields") or []):
                q = (f.get("question") or "").lower()
                a = f.get("answer")
                if any(keyword in q for keyword in ["cajón", "cajon", "cajones", "planometría", "planometria", "navegación", "navegacion", "pop", "material", "producto"]):
                    if isinstance(a, list):
                        a_str = ", ".join(str(x) for x in a[:3]) + ("..." if len(a) > 3 else "")
                    else:
                        a_str = str(a)
                    key_metrics.append(f"  - {f.get('question')}: {a_str}")
            
            if key_metrics:
                lines.extend(key_metrics)
            else:
                lines.append("  - No se encontraron métricas específicas en esta encuesta")
        
        lines.append("")

    # Agent performance analysis with enhanced names
    if customer_agents:
        lines.append("DESEMPEÑO POR AGENTE")
        top_agents = sorted(customer_agents.items(), key=lambda x: -x[1])[:5]
        for agent, count in top_agents:
            percentage = (count / len(surveys)) * 100
            # Try to get better agent name from customer data
            agent_name = agent
            for cust_data in customer_data.values():
                if cust_data.get("name_agent") == agent or cust_data.get("executive_gsk") == agent:
                    agent_name = cust_data.get("name_agent") or cust_data.get("executive_gsk") or agent
                    break
            lines.append(f"• {agent_name}: {count} encuestas ({percentage:.1f}%)")
        lines.append("")

    lines.append("RECOMENDACIONES Y PRÓXIMOS PASOS")
    lines.append("• Para análisis por volumen: 'clientes con más encuestas'")
    lines.append("• Para análisis por cajones: 'mejores clientes por cajones'")
    lines.append("• Para filtros específicos: 'clientes con totalScore > 80'")
    lines.append("• Para búsqueda individual: 'cliente [nombre específico]'")
    lines.append("• Para generar reporte: 'genera pdf'")

    return "\n".join(lines)

def format_single_survey(survey: Dict[str, Any]) -> str:
    if not survey:
        return "🔍 DETALLE DE ENCUESTA\n\nNo se encontró la encuesta solicitada.\n\nRecomendaciones:\n• Verificar el ID o número de encuesta\n• Probar consultas más amplias como 'últimas 5 encuestas'\n• Verificar que la encuesta exista en la base de datos"
    
    lines = []
    lines.append("🔍 DETALLE DE ENCUESTA")
    lines.append("")
    
    # Header with key information
    name = survey.get("name_customer") or survey.get("name") or "—"
    lines.append(f"Cliente: {name}")
    lines.append(f"Número de encuesta: {survey.get('answer_number') or 'N/A'}")
    lines.append(f"Fecha: {survey.get('date') or survey.get('created') or 'N/A'}")
    
    sc = survey.get("totalScore")
    lines.append(f"Puntuación total: {sc if sc is not None else 'N/A'}")
    
    # Additional metadata
    category = survey.get("category_customer")
    municipality = survey.get("municipality")
    agent = survey.get("id_agent")
    
    if category:
        lines.append(f"Categoría del cliente: {category}")
    if municipality:
        lines.append(f"Municipio: {municipality}")
    if agent:
        lines.append(f"Agente: {agent}")
    
    lines.append("")
    lines.append("MÉTRICAS CLAVE")
    
    # Extract and categorize key metrics
    key_metrics = {
        "Productos": [],
        "Planometría": [],
        "Navegación": [],
        "Material POP": [],
        "Cajones/Estantes": [],
        "Observaciones": []
    }
    
    for f in (survey.get("fields") or []):
        q = (f.get("question") or "").lower()
        a = f.get("answer")
        
        if not a or (isinstance(a, str) and not a.strip()):
            continue
            
        # Categorize questions
        if "producto" in q or "disponibilidad" in q or "marque los productos" in q:
            key_metrics["Productos"].append((f.get("question"), a))
        elif "planometría" in q or "planometria" in q:
            key_metrics["Planometría"].append((f.get("question"), a))
        elif "navegación" in q or "navegacion" in q:
            key_metrics["Navegación"].append((f.get("question"), a))
        elif "pop" in q or "afiche" in q or "material" in q:
            key_metrics["Material POP"].append((f.get("question"), a))
        elif "cajón" in q or "cajon" in q or "cajones" in q or "estante" in q:
            key_metrics["Cajones/Estantes"].append((f.get("question"), a))
        elif "observ" in q:
            key_metrics["Observaciones"].append((f.get("question"), a))
    
    # Display categorized metrics
    for category, items in key_metrics.items():
        if items:
            lines.append(f"")
            lines.append(f"{category}:")
            for question, answer in items[:5]:  # Limit to 5 items per category
                if isinstance(answer, list):
                    answer_str = ", ".join(str(x) for x in answer[:4]) + ("..." if len(answer) > 4 else "")
                else:
                    answer_str = str(answer)
                lines.append(f"• {question}: {answer_str}")
    
    # Show remaining fields (non-categorized)
    remaining_fields = []
    for f in (survey.get("fields") or []):
        q = (f.get("question") or "").lower()
        a = f.get("answer")
        
        # Skip if already categorized or empty
        if not a or (isinstance(a, str) and not a.strip()):
            continue
            
        categorized = False
        for category in key_metrics.keys():
            if any(keyword in q for keyword in ["producto", "disponibilidad", "planometría", "planometria", "navegación", "navegacion", "pop", "afiche", "material", "cajón", "cajon", "cajones", "estante", "observ"]):
                categorized = True
                break
                
        if not categorized:
            remaining_fields.append((f.get("question"), a))
    
    if remaining_fields:
        lines.append("")
        lines.append("OTROS CAMPOS")
        for question, answer in remaining_fields[:10]:  # Limit to 10 additional fields
            if isinstance(answer, list):
                answer_str = ", ".join(str(x) for x in answer[:3]) + ("..." if len(answer) > 3 else "")
            else:
                answer_str = str(answer)
            lines.append(f"• {question}: {answer_str}")
    
    # Photos
    if survey.get("photos"):
        lines.append("")
        lines.append("FOTOS")
        lines.append(", ".join(str(x) for x in (survey.get("photos") or [])[:6]))
    
    lines.append("")
    lines.append("PRÓXIMOS PASOS")
    lines.append("• Para comparar con otras encuestas: 'encuestas similares'")
    lines.append("• Para análisis del cliente: 'cliente [nombre]'")
    lines.append("• Para generar reporte: 'genera pdf'")
    
    return "\n".join(lines)

# -----------------------------
# LLM formatting helpers
# -----------------------------
def format_llm_readable(text: str, max_line_length: int = 120) -> str:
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

def refine_executive_summary_llm(conversational_text: str, query_text: str, max_chars: int = 1200) -> str:
    if llm is None:
        return format_llm_readable(conversational_text)

    prompt = f"""
Eres un asistente que convierte un resumen técnico en un Resumen Ejecutivo atractivo para un gerente.
Entrada: un resumen en lenguaje natural (puede ser largo). Reescríbelo en español, profesional y comercial, máximo {max_chars} caracteres.
Formato:
- Primer párrafo: insight principal (1-2 líneas)
- Segundo párrafo: métricas clave (promedio, máximo, periodo)
- Bloque de 2-3 recomendaciones accionables, cada una empezando con "•"
- Limita mención de productos a 3-4 principales
- No JSON, ni tablas largas, lenguaje claro y directo

Consulta original: "{query_text}"
Resumen técnico:
\"\"\"{conversational_text}\"\"\"
Devuelve solo el texto final del Resumen Ejecutivo.
"""
    try:
        response = llm.generate([[HumanMessage(content=prompt)]])
        llm_text = response.generations[0][0].text
        llm_text = re.sub(r"^```(?:json|text)?\s*|\s*```$", "", llm_text, flags=re.IGNORECASE).strip()
        llm_text = llm_text[:max_chars]
        return format_llm_readable(llm_text)
    except Exception as e:
        if VERBOSE:
            print("LLM refine error:", e)
        return format_llm_readable(conversational_text)

# -----------------------------
# Conversational formatter (usa intent si está)
# -----------------------------
def conversational_format(response_obj: Dict[str, Any], user_input: str) -> str:
    # If step returned conversational (preconstructed)
    if "conversational" in response_obj:
        out = response_obj["conversational"]
        meta = response_obj.get("meta")
        if meta:
            if isinstance(meta, dict):
                meta_text = "\n\nDetalles técnicos:\n" + json.dumps(meta, indent=2, default=str)
            else:
                meta_text = "\n\n" + str(meta)
        else:
            meta_text = ""
        return f"{out}{meta_text}"

    if "error" in response_obj:
        return f"Uy — ocurrió un error: {response_obj['error']}\nSi quieres, prueba con 'ayuda' para ejemplos."

    # mcp_result handling with intent
    if "mcp_result" in response_obj:
        mr = response_obj["mcp_result"]
        intent = response_obj.get("intent") or (mr.get("_intent") if isinstance(mr, dict) else None)

        items = None
        if isinstance(mr, dict):
            items = mr.get("items") or mr.get("results") or mr.get("data") or mr.get("surveys")
            # fallback: find first list value
            if items is None and isinstance(mr.get("ok"), bool) and "items" not in mr:
                for v in mr.values():
                    if isinstance(v, list):
                        items = v
                        break
        if items is None and isinstance(mr, list):
            items = mr

        if not items:
            note = mr.get("note") if isinstance(mr, dict) else None
            # give a user-friendly suggestion if empty
            return (
                "🔍 **NO SE ENCONTRARON RESULTADOS**\n\n"
                "No se encontraron datos que coincidan con los criterios de búsqueda.\n\n"
                "**Posibles causas:**\n"
                "• Los filtros aplicados son demasiado específicos\n"
                "• No hay datos disponibles para el período solicitado\n"
                "• Los criterios de búsqueda no coinciden con el formato de datos\n\n"
                "**💡 RECOMENDACIONES PARA OBTENER RESULTADOS:**\n"
                "1. **Ampliar criterios de búsqueda:**\n"
                "   • 'últimas 50 encuestas'\n"
                "   • 'mejores encuestas de 2025'\n"
                "   • 'todas las encuestas de septiembre'\n\n"
                "2. **Buscar por productos específicos:**\n"
                "   • 'productos que contengan SENSODYNE'\n"
                "   • 'encuestas con disponibilidad de PARODONTAX'\n"
                "   • 'productos más frecuentes'\n\n"
                "3. **Análisis por clientes:**\n"
                "   • 'mejores clientes'\n"
                "   • 'clientes con más encuestas'\n"
                "   • 'clientes master'\n\n"
                "4. **Consultas por puntuación:**\n"
                "   • 'encuestas con totalScore > 80'\n"
                "   • 'peores encuestas'\n"
                "   • 'distribución de puntuaciones'\n\n"
                "**¿Necesitas ayuda específica?** Escribe 'ayuda' para ver más ejemplos o describe qué información necesitas encontrar."
            )

        # Decide presentation based on intent or size
        if response_obj.get("intent") == "aggregate_clients" or intent == "aggregate_clients":
            return summarize_customers_from_surveys(items, top_n=10)
        if response_obj.get("intent") == "best_client" or intent == "best_client":
            try:
                items_sorted = sorted(items, key=lambda x: (-(x.get("totalScore") or 0)))
            except Exception:
                items_sorted = items
            return summarize_customers_from_surveys(items_sorted[:50], top_n=5)

        # If only one survey returned -> detailed single survey
        if isinstance(items, list) and len(items) == 1:
            return format_single_survey(items[0])

        # Default: multiple surveys -> summary with readable formatting
        try:
            return summarize_surveys(items)
        except Exception as e:
            return "Resumen fallido: mostrando JSON bruto.\n\n" + json.dumps(mr, indent=2, default=str)

    # If we got a 'results' object (Mongo fallback)
    if "results" in response_obj:
        results = response_obj["results"]
        if not results:
            return "No obtuve resultados de Mongo para esa consulta."
        try:
            return summarize_surveys(results)
        except Exception:
            return "No pude resumir los resultados; aquí está el JSON:\n\n" + json.dumps(results, indent=2, default=str)

    return "He ejecutado la consulta. Aquí tienes el resultado:\n\n" + json.dumps(response_obj, indent=2, default=str)

# -----------------------------
# HELP text
# -----------------------------
HELP = """
✨ AYUDA RÁPIDA

Prioridad:
1) Intento construir la consulta localmente (sin gastar tokens).
2) Si no puedo inferirla con seguridad, uso el LLM (si está configurado) para generar el payload.
3) Primero intento ejecutar MCP (ahorrar tokens). Si falla, caigo a Mongo.

Ejemplos:
- "mejor encuesta de septiembre 2025"
- "peor encuesta de septiembre 2025"
- "últimas 5 encuestas"
- "encuestas con totalScore > 80"
- "encuestas donde 'Disponibilidad' contenga 'SENSODYNE' en septiembre 2024"
- "mejores clientes de 2025"
- "clientes con más cajones"
- "clientes master"
- "clientes de nombre específico"

Comandos:
- "genera pdf" o "exporta pdf" -> genera un PDF de la última respuesta, lo envía por email y lo sube a Drive (si config. credenciales)
- "record: <texto>"  -> guarda en memoria local.
- "forget: N" -> borra la entrada N (ver índices con 'show memory').
- "show memory"
"""

# Track last results for PDF
last_raw = None
last_conversational = None
last_query_text = None

# -----------------------------
# Main loop (CLI)
# -----------------------------
def main_loop():
    global last_raw, last_conversational, last_query_text
    print("Bot listo. Escribe 'ayuda' para ejemplos. Escribe 'salir' para terminar.")
    while True:
        try:
            ui = input("Tú: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBot: Hasta luego")
            break
        if not ui:
            continue
        if ui.lower() in ("salir", "exit", "quit"):
            print("Bot: Hasta luego 👋")
            break
        if ui.lower() in ("help", "ayuda"):
            print(HELP)
            continue

        # memory preference capture
        if re.search(r"(recuerda|remember|from now on|preferir|prefer)", ui, re.IGNORECASE):
            m = re.search(r"(recuerda|remember|from now on|preferir|prefer)\s*[:\-]?\s*(.*)", ui, re.IGNORECASE)
            if m:
                pref = m.group(2).strip()
                if pref:
                    memory["prefs"]["last_pref"] = pref
                    save_memory(memory)
                    print("Bot: Perfecto — lo tendré en cuenta. →", pref)
                    continue

        # Generate PDF commands (use last results)
        if ui.lower().startswith(("genera pdf", "exporta pdf", "genera reporte", "exporta reporte")):
            if last_raw is None or last_conversational is None:
                print("Bot: No hay resultado previo para convertir en PDF. Ejecuta una consulta primero.")
                continue

            executive_summary = last_conversational
            try:
                executive_summary = refine_executive_summary_llm(last_conversational, last_query_text or "(consulta anterior)")
            except Exception as e:
                if VERBOSE:
                    print("Error refining exec summary:", e)
                executive_summary = last_conversational

            ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"reporte_{ts}.pdf"

            if pdf_report is None:
                print("Bot (Error): pdf_report no disponible. Instala reportlab y coloca pdf_report.py en el mismo directorio.")
                continue

            try:
                pdf_path = pdf_report.generate_pdf_from_data(
                    query_text=last_query_text or "(consulta anterior)",
                    executive_summary=executive_summary,
                    conversational_text=last_conversational,
                    raw_response=last_raw,
                    filename=filename,
                    include_raw=False,
                    bullet_char="•",
                    out_dir=OUTPUT_DIR
                )
                print(f"Bot: PDF generado localmente: {pdf_path}")
            except Exception as e:
                print("Bot (Error al generar PDF):", str(e))
                continue

            # Email
            if SMTP_USER and SMTP_PASSWORD and send_email_smtp is not None:
                try:
                    subject = f"Reporte: {last_query_text or 'consulta'}"
                    body = "Adjunto encontrarás el reporte solicitado. Saludos."
                    send_email_smtp(
                        smtp_server=SMTP_SERVER,
                        smtp_port=SMTP_PORT,
                        smtp_user=SMTP_USER,
                        smtp_password=SMTP_PASSWORD,
                        sender=SMTP_USER,
                        recipient=RECIPIENT_EMAIL,
                        subject=subject,
                        body_text=body,
                        attachment_path=pdf_path
                    )
                    print(f"Bot: PDF enviado por email a {RECIPIENT_EMAIL}")
                except Exception as e:
                    print("Bot (Error al enviar email):", str(e))
            else:
                print("Bot: SMTP no configurado o helper no disponible. No se envió email.")

            # Drive upload
            if SERVICE_ACCOUNT_FILE and DRIVE_FOLDER_ID and upload_file_to_drive is not None:
                try:
                    upload_info = upload_file_to_drive(SERVICE_ACCOUNT_FILE, pdf_path, DRIVE_FOLDER_ID)
                    web_link = upload_info.get("webViewLink") or f"https://drive.google.com/file/d/{upload_info.get('id')}/view"
                    print("Bot: PDF subido a Google Drive:", web_link)
                except Exception as e:
                    print("Bot (Error subida Drive):", str(e))
            else:
                print("Bot: Drive no configurado o helper no disponible. No se subió a Google Drive.")

            continue

        # Normal query: decide & execute
        try:
            raw_out = decide_and_execute(ui)
        except Exception as e:
            print("Bot (Error):", str(e))
            continue

        last_raw = raw_out
        last_query_text = ui

        try:
            conv = conversational_format(raw_out, ui)
            last_conversational = conv
            print("\nBot: " + conv + "\n")
        except Exception as e:
            print("Bot: (Error al formatear respuesta conversacional) — mostrando raw output.\n")
            print(json.dumps(raw_out, indent=2, default=str))

if __name__ == "__main__":
    main_loop()
