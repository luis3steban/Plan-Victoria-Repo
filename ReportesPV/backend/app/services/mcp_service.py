"""
MCP service for handling MCP tool calls
"""
import json
import requests
from typing import Dict, Any, List

from config import settings
from app.models.schemas import MCPToolSpec
from app.utils.helpers import log_verbose


class MCPService:
    """Service for handling MCP tool calls"""
    
    def __init__(self):
        self.mcp_url = settings.mcp_url
        self.tool_specs = [
            MCPToolSpec(name="get_survey", description="Get a survey by Mongo _id or answer_number."),
            MCPToolSpec(name="list_surveys", description="List surveys by top-level/timeframe/question filters with cursor pagination."),
            MCPToolSpec(name="list_by_question", description="List surveys filtering fields[] by question or answer."),
            MCPToolSpec(name="export_neo4j", description="Export matched surveys to Neo4j."),
            MCPToolSpec(name="rag_docs", description="Build RAG documents from matched surveys."),
            MCPToolSpec(name="list_customers", description="List customers with rich filters and timeframe."),
            MCPToolSpec(name="join_customer_surveys", description="Join customers with surveys.")
        ]
    
    def call(self, tool_name: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Make an MCP tool call"""
        url = f"{self.mcp_url.rstrip('/')}/{tool_name}"
        
        log_verbose(f"MCP CALL {tool_name} payload:\n{json.dumps(payload, indent=2, default=str)}")
        
        try:
            response = requests.post(url, json=payload, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            log_verbose(f"MCP RESPONSE {tool_name}:\n{json.dumps(result, indent=2, default=str)}")
            return result
            
        except requests.exceptions.RequestException as e:
            log_verbose(f"MCP call failed: {e}")
            raise Exception(f"Error calling MCP tool {tool_name}: {e}")
    
    def get_tool_names(self) -> List[str]:
        """Get list of available tool names"""
        return [spec.name for spec in self.tool_specs]
    
    def is_valid_tool(self, tool_name: str) -> bool:
        """Check if tool name is valid"""
        return tool_name in self.get_tool_names()


# Global MCP service instance
mcp_service = MCPService()