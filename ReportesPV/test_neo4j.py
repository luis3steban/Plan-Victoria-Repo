#!/usr/bin/env python3
"""
Test script to debug Neo4j connection and service
"""
import sys
import os
import traceback

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

try:
    print("Testing Neo4j service...")
    
    # Import the service
    from app.services.neo4j_service import neo4j_service
    print("✓ Neo4j service imported successfully")
    
    # Test connection
    print("Testing Neo4j connection...")
    try:
        sessions = neo4j_service.get_sessions()
        print(f"✓ Connection successful - Found {len(sessions)} sessions")
        for session in sessions:
            print(f"  - Session: {session['id']} - {session['title']}")
    except Exception as e:
        print(f"✗ Connection failed: {e}")
        traceback.print_exc()
        
except Exception as e:
    print(f"✗ Import failed: {e}")
    traceback.print_exc()