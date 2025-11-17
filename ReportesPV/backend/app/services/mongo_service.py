"""
MongoDB service for direct database operations
"""
import json
from typing import Dict, Any, List, Optional
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.cursor import Cursor

from config import settings
from app.utils.helpers import log_verbose


class MongoService:
    """Service for handling MongoDB operations"""
    
    def __init__(self):
        self.client = None
        self.db = None
        self._connect()
    
    def _connect(self) -> None:
        """Connect to MongoDB"""
        try:
            self.client = MongoClient(settings.mongo_uri)
            self.db = self.client[settings.db_name]
            log_verbose(f"Connected to MongoDB: {settings.mongo_uri}")
        except Exception as e:
            log_verbose(f"Failed to connect to MongoDB: {e}")
            raise
    
    def get_collection(self, collection_name: str) -> Collection:
        """Get a MongoDB collection"""
        if collection_name not in settings.allowed_collections:
            collection_name = "answers"
        
        return self.db[collection_name]
    
    def execute_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a MongoDB query"""
        try:
            collection_name = query.get("collection", "answers")
            collection = self.get_collection(collection_name)
            
            filter_query = query.get("filter", {})
            projection = query.get("projection")
            sort = query.get("sort", {})
            limit = int(query.get("limit", 5) or 5)
            
            log_verbose(f"Executing Mongo: collection={collection_name} filter={json.dumps(filter_query, default=str)} sort={json.dumps(sort)} limit={limit}")
            
            # Build query
            cursor = collection.find(filter_query, projection) if projection else collection.find(filter_query)
            
            # Apply sorting
            if isinstance(sort, dict) and sort:
                try:
                    sort_list = [(k, int(v)) for k, v in sort.items()]
                except Exception:
                    sort_list = []
                    for k, v in sort.items():
                        try:
                            sort_list.append((k, int(v)))
                        except:
                            sort_list.append((k, -1 if str(v).lower() in ("desc", "-1") else 1))
                
                if sort_list:
                    cursor = cursor.sort(sort_list)
            
            # Apply limit
            if limit:
                cursor = cursor.limit(limit)
            
            results = list(cursor)
            
            log_verbose(f"Mongo query returned {len(results)} results")
            
            return {"results": results}
            
        except Exception as e:
            log_verbose(f"Mongo query failed: {e}")
            raise Exception(f"Error executing Mongo query: {e}")
    
    def get_customer_data(self, customer_names: List[str]) -> Dict[str, Dict[str, Any]]:
        """Get enhanced customer data for customer names"""
        if not customer_names:
            return {}
        
        try:
            customers_collection = self.get_collection("customers")
            customer_data = {}
            
            # Exact match
            customer_records = customers_collection.find({"name": {"$in": customer_names}})
            
            # Case-insensitive match
            import re
            regex_patterns = [{"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}} for name in customer_names]
            if regex_patterns:
                customer_records_regex = customers_collection.find({"$or": regex_patterns})
                customer_records = list(customer_records) + list(customer_records_regex)
            
            for cust in customer_records:
                name = cust.get("name")
                if name:
                    agent_name = cust.get("name_agent") or cust.get("executive_gsk")
                    municipality = cust.get("municipality")
                    
                    customer_data[name] = {
                        "name_agent": agent_name,
                        "executive_gsk": agent_name,
                        "municipality": municipality
                    }
                    
                    # Also store with normalized key for case-insensitive lookup
                    normalized_name = name.strip().upper()
                    customer_data[normalized_name] = customer_data[name]
            
            return customer_data
            
        except Exception as e:
            log_verbose(f"Failed to get customer data: {e}")
            return {}
    
    def close(self) -> None:
        """Close MongoDB connection"""
        if self.client:
            self.client.close()


# Global MongoDB service instance
mongo_service = MongoService()