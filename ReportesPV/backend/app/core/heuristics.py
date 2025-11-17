"""
Heuristics module for building MCP payloads from natural language
"""
import re
from datetime import datetime
from typing import Optional, Dict, Any

from app.utils.helpers import parse_month_year, log_verbose
from config import settings


class HeuristicsEngine:
    """Engine for building MCP payloads using local heuristics"""
    
    def __init__(self):
        self.months = {
            "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
            "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
            "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
            "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
            "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
        }
    
    def build_mcp_payload_local(self, user_input: str) -> Optional[Dict[str, Any]]:
        """Build MCP payload using local heuristics"""
        ui = user_input.strip()
        ui_low = ui.lower()
        month, year = parse_month_year(ui)
        
        # Prioritize recent years (2025, then 2024) for all queries
        # But don't override explicit month filters
        if year is None:
            # Default to 2025 if available, otherwise 2024
            year = 2025
        
        log_verbose(f"Building payload for: '{ui}' (month={month}, year={year})")
        
        # Customer queries
        if re.search(r"\b(cliente|clientes)\b", ui_low):
            return self._handle_customer_queries(ui_low, month, year)
        
        # Survey queries by score
        if re.search(r"\b(mejor|top|highest|best)\b", ui_low) and ("encuesta" in ui_low or "survey" in ui_low or "totalscore" in ui_low or "total score" in ui_low):
            return self._handle_best_surveys(month, year)
        
        if re.search(r"\b(peor|worst|lowest)\b", ui_low) and ("encuesta" in ui_low or "survey" in ui_low or "totalscore" in ui_low or "total score" in ui_low):
            return self._handle_worst_surveys(month, year)
        
        # Latest surveys
        m = re.search(r"(?:últim(?:as|os|a)?|last)\s*(\d{1,3})", ui_low)
        if m:
            n = int(m.group(1))
            return {
                "tool": "list_surveys",
                "payload": {
                    "limit": n,
                    "sort": {"date": -1},
                    "top_level_filter": {"year": {"$in": [2025, 2024]}}
                }
            }
        
        # Score comparisons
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
            if month is not None:
                top_level["month"] = month
            
            return {
                "tool": "list_surveys",
                "payload": {
                    "top_level_filter": top_level,
                    "limit": 50,
                    "sort": {"totalScore": -1}
                }
            }
        
        # Question and answer search
        m2 = re.search(r"(?:donde|where|pregunta|question)\s*['\"]?([^'\":]{3,80})['\"]?\s*(?:contenga|contiene|contains|contain|con)\s*['\"]?([^'\":]{2,80})['\"]?", ui, re.IGNORECASE)
        if m2:
            question_sub = m2.group(1).strip()
            answer_sub = m2.group(2).strip()
            payload = {
                "question": {
                    "question_contains": question_sub,
                    "answer_contains": answer_sub
                },
                "limit": 50
            }
            
            if month is not None and year is not None:
                start = datetime(year, month, 1).isoformat()
                if month == 12:
                    end = datetime(year + 1, 1, 1).isoformat()
                else:
                    end = datetime(year, month + 1, 1).isoformat()
                payload["timeframe"] = {"on": "date", "start": start, "end": end}
            
            return {"tool": "list_by_question", "payload": payload}
        
        return None
    
    def _handle_customer_queries(self, ui_low: str, month: Optional[int], year: Optional[int]) -> Optional[Dict[str, Any]]:
        """Handle customer-specific queries"""
        
        # "mejor cliente" -> use list_surveys to get customer performance data
        if re.search(r"\b(mejor|top|top 1|top1|número 1|#1)\b", ui_low):
            top_level = {"totalScore": {"$exists": True, "$ne": None}}
            
            if month is not None:
                top_level["month"] = month
                if year is None:
                    top_level["year"] = {"$in": [2025, 2024]}
                else:
                    top_level["year"] = year
            else:
                top_level["year"] = {"$in": [2025, 2024]}
            
            return {
                "tool": "list_surveys",
                "payload": {
                    "top_level_filter": top_level,
                    "limit": 50,
                    "sort": {"totalScore": -1}
                },
                "intent": "best_client"
            }
        
        # "mejores clientes" -> aggregate customer performance
        if (re.search(r"\b(mejores|top clientes|top|mis mejores)\b", ui_low) or
            re.search(r"clientes.*\b(mejores|top)\b", ui_low) or
            re.search(r"mis\s+mejores\s+\d+\s+clientes", ui_low) or
            re.search(r"los\s+mejores\s+\d+\s+clientes", ui_low)):
            
            top_level = {"totalScore": {"$exists": True, "$ne": None}}
            
            if month is not None:
                top_level["month"] = month
                if year is None:
                    top_level["year"] = {"$in": [2025, 2024]}
                else:
                    top_level["year"] = year
            else:
                top_level["year"] = {"$in": [2025, 2024]}
            
            return {
                "tool": "list_surveys",
                "payload": {
                    "top_level_filter": top_level,
                    "limit": 200,
                    "sort": {"totalScore": -1}
                },
                "intent": "aggregate_clients"
            }
        
        # "clientes con más cajones"
        if re.search(r"\b(cajones|cajón|cajon)\b", ui_low) and re.search(r"\b(más|mayor|max|top|mejores)\b", ui_low):
            payload = {
                "question": {"question_contains": "cajón", "answer_contains": ""},
                "limit": 50,
                "sort": {"totalScore": -1}
            }
            
            if month is not None:
                payload["month"] = month
            if year is not None:
                payload["year"] = year
            
            return {"tool": "list_by_question", "payload": payload, "intent": "aggregate_clients"}
        
        # "clientes por categoría"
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
                    
                    if month is not None:
                        payload["month"] = month
                    if year is not None:
                        payload["year"] = year
                    
                    return {
                        "tool": "list_customers",
                        "payload": payload,
                        "intent": "customers_by_category"
                    }
        
        # "clientes de <name>"
        m_client = re.search(r"clientes? de\s+([a-z0-9\-_ ]{3,80})", ui_low)
        if m_client:
            nameq = m_client.group(1).strip()
            payload = {
                "filter": {"name": {"$regex": nameq, "$options": "i"}},
                "limit": 50
            }
            return {"tool": "list_customers", "payload": payload, "intent": "customers_by_name"}
        
        # "todos los clientes"
        if re.search(r"\b(todos|listar|mostrar)\s+clientes\b", ui_low):
            payload = {"limit": 100}
            
            if month is not None:
                payload["month"] = month
            if year is not None:
                payload["year"] = year
            
            return {"tool": "list_customers", "payload": payload, "intent": "list_all_customers"}
        
        return None
    
    def _handle_best_surveys(self, month: Optional[int], year: Optional[int]) -> Dict[str, Any]:
        """Handle best survey queries"""
        top_level = {"totalScore": {"$exists": True, "$ne": None}, "year": {"$in": [2025, 2024]}}
        
        if month is not None:
            top_level["month"] = month
        
        return {
            "tool": "list_surveys",
            "payload": {
                "top_level_filter": top_level,
                "limit": 5,
                "sort": {"totalScore": -1}
            }
        }
    
    def _handle_worst_surveys(self, month: Optional[int], year: Optional[int]) -> Dict[str, Any]:
        """Handle worst survey queries"""
        top_level = {"totalScore": {"$exists": True, "$ne": None}, "year": {"$in": [2025, 2024]}}
        
        if month is not None:
            top_level["month"] = month
        
        return {
            "tool": "list_surveys",
            "payload": {
                "top_level_filter": top_level,
                "limit": 5,
                "sort": {"totalScore": 1}
            }
        }


# Global heuristics engine instance
heuristics_engine = HeuristicsEngine()