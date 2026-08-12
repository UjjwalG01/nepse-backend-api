"""
Model Registry for AlphaLens NEPSE.
Tracks model versions, metadata, and promotion lifecycle.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
import hashlib
import json
from pydantic import BaseModel, Field


class ModelMetadata(BaseModel):
    """Schema for model registration metadata."""
    model_id: str
    version: str
    training_data_hash: str
    features_hash: str
    hyperparameters: Dict[str, Any]
    metrics: Dict[str, float]
    artifact_uri: str
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    environment: str = "staging"
    status: str = "registered"  # registered, staging, production, archived


class ModelRegistry:
    """In-memory model registry with audit capabilities."""
    
    def __init__(self):
        self._models: Dict[str, ModelMetadata] = {}
        self._promotions: List[Dict] = []
    
    def register(self, metadata: ModelMetadata) -> ModelMetadata:
        """Register a new model version."""
        key = f"{metadata.model_id}:{metadata.version}"
        if key in self._models:
            raise ValueError(f"Model {key} already registered")
        
        self._models[key] = metadata
        return metadata
    
    def promote(self, model_id: str, version: str, environment: str, 
                promoted_by: str) -> ModelMetadata:
        """Promote a model to a new environment."""
        key = f"{model_id}:{version}"
        if key not in self._models:
            raise KeyError(f"Model {key} not found")
        
        model = self._models[key]
        old_env = model.environment
        
        # Update model status
        model.environment = environment
        model.status = "production" if environment == "production" else "staging"
        
        # Record promotion
        self._promotions.append({
            "model_id": model_id,
            "version": version,
            "from_environment": old_env,
            "to_environment": environment,
            "promoted_by": promoted_by,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        return model
    
    def get_production_model(self, model_id: str) -> Optional[ModelMetadata]:
        """Get current production model for given model_id."""
        for key, model in self._models.items():
            if model.model_id == model_id and model.environment == "production":
                return model
        return None
    
    def list_models(self, model_id: Optional[str] = None) -> List[ModelMetadata]:
        """List all models, optionally filtered by model_id."""
        if model_id:
            return [m for m in self._models.values() if m.model_id == model_id]
        return list(self._models.values())
    
    def get_promotion_history(self, model_id: str) -> List[Dict]:
        """Get promotion history for a model."""
        return [p for p in self._promotions if p["model_id"] == model_id]


def compute_data_hash(data_dict: Dict) -> str:
    """Compute SHA256 hash of data dictionary for versioning."""
    serialized = json.dumps(data_dict, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()


# Global registry instance
registry = ModelRegistry()
