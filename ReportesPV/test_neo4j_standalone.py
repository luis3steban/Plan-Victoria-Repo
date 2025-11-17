#!/usr/bin/env python3
"""
Standalone test for Neo4j service without loading full app config
"""
import sys
import os
from neo4j import GraphDatabase
from datetime import datetime
import uuid

class StandaloneNeo4jService:
    """Standalone version of Neo4jService for testing"""
    
    def __init__(self, uri="bolt://localhost:7687", user="neo4j", password="password"):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        print("[OK] Neo4j driver initialized")
    
    def create_session(self, title="Nueva conversación"):
        """Create a new chat session"""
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
    
    def add_message(self, session_id, content, role="user"):
        """Add a message to a session"""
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
    
    def get_session(self, session_id):
        """Get a specific session with its messages"""
        query = """
        MATCH (s:Session {id: $session_id})
        OPTIONAL MATCH (s)-[:HAS_MESSAGE]->(m:Message)
        WITH s, m
        ORDER BY m.timestamp ASC
        RETURN s, COLLECT(m) as messages
        """
        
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
    
    def create_memory(self, session_id, content, memory_type="fact"):
        """Create a memory node linked to a session"""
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
    
    def get_memories(self, session_id):
        """Get all memories for a session"""
        query = """
        MATCH (s:Session {id: $session_id})-[:HAS_MEMORY]->(m:Memory)
        RETURN m
        ORDER BY m.timestamp DESC
        """
        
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
    
    def delete_session(self, session_id):
        """Delete a session and all its messages"""
        query = """
        MATCH (s:Session {id: $session_id})
        OPTIONAL MATCH (s)-[:HAS_MESSAGE]->(m:Message)
        DETACH DELETE s, m
        """
        
        with self.driver.session() as session:
            session.run(query, session_id=session_id)
            return True
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()

def test_standalone_neo4j():
    """Test the standalone Neo4j service"""
    print("Testing standalone Neo4j service...")
    
    try:
        service = StandaloneNeo4jService()
        
        # Test session creation
        session = service.create_session("Standalone Test Session")
        print(f" Session created: {session['id']}")
        
        # Test message addition
        message = service.add_message(session['id'], "Test message from standalone service", "user")
        print(f" Message added: {message['id']}")
        
        # Test session retrieval
        retrieved_session = service.get_session(session['id'])
        print(f" Session retrieved with {len(retrieved_session['messages'])} messages")
        
        # Test memory creation
        memory = service.create_memory(session['id'], "Test memory from standalone service", "fact")
        print(f" Memory created: {memory['id']}")
        
        # Test memory retrieval
        memories = service.get_memories(session['id'])
        print(f" Memories retrieved: {len(memories)}")
        
        # Test session deletion
        success = service.delete_session(session['id'])
        print(f" Session deleted: {success}")
        
        service.close()
        print("\n Standalone Neo4j service test passed!")
        return True
        
    except Exception as e:
        print(f" Standalone Neo4j service test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_standalone_neo4j()
    sys.exit(0 if success else 1)