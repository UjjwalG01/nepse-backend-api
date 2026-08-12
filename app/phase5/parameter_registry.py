"""
Phase 5: Parameter Registry Service
Manages dynamic metric taxonomies, computed ratios, and feature weights
Supports CRUD, versioning, and audit logs
"""
from datetime import datetime
from typing import Dict, List, Optional, Any
import uuid

# In-memory store (In production: Use PostgreSQL)
PARAMETER_STORE: Dict[str, dict] = {}
AUDIT_LOG: List[dict] = []

class ParameterRegistry:
    """Service for managing parameter definitions with versioning"""
    
    def __init__(self):
        self.store = PARAMETER_STORE
        self.audit_log = AUDIT_LOG
    
    def list_parameters(self, category: Optional[str] = None) -> List[dict]:
        """
        List all parameter definitions with optional category filter.
        
        Args:
            category: Filter by category (fundamentals, momentum, etc.)
        
        Returns:
            List of parameter definitions
        """
        params = list(self.store.values())
        if category:
            params = [p for p in params if p.get("category") == category]
        return params
    
    def create_parameter(self, param_def: dict) -> dict:
        """
        Create a new parameter definition.
        
        Args:
            param_def: Parameter definition dict with id, name, type, etc.
        
        Returns:
            Created parameter with version info
        """
        param_id = param_def.get("id")
        if not param_id:
            raise ValueError("Parameter id is required")
        
        if param_id in self.store:
            raise ValueError(f"Parameter {param_id} already exists")
        
        # Initialize version
        param_def["version"] = 1
        param_def["created_at"] = datetime.utcnow().isoformat()
        param_def["updated_at"] = param_def["created_at"]
        
        self.store[param_id] = param_def
        
        # Audit log
        self._log_audit("CREATE", param_id, param_def)
        
        return param_def
    
    def update_parameter(self, param_id: str, updates: dict) -> dict:
        """
        Update parameter definition or weight (creates new version).
        
        Args:
            param_id: Parameter ID to update
            updates: Fields to update
        
        Returns:
            Updated parameter with incremented version
        """
        if param_id not in self.store:
            raise ValueError(f"Parameter {param_id} not found")
        
        old_version = self.store[param_id].get("version", 1)
        
        # Apply updates
        for key, value in updates.items():
            if key not in ["id", "version", "created_at"]:
                self.store[param_id][key] = value
        
        # Increment version
        self.store[param_id]["version"] = old_version + 1
        self.store[param_id]["updated_at"] = datetime.utcnow().isoformat()
        
        # Audit log
        self._log_audit("UPDATE", param_id, updates, old_version + 1)
        
        return self.store[param_id]
    
    def get_parameter(self, param_id: str) -> Optional[dict]:
        """Get parameter by ID"""
        return self.store.get(param_id)
    
    def delete_parameter(self, param_id: str) -> bool:
        """Delete parameter (soft delete recommended in production)"""
        if param_id in self.store:
            del self.store[param_id]
            self._log_audit("DELETE", param_id, {})
            return True
        return False
    
    def compute_parameter_for_symbol(self, param_id: str, symbol: str, 
                                     expression: Optional[str] = None) -> dict:
        """
        Trigger computation of parameter for a specific symbol.
        
        Args:
            param_id: Parameter ID
            symbol: Stock symbol
            expression: Optional Python/SQL expression for computed params
        
        Returns:
            Computation job info
        """
        if param_id not in self.store:
            raise ValueError(f"Parameter {param_id} not found")
        
        job_id = str(uuid.uuid4())
        
        # In production: Queue job in orchestrator
        return {
            "job_id": job_id,
            "param_id": param_id,
            "symbol": symbol,
            "status": "queued",
            "expression": expression,
            "created_at": datetime.utcnow().isoformat()
        }
    
    def compute_parameter_bulk(self, param_id: str, symbols: List[str]) -> dict:
        """
        Trigger bulk computation for multiple symbols.
        
        Args:
            param_id: Parameter ID
            symbols: List of stock symbols
        
        Returns:
            Bulk computation job info
        """
        if param_id not in self.store:
            raise ValueError(f"Parameter {param_id} not found")
        
        job_id = str(uuid.uuid4())
        
        # In production: Queue bulk job
        return {
            "job_id": job_id,
            "param_id": param_id,
            "symbols_count": len(symbols),
            "symbols_sample": symbols[:10],  # Return sample
            "status": "queued",
            "created_at": datetime.utcnow().isoformat()
        }
    
    def get_audit_log(self, param_id: Optional[str] = None, limit: int = 50) -> List[dict]:
        """
        Get audit log entries.
        
        Args:
            param_id: Filter by parameter ID
            limit: Max entries to return
        
        Returns:
            List of audit log entries
        """
        entries = self.audit_log
        if param_id:
            entries = [e for e in entries if e["param_id"] == param_id]
        return entries[-limit:]
    
    def _log_audit(self, action: str, param_id: str, changes: dict, 
                   version: Optional[int] = None):
        """Add entry to audit log"""
        self.audit_log.append({
            "timestamp": datetime.utcnow().isoformat(),
            "action": action,
            "param_id": param_id,
            "changes": changes,
            "version": version,
            "user": "system"  # In production: Get from auth context
        })


# Singleton instance
registry = ParameterRegistry()


# Convenience functions matching Phase 5 spec
def list_parameters(category: Optional[str] = None) -> List[dict]:
    return registry.list_parameters(category)

def create_parameter(param_def: dict) -> dict:
    return registry.create_parameter(param_def)

def update_parameter(param_id: str, updates: dict) -> dict:
    return registry.update_parameter(param_id, updates)

def compute_parameter_for_symbol(param_id: str, symbol: str) -> dict:
    return registry.compute_parameter_for_symbol(param_id, symbol)

def compute_parameter_bulk(param_id: str, symbols: List[str]) -> dict:
    return registry.compute_parameter_bulk(param_id, symbols)
