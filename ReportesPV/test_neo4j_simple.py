#!/usr/bin/env python3
"""
Simple test script to verify Neo4j implementation
"""
import sys
import os
from neo4j import GraphDatabase

def test_neo4j_connection():
    """Test basic Neo4j connection directly"""
    print("Testing Neo4j connection directly...")
    
    # Neo4j connection details from docker-compose
    uri = "bolt://localhost:7687"
    user = "neo4j"
    password = "password"
    
    try:
        # Test direct connection
        driver = GraphDatabase.driver(uri, auth=(user, password))
        
        with driver.session() as session:
            # Test basic query
            result = session.run("RETURN 1 as test")
            record = result.single()
            if record["test"] == 1:
                print(" Successfully connected to Neo4j")
            else:
                print(" Connection test failed")
                return False
            
            # Test creating a node
            session_id = "test-session-123"
            result = session.run("""
                CREATE (s:Session {id: $session_id, title: 'Test Session'})
                RETURN s
            """, session_id=session_id)
            
            node = result.single()[0]
            if node["id"] == session_id:
                print(" Successfully created session node")
            else:
                print(" Failed to create session node")
                return False
            
            # Test retrieving the node
            result = session.run("""
                MATCH (s:Session {id: $session_id})
                RETURN s
            """, session_id=session_id)
            
            retrieved_node = result.single()[0]
            if retrieved_node["id"] == session_id:
                print(" Successfully retrieved session node")
            else:
                print(" Failed to retrieve session node")
                return False
            
            # Clean up
            session.run("MATCH (s:Session {id: $session_id}) DETACH DELETE s", session_id=session_id)
            print(" Successfully cleaned up test data")
            
        driver.close()
        print("\n Direct Neo4j connection test passed!")
        return True
        
    except Exception as e:
        print(f" Neo4j connection test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_neo4j_connection()
    sys.exit(0 if success else 1)