#!/usr/bin/env python3
"""
Test script for Neo4j service implementation
"""
import sys
import os

# Set environment variables for proper configuration
os.environ["NEO4J_URI"] = "bolt://localhost:7687"
os.environ["NEO4J_USER"] = "neo4j"
os.environ["NEO4J_PASSWORD"] = "password"

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from app.services.neo4j_service import Neo4jService

def test_neo4j_service():
    """Test the Neo4jService class"""
    print("Testing Neo4jService implementation...")
    
    try:
        # Create service instance
        service = Neo4jService()
        print(" Neo4jService initialized successfully")
        
        # Test session creation
        session = service.create_session("Test Service Session")
        print(f" Session created: {session['id']}")
        
        # Test message addition
        message = service.add_message(session['id'], "Test message from service", "user")
        print(f" Message added: {message['id']}")
        
        # Test session retrieval
        retrieved_session = service.get_session(session['id'])
        print(f" Session retrieved with {len(retrieved_session['messages'])} messages")
        
        # Test memory creation
        memory = service.create_memory(session['id'], "Test memory from service", "fact")
        print(f" Memory created: {memory['id']}")
        
        # Test memory retrieval
        memories = service.get_memories(session['id'])
        print(f" Memories retrieved: {len(memories)}")
        
        # Test session listing
        sessions = service.get_sessions()
        print(f" Total sessions in database: {len(sessions)}")
        
        # Test session title update
        success = service.update_session_title(session['id'], "Updated Test Session")
        print(f" Session title updated: {success}")
        
        # Test session deletion
        success = service.delete_session(session['id'])
        print(f" Session deleted: {success}")
        
        service.close()
        print("\n Neo4jService implementation test passed!")
        return True
        
    except Exception as e:
        print(f" Neo4jService test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_neo4j_service()
    sys.exit(0 if success else 1)