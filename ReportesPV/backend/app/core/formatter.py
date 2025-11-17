"""
Response formatting and summarization engine
"""
import json
import re
from typing import Any, Dict, List, Optional
from datetime import datetime

from app.services import mongo_service, llm_service
from app.utils.helpers import log_verbose, format_llm_readable
from config import settings


class ResponseFormatter:
    """Handles response formatting and summarization"""
    
    def __init__(self):
        self.month_names = {
            1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
            7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"
        }
    
    def conversational_format(self, response_obj: Dict[str, Any], user_input: str) -> str:
        """Format response in conversational style (exact same logic as CLI)"""
        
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
            
            items = self._extract_items_from_result(mr)
            
            if not items:
                return self._format_no_results_found()
            
            # Decide presentation based on intent or size
            if response_obj.get("intent") == "aggregate_clients" or intent == "aggregate_clients":
                return self.summarize_customers_from_surveys(items, top_n=10)
            
            if response_obj.get("intent") == "best_client" or intent == "best_client":
                try:
                    items_sorted = sorted(items, key=lambda x: (-(x.get("totalScore") or 0)))
                except Exception:
                    items_sorted = items
                return self.summarize_customers_from_surveys(items_sorted[:50], top_n=5)
            
            # If only one survey returned -> detailed single survey
            if isinstance(items, list) and len(items) == 1:
                return self.format_single_survey(items[0])
            
            # Default: multiple surveys -> summary with readable formatting
            try:
                return self.summarize_surveys(items)
            except Exception as e:
                return "Resumen fallido: mostrando JSON bruto.\n\n" + json.dumps(mr, indent=2, default=str)
        
        # If we got a 'results' object (Mongo fallback)
        if "results" in response_obj:
            results = response_obj["results"]
            if not results:
                return self._format_no_results_found()
            try:
                return self.summarize_surveys(results)
            except Exception:
                # Always provide structured response, never raw JSON
                return self._format_fallback_response(results)
        
        # Always provide structured response, never raw JSON
        return self._format_fallback_response(response_obj)
    
    def _extract_items_from_result(self, mr: Any) -> Optional[List[Dict[str, Any]]]:
        """Extract items from MCP result"""
        if isinstance(mr, dict):
            items = mr.get("items") or mr.get("results") or mr.get("data") or mr.get("surveys")
            # fallback: find first list value
            if items is None and isinstance(mr.get("ok"), bool) and "items" not in mr:
                for v in mr.values():
                    if isinstance(v, list):
                        items = v
                        break
            return items
        elif isinstance(mr, list):
            return mr
        return None
    
    def _format_no_results_found(self) -> str:
        """Format no results found message"""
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
    
    def _format_fallback_response(self, data: Any) -> str:
        """Format a fallback response when summarization fails"""
        lines = []
        lines.append("📊 RESUMEN EJECUTIVO")
        lines.append("")
        lines.append("Se encontraron datos pero no se pudo generar un resumen estructurado.")
        lines.append("")
        
        if isinstance(data, list):
            lines.append(f"Total de registros encontrados: {len(data)}")
            lines.append("")
            
            # Show first few items with key fields
            for i, item in enumerate(data[:5]):
                lines.append(f"**Registro {i+1}:**")
                
                # Extract key fields
                name = item.get("name_customer") or item.get("name") or "—"
                score = item.get("totalScore")
                date = item.get("date") or item.get("created")
                category = item.get("category_customer")
                
                if name and name != "—":
                    lines.append(f"• Cliente: {name}")
                if score is not None:
                    lines.append(f"• Puntuación: {score}")
                if date:
                    lines.append(f"• Fecha: {date}")
                if category:
                    lines.append(f"• Categoría: {category}")
                
                # Show key fields from fields array
                fields = item.get("fields", [])
                for field in fields[:3]:
                    question = field.get("question")
                    answer = field.get("answer")
                    if question and answer:
                        if isinstance(answer, list):
                            answer_str = ", ".join(str(x) for x in answer[:3]) + ("..." if len(answer) > 3 else "")
                        else:
                            answer_str = str(answer)
                        lines.append(f"• {question}: {answer_str}")
                
                lines.append("")
            
            if len(data) > 5:
                lines.append(f"... y {len(data) - 5} registros más")
        
        elif isinstance(data, dict):
            # Handle dictionary response
            lines.append("**Datos principales:**")
            for key, value in list(data.items())[:10]:
                if key not in ["_id", "__v", "_ts"]:
                    if isinstance(value, (list, dict)):
                        value_str = f"{len(value) if isinstance(value, list) else 'dict'} elementos"
                    else:
                        value_str = str(value)
                    lines.append(f"• {key}: {value_str}")
        
        lines.append("")
        lines.append("PRÓXIMOS PASOS")
        lines.append("• Para análisis más específico: 'mejores clientes', 'encuestas por categoría'")
        lines.append("• Para generar reporte: 'genera pdf'")
        
        return "\n".join(lines)
    
    def summarize_surveys(self, items: List[Dict[str, Any]]) -> str:
        """Generate comprehensive survey summary (exact same logic as CLI)"""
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
        
        # Get customer data for enhanced information
        customer_names = set()
        for it in items:
            cust_name = it.get("name_customer") or it.get("name") or it.get("name_customer") or "—"
            if cust_name and cust_name != "—":
                customer_names.add(cust_name.strip())
        
        customer_data = mongo_service.get_customer_data(list(customer_names))
        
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
            
            # Enhanced agent performance tracking
            cust_name = it.get("name_customer") or it.get("name") or it.get("name_customer") or "—"
            cust_key = cust_name.strip()
            cust_data = customer_data.get(cust_key) or customer_data.get(cust_key.upper(), {})
            
            agent = cust_data.get("name_agent") or cust_data.get("executive_gsk") or it.get("id_agent") or "No especificado"
            if agent != "No especificado":
                agent = agent.strip().title()
            
            score = it.get("totalScore")
            if agent and isinstance(score, (int, float)):
                if agent not in agent_performance:
                    agent_performance[agent] = {"scores": [], "count": 0}
                agent_performance[agent]["scores"].append(score)
                agent_performance[agent]["count"] += 1
            
            # Enhanced municipality tracking
            municipality = cust_data.get("municipality") or it.get("municipality") or "No especificado"
            if municipality != "No especificado":
                municipality = municipality.strip().title()
            municipality_counts[municipality] = municipality_counts.get(municipality, 0) + 1
            
            # Enhanced customer category tracking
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
                        if len(observa_examples) < 5:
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
        
        # Build the response using the same format as CLI
        return self._build_survey_summary(
            n, months, years, scores, avg_score, max_score, min_score, score_distribution,
            product_counts, planometria_ok, planometria_not, pop_counts, navigation_yes, navigation_no,
            observa_examples, boxes_list, agent_performance, municipality_counts, customer_categories, items
        )
    
    def _build_survey_summary(self, n, months, years, scores, avg_score, max_score, min_score, score_distribution,
                             product_counts, planometria_ok, planometria_not, pop_counts, navigation_yes, navigation_no,
                             observa_examples, boxes_list, agent_performance, municipality_counts, customer_categories, items):
        """Build the survey summary text"""
        
        lines = []
        lines.append("📊 RESUMEN EJECUTIVO")
        lines.append("")
        
        # Header with key metrics
        lines.append(f"Análisis de {n} encuestas")
        if months or years:
            period_parts = []
            if months:
                period_parts.append(", ".join(self.month_names.get(m, str(m)) for m in months))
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
            top_products = sorted(product_counts.items(), key=lambda x: -x[1])[:10]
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
            pop_top = sorted(pop_counts.items(), key=lambda x: -x[1])[:8]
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
            
            agent_ranking.sort(key=lambda x: -x[1])
            for agent, avg_score, count in agent_ranking[:5]:
                lines.append(f"• {agent}: {avg_score} (en {count} encuestas)")
        
        # Customer category analysis
        if customer_categories:
            lines.append("")
            lines.append("DISTRIBUCIÓN POR CATEGORÍA DE CLIENTE")
            for category, count in sorted(customer_categories.items(), key=lambda x: -x[1]):
                percentage = (count / n) * 100
                lines.append(f"• {category}: {count} ({percentage:.1f}%)")
        
        # Enhanced observations
        if observa_examples:
            lines.append("")
            lines.append("OBSERVACIONES DESTACADAS")
            for ex in observa_examples:
                lines.append(f"• {ex if len(ex) < 240 else ex[:237] + '...'}")
        
        # Sample survey detail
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
            
            # Show key business metrics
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
    
    def summarize_customers_from_surveys(self, surveys: List[Dict[str, Any]], top_n: int = 10) -> str:
        """Summarize customers from surveys (exact same logic as CLI)"""
        if not surveys:
            return "👥 ANÁLISIS DE CLIENTES\n\nNo se encontraron datos de clientes para mostrar.\n\nRecomendaciones:\n• Ampliar el rango de búsqueda o criterios\n• Verificar que existan encuestas con información de clientes\n• Probar consultas como 'mejores clientes de 2025'"
        
        # Get customer data for enhanced information
        customer_names = set()
        for s in surveys:
            cust_name = s.get("name_customer") or s.get("name") or s.get("name_customer") or "—"
            if cust_name and cust_name != "—":
                customer_names.add(cust_name.strip())
        
        customer_data = mongo_service.get_customer_data(list(customer_names))
        
        # Aggregate customer data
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
            
            # Enhanced customer tracking
            cust_key = cust.strip()
            cust_data = customer_data.get(cust_key) or customer_data.get(cust_key.upper(), {})
            category = s.get("category_customer") or "No especificado"
            
            # Get municipality with fallback
            municipality = cust_data.get("municipality") or s.get("municipality") or "No especificado"
            if municipality != "No especificado":
                municipality = municipality.strip().title()
            
            # Get agent with fallback
            agent = cust_data.get("name_agent") or cust_data.get("executive_gsk") or s.get("id_agent") or "No especificado"
            if agent != "No especificado":
                agent = agent.strip().title()
            
            customer_categories[category] = customer_categories.get(category, 0) + 1
            customer_municipalities[municipality] = customer_municipalities.get(municipality, 0) + 1
            customer_agents[agent] = customer_agents.get(agent, 0) + 1
            
            entry = agg.get(cust, {
                "count": 0,
                "scores": [],
                "examples": [],
                "categories": set(),
                "municipalities": set(),
                "agents": set(),
                "customer_data": cust_data
            })
            
            entry["count"] += 1
            if isinstance(sc, (int, float)):
                entry["scores"].append(sc)
            entry["categories"].add(category)
            entry["municipalities"].add(municipality)
            entry["agents"].add(agent)
            
            if len(entry["examples"]) < 2:
                entry["examples"].append(s)
            
            agg[cust] = entry
        
        # Rank customers
        rank = []
        for cust, v in agg.items():
            avg = round(sum(v["scores"])/len(v["scores"]), 1) if v["scores"] else None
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
        
        return self._build_customer_summary(rank_sorted, surveys, customer_categories, customer_municipalities, customer_agents)
    
    def _build_customer_summary(self, rank_sorted, surveys, customer_categories, customer_municipalities, customer_agents):
        """Build customer summary text"""
        
        lines = []
        lines.append("👥 ANÁLISIS DE CLIENTES")
        lines.append("")
        lines.append(f"Resumen general: {len(rank_sorted)} cliente(s) representados en {len(surveys)} encuestas")
        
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
        
        # Enhanced detailed analysis
        lines.append("ANÁLISIS DETALLADO DE CLIENTES DESTACADOS")
        lines.append("")
        
        for r in rank_sorted[:3]:
            lines.append(f"{r['customer']}")
            lines.append(f"• Puntuación promedio: {r['avg_score'] if r['avg_score'] else 'N/A'}")
            lines.append(f"• Total encuestas: {r['count']}")
            
            # Show key performance indicators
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
        
        # Agent performance analysis
        if customer_agents:
            lines.append("DESEMPEÑO POR AGENTE")
            top_agents = sorted(customer_agents.items(), key=lambda x: -x[1])[:5]
            for agent, count in top_agents:
                percentage = (count / len(surveys)) * 100
                lines.append(f"• {agent}: {count} encuestas ({percentage:.1f}%)")
            lines.append("")
        
        lines.append("RECOMENDACIONES Y PRÓXIMOS PASOS")
        lines.append("• Para análisis por volumen: 'clientes con más encuestas'")
        lines.append("• Para análisis por cajones: 'mejores clientes por cajones'")
        lines.append("• Para filtros específicos: 'clientes con totalScore > 80'")
        lines.append("• Para búsqueda individual: 'cliente [nombre específico]'")
        lines.append("• Para generar reporte: 'genera pdf'")
        
        return "\n".join(lines)
    
    def format_single_survey(self, survey: Dict[str, Any]) -> str:
        """Format a single survey in detail"""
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
                for question, answer in items[:5]:
                    if isinstance(answer, list):
                        answer_str = ", ".join(str(x) for x in answer[:4]) + ("..." if len(answer) > 4 else "")
                    else:
                        answer_str = str(answer)
                    lines.append(f"• {question}: {answer_str}")
        
        # Show remaining fields
        remaining_fields = []
        for f in (survey.get("fields") or []):
            q = (f.get("question") or "").lower()
            a = f.get("answer")
            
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
            for question, answer in remaining_fields[:10]:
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
    
    def refine_executive_summary_llm(self, conversational_text: str, query_text: str, max_chars: int = 1200) -> str:
        """Refine executive summary using LLM"""
        return llm_service.refine_executive_summary(conversational_text, query_text, max_chars)


# Global response formatter instance
response_formatter = ResponseFormatter()