"""
Neo4j service for graph-based chat session and memory management
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
import uuid

from neo4j import GraphDatabase
from config import settings
from app.utils.helpers import log_verbose


class Neo4jService:
    """Service for handling Neo4j graph database operations"""
    
    def __init__(self):
        self.driver = None
        # Don't connect during import - connect on first use
    
    def _connect(self) -> None:
        """Connect to Neo4j database"""
        try:
            self.driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password)
            )
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1")
            log_verbose(f"Connected to Neo4j: {settings.neo4j_uri}")
        except Exception as e:
            log_verbose(f"Failed to connect to Neo4j: {e}")
            raise
    
    def _ensure_connected(self) -> None:
        """Ensure connection to Neo4j is established"""
        if self.driver is None:
            self._connect()
    
    def create_session(self, title: str = "Nueva conversación") -> Dict[str, Any]:
        """Create a new chat session"""
        self._ensure_connected()
        session_id = str(uuid.uuid4())
        created_at = datetime.utcnow().isoformat()
        
        query = """
        CREATE (s:Session {
            id: $session_id,
            title: $title,
            created_at: $created_at,
            updated_at: $created_at
        })
        RETURN s
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query,
                    session_id=session_id,
                    title=title,
                    created_at=created_at
                )
                node = result.single()[0]
                
                return {
                    "id": node["id"],
                    "title": node["title"],
                    "created_at": node["created_at"],
                    "updated_at": node["updated_at"]
                }
        except Exception as e:
            log_verbose(f"Failed to create session: {e}")
            raise
    
    def get_sessions(self) -> List[Dict[str, Any]]:
        """Get all chat sessions"""
        self._ensure_connected()
        query = """
        MATCH (s:Session)
        RETURN s
        ORDER BY s.updated_at DESC
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query)
                sessions = []
                
                for record in result:
                    node = record["s"]
                    sessions.append({
                        "id": node["id"],
                        "title": node["title"],
                        "created_at": node["created_at"],
                        "updated_at": node["updated_at"]
                    })
                
                return sessions
        except Exception as e:
            log_verbose(f"Failed to get sessions: {e}")
            return []
    
    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific session with its messages"""
        self._ensure_connected()
        query = """
        MATCH (s:Session {id: $session_id})
        OPTIONAL MATCH (s)-[:HAS_MESSAGE]->(m:Message)
        WITH s, m
        ORDER BY m.timestamp ASC
        RETURN s, COLLECT(m) as messages
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, session_id=session_id)
                record = result.single()
                
                if not record:
                    return None
                
                session_node = record["s"]
                messages = []
                
                for message_node in record["messages"]:
                    if message_node:
                        messages.append({
                            "id": message_node["id"],
                            "content": message_node["content"],
                            "role": message_node["role"],
                            "timestamp": message_node["timestamp"]
                        })
                
                return {
                    "id": session_node["id"],
                    "title": session_node["title"],
                    "created_at": session_node["created_at"],
                    "updated_at": session_node["updated_at"],
                    "messages": messages
                }
        except Exception as e:
            log_verbose(f"Failed to get session: {e}")
            return None
    
    def add_message(self, session_id: str, content: str, role: str = "user") -> Dict[str, Any]:
        """Add a message to a session"""
        self._ensure_connected()
        message_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat()
        
        query = """
        MATCH (s:Session {id: $session_id})
        CREATE (m:Message {
            id: $message_id,
            content: $content,
            role: $role,
            timestamp: $timestamp
        })
        CREATE (s)-[:HAS_MESSAGE]->(m)
        SET s.updated_at = $timestamp
        RETURN m
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query,
                    session_id=session_id,
                    message_id=message_id,
                    content=content,
                    role=role,
                    timestamp=timestamp
                )
                node = result.single()[0]
                
                return {
                    "id": node["id"],
                    "content": node["content"],
                    "role": node["role"],
                    "timestamp": node["timestamp"]
                }
        except Exception as e:
            log_verbose(f"Failed to add message: {e}")
            raise
    
    def update_session_title(self, session_id: str, title: str) -> bool:
        """Update session title"""
        self._ensure_connected()
        query = """
        MATCH (s:Session {id: $session_id})
        SET s.title = $title, s.updated_at = $updated_at
        RETURN s
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query,
                    session_id=session_id,
                    title=title,
                    updated_at=datetime.utcnow().isoformat()
                )
                return result.single() is not None
        except Exception as e:
            log_verbose(f"Failed to update session title: {e}")
            return False
    
    def delete_session(self, session_id: str) -> bool:
        """Delete a session and all its messages"""
        self._ensure_connected()
        query = """
        MATCH (s:Session {id: $session_id})
        OPTIONAL MATCH (s)-[:HAS_MESSAGE]->(m:Message)
        DETACH DELETE s, m
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, session_id=session_id)
                return True
        except Exception as e:
            log_verbose(f"Failed to delete session: {e}")
            return False
    
    def create_memory(self, session_id: str, content: str, memory_type: str = "fact") -> Dict[str, Any]:
        """Create a memory node linked to a session"""
        self._ensure_connected()
        memory_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat()
        
        query = """
        MATCH (s:Session {id: $session_id})
        CREATE (m:Memory {
            id: $memory_id,
            content: $content,
            type: $memory_type,
            timestamp: $timestamp
        })
        CREATE (s)-[:HAS_MEMORY]->(m)
        RETURN m
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query,
                    session_id=session_id,
                    memory_id=memory_id,
                    content=content,
                    memory_type=memory_type,
                    timestamp=timestamp
                )
                node = result.single()[0]
                
                return {
                    "id": node["id"],
                    "content": node["content"],
                    "type": node["type"],
                    "timestamp": node["timestamp"]
                }
        except Exception as e:
            log_verbose(f"Failed to create memory: {e}")
            raise
    
    def get_memories(self, session_id: str) -> List[Dict[str, Any]]:
        """Get all memories for a session"""
        self._ensure_connected()
        query = """
        MATCH (s:Session {id: $session_id})-[:HAS_MEMORY]->(m:Memory)
        RETURN m
        ORDER BY m.timestamp DESC
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, session_id=session_id)
                memories = []
                
                for record in result:
                    node = record["m"]
                    memories.append({
                        "id": node["id"],
                        "content": node["content"],
                        "type": node["type"],
                        "timestamp": node["timestamp"]
                    })
                
                return memories
        except Exception as e:
            log_verbose(f"Failed to get memories: {e}")
            return []
    
    def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory"""
        self._ensure_connected()
        query = """
        MATCH (m:Memory {id: $memory_id})
        DETACH DELETE m
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query, memory_id=memory_id)
                return True
        except Exception as e:
            log_verbose(f"Failed to delete memory: {e}")
            return False
    
    def create_relationship(self, from_node_id: str, to_node_id: str, relationship_type: str, properties: Dict[str, Any] = None) -> bool:
        """Create a relationship between two nodes"""
        self._ensure_connected()
        if properties is None:
            properties = {}
        
        query = f"""
        MATCH (a {{id: $from_id}}), (b {{id: $to_id}})
        CREATE (a)-[r:{relationship_type} $properties]->(b)
        RETURN r
        """
        
        try:
            with self.driver.session() as session:
                result = session.run(query,
                    from_id=from_node_id,
                    to_id=to_node_id,
                    properties=properties
                )
                return result.single() is not None
        except Exception as e:
            log_verbose(f"Failed to create relationship: {e}")
            return False
    
    def close(self) -> None:
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()


# Global Neo4j service instance
neo4j_service = Neo4jService()