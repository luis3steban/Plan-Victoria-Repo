"""
Graph-based memory management using Neo4j
"""
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

from config import settings
from app.services.neo4j_service import neo4j_service
from app.utils.helpers import get_current_timestamp, log_verbose


class GraphMemoryManager:
    """Graph-based memory manager using Neo4j"""
    
    def __init__(self):
        self.session_id = None
    
    def set_session(self, session_id: str) -> None:
        """Set the current session for memory operations"""
        self.session_id = session_id
    
    def record(self, text: str, memory_type: str = "fact") -> Dict[str, Any]:
        """Record a memory entry in the graph"""
        if not self.session_id:
            raise ValueError("No session set for memory operations")
        
        try:
            memory = neo4j_service.create_memory(self.session_id, text, memory_type)
            log_verbose(f"Memory recorded: {text}")
            return memory
        except Exception as e:
            log_verbose(f"Failed to record memory: {e}")
            raise
    
    def forget(self, memory_id: str) -> bool:
        """Remove a memory entry by ID"""
        try:
            success = neo4j_service.delete_memory(memory_id)
            if success:
                log_verbose(f"Memory forgotten: {memory_id}")
            return success
        except Exception as e:
            log_verbose(f"Failed to forget memory: {e}")
            return False
    
    def show(self) -> str:
        """Show all memory entries for current session"""
        if not self.session_id:
            return "No session set for memory operations"
        
        try:
            memories = neo4j_service.get_memories(self.session_id)
            lines = []
            
            for i, memory in enumerate(memories):
                lines.append(f"{i}: {memory['content']} (type: {memory['type']}, saved: {memory['timestamp']})")
            
            if not lines:
                return "No hay recuerdos guardados para esta sesión."
            return "\n".join(lines)
        except Exception as e:
            log_verbose(f"Failed to show memories: {e}")
            return f"Error al mostrar recuerdos: {e}"
    
    def set_preference(self, key: str, value: Any) -> None:
        """Set a preference as a memory"""
        if not self.session_id:
            raise ValueError("No session set for memory operations")
        
        preference_text = f"Preferencia: {key} = {value}"
        try:
            neo4j_service.create_memory(self.session_id, preference_text, "preference")
            log_verbose(f"Preference set: {key} = {value}")
        except Exception as e:
            log_verbose(f"Failed to set preference: {e}")
            raise
    
    def get_preference(self, key: str, default: Any = None) -> Any:
        """Get a preference value"""
        if not self.session_id:
            return default
        
        try:
            memories = neo4j_service.get_memories(self.session_id)
            for memory in memories:
                if memory["type"] == "preference" and memory["content"].startswith(f"Preferencia: {key} ="):
                    # Extract value from preference string
                    parts = memory["content"].split(" = ", 1)
                    if len(parts) == 2:
                        return parts[1]
            return default
        except Exception as e:
            log_verbose(f"Failed to get preference: {e}")
            return default
    
    def get_all_memories(self) -> List[Dict[str, Any]]:
        """Get all memory entries for current session"""
        if not self.session_id:
            return []
        
        try:
            return neo4j_service.get_memories(self.session_id)
        except Exception as e:
            log_verbose(f"Failed to get all memories: {e}")
            return []
    
    def search_memories(self, query: str) -> List[Dict[str, Any]]:
        """Search memories by content"""
        if not self.session_id:
            return []
        
        try:
            memories = neo4j_service.get_memories(self.session_id)
            matching_memories = []
            
            for memory in memories:
                if query.lower() in memory["content"].lower():
                    matching_memories.append(memory)
            
            return matching_memories
        except Exception as e:
            log_verbose(f"Failed to search memories: {e}")
            return []
    
    def create_memory_relationship(self, from_memory_id: str, to_memory_id: str, relationship_type: str) -> bool:
        """Create a relationship between two memories"""
        try:
            return neo4j_service.create_relationship(from_memory_id, to_memory_id, relationship_type)
        except Exception as e:
            log_verbose(f"Failed to create memory relationship: {e}")
            return False
    
    def get_related_memories(self, memory_id: str, relationship_type: str = None) -> List[Dict[str, Any]]:
        """Get memories related to a specific memory"""
        if not self.session_id:
            return []
        
        try:
            # This would require a more complex Cypher query
            # For now, return all memories from the same session
            return neo4j_service.get_memories(self.session_id)
        except Exception as e:
            log_verbose(f"Failed to get related memories: {e}")
            return []


# Global graph memory manager instance
graph_memory_manager = GraphMemoryManager()