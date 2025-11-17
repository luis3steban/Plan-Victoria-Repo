"""
LLM service for handling OpenAI API calls
"""
from typing import Optional, List, Dict, Any
import os

# Try to import OpenAI
try:
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import HumanMessage
    OPENAI_AVAILABLE = True
except Exception:
    OPENAI_AVAILABLE = False
    ChatOpenAI = None
    HumanMessage = None

from config import settings
from app.utils.helpers import log_verbose, safe_json_loads


class LLMService:
    """Service for handling LLM operations"""
    
    def __init__(self):
        self.llm = None
        self._initialize_llm()
    
    def _initialize_llm(self) -> None:
        """Initialize the LLM if available"""
        if not OPENAI_AVAILABLE:
            log_verbose("OpenAI libraries not available")
            return
        
        if not settings.openai_api_key:
            log_verbose("OpenAI API key not provided")
            return
        
        try:
            # Set API key in environment
            os.environ["OPENAI_API_KEY"] = settings.openai_api_key
            
            self.llm = ChatOpenAI(model_name=settings.openai_model, temperature=0)
            log_verbose(f"Initialized LLM with model: {settings.openai_model}")
            
        except Exception as e:
            log_verbose(f"Failed to initialize LLM: {e}")
            self.llm = None
    
    def is_available(self) -> bool:
        """Check if LLM is available"""
        return self.llm is not None
    
    def generate_payload(self, user_input: str) -> Dict[str, Any]:
        """Generate MCP payload from user input using LLM"""
        if not self.is_available():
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
        
        try:
            response = self.llm.generate([[HumanMessage(content=prompt)]])
            llm_text = response.generations[0][0].text
            return safe_json_loads(llm_text)
            
        except Exception as e:
            log_verbose(f"LLM payload generation failed: {e}")
            raise
    
    def generate_mongo_query(self, user_input: str) -> Dict[str, Any]:
        """Generate MongoDB query from natural language"""
        if not self.is_available():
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
        
        try:
            response = self.llm.generate([[HumanMessage(content=prompt)]])
            llm_text = response.generations[0][0].text
            return safe_json_loads(llm_text)
            
        except Exception as e:
            log_verbose(f"Mongo query generation failed: {e}")
            raise
    
    def refine_executive_summary(self, conversational_text: str, query_text: str, max_chars: int = 1200) -> str:
        """Refine executive summary using LLM"""
        if not self.is_available():
            from app.utils.helpers import format_llm_readable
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
            response = self.llm.generate([[HumanMessage(content=prompt)]])
            import re
            llm_text = response.generations[0][0].text
            llm_text = re.sub(r"^```(?:json|text)?\s*|\s*```$", "", llm_text, flags=re.IGNORECASE).strip()
            llm_text = llm_text[:max_chars]
            
            from app.utils.helpers import format_llm_readable
            return format_llm_readable(llm_text)
            
        except Exception as e:
            log_verbose(f"Executive summary refinement failed: {e}")
            from app.utils.helpers import format_llm_readable
            return format_llm_readable(conversational_text)


# Global LLM service instance
llm_service = LLMService()