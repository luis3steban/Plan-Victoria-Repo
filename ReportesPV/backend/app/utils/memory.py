"""
Memory management utilities
"""
import json
import os
from typing import Dict, Any, List
from datetime import datetime

from config import settings
from app.models.schemas import MemoryEntry, MemoryData
from app.utils.helpers import get_current_timestamp


class MemoryManager:
    """Manages local memory storage"""
    
    def __init__(self, memory_path: str = None):
        self.memory_path = memory_path or settings.memory_path
        self._memory = self._load_memory()
    
    def _load_memory(self) -> MemoryData:
        """Load memory from file"""
        try:
            if os.path.exists(self.memory_path):
                with open(self.memory_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return MemoryData(**data)
        except Exception:
            pass
        return MemoryData()
    
    def _save_memory(self) -> None:
        """Save memory to file"""
        try:
            with open(self.memory_path, "w", encoding="utf-8") as f:
                json.dump(self._memory.dict(), f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    
    def record(self, text: str) -> MemoryEntry:
        """Record a memory entry"""
        entry = MemoryEntry(text=text, when=get_current_timestamp())
        self._memory.notes.append(entry)
        self._save_memory()
        return entry
    
    def forget(self, index: int) -> bool:
        """Remove a memory entry by index"""
        try:
            if index < 0 or index >= len(self._memory.notes):
                return False
            self._memory.notes.pop(index)
            self._save_memory()
            return True
        except Exception:
            return False
    
    def show(self) -> str:
        """Show all memory entries"""
        lines = []
        for i, entry in enumerate(self._memory.notes):
            lines.append(f"{i}: {entry.text} (saved: {entry.when})")
        
        if not lines:
            return "No hay recuerdos guardados."
        return "\n".join(lines)
    
    def set_preference(self, key: str, value: Any) -> None:
        """Set a preference"""
        self._memory.prefs[key] = value
        self._save_memory()
    
    def get_preference(self, key: str, default: Any = None) -> Any:
        """Get a preference"""
        return self._memory.prefs.get(key, default)
    
    def get_all_notes(self) -> List[MemoryEntry]:
        """Get all memory notes"""
        return self._memory.notes.copy()


# Global memory manager instance
memory_manager = MemoryManager()