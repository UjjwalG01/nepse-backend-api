"""
Phase 4: WebSocket Server for Realtime Updates
Endpoints: /ws/quotes, /ws/predictions
Uses Redis pub/sub for internal event propagation
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from typing import Dict, Set, List
import json
import asyncio
from datetime import datetime

router = APIRouter()

# Connection managers
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}  # symbol -> websockets
    
    async def connect(self, websocket: WebSocket, symbol: str):
        await websocket.accept()
        if symbol not in self.active_connections:
            self.active_connections[symbol] = set()
        self.active_connections[symbol].add(websocket)
    
    def disconnect(self, websocket: WebSocket, symbol: str):
        if symbol in self.active_connections:
            self.active_connections[symbol].discard(websocket)
            if not self.active_connections[symbol]:
                del self.active_connections[symbol]
    
    async def broadcast_to_symbol(self, symbol: str, message: dict):
        """Send message to all subscribers of a symbol"""
        if symbol in self.active_connections:
            disconnected = []
            for conn in self.active_connections[symbol]:
                try:
                    await conn.send_json(message)
                except Exception:
                    disconnected.append(conn)
            # Clean up disconnected clients
            for conn in disconnected:
                self.disconnect(conn, symbol)
    
    async def broadcast_all(self, message: dict):
        """Send message to all connected clients"""
        disconnected = []
        for symbol_set in self.active_connections.values():
            for conn in symbol_set:
                try:
                    await conn.send_json(message)
                except Exception:
                    disconnected.append((conn, list(self.active_connections.keys())[0]))
        
        for conn, sym in disconnected:
            self.disconnect(conn, sym)

# Managers for different channels
quotes_manager = ConnectionManager()
predictions_manager = ConnectionManager()

@router.websocket("/ws/quotes")
async def websocket_quotes(websocket: WebSocket):
    """
    WebSocket endpoint for live price snapshots.
    Client sends: {"type": "subscribe", "symbols": ["NABIL", "NICA"]}
    Server pushes: {"type": "quote", "symbol": "NABIL", "timestamp": "...", "payload": {...}}
    """
    await quotes_manager.connect(websocket, "global")  # Initially connect to global
    
    subscribed_symbols: Set[str] = set()
    
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message.get("type") == "subscribe":
                symbols = message.get("symbols", [])
                subscribed_symbols.update(symbols)
                # Reconnect to specific symbols (simplified: using global for demo)
                await websocket.send_json({
                    "type": "subscribed",
                    "symbols": list(subscribed_symbols),
                    "timestamp": datetime.utcnow().isoformat()
                })
            
            elif message.get("type") == "unsubscribe":
                symbols = message.get("symbols", [])
                subscribed_symbols.difference_update(symbols)
    
    except WebSocketDisconnect:
        quotes_manager.disconnect(websocket, "global")
        # In production: Unsubscribe from Redis channels

@router.websocket("/ws/predictions")
async def websocket_predictions(websocket: WebSocket):
    """
    WebSocket endpoint for pushed prediction updates.
    Client sends: {"type": "subscribe", "symbols": ["NABIL"], "horizon": 5}
    Server pushes: {"type": "prediction", "symbol": "NABIL", "timestamp": "...", "payload": {...}}
    """
    await predictions_manager.connect(websocket, "global")
    
    subscribed_symbols: Set[str] = set()
    horizon = 5
    
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message.get("type") == "subscribe":
                symbols = message.get("symbols", [])
                horizon = message.get("horizon", 5)
                subscribed_symbols.update(symbols)
                
                await websocket.send_json({
                    "type": "subscribed",
                    "symbols": list(subscribed_symbols),
                    "horizon": horizon,
                    "timestamp": datetime.utcnow().isoformat()
                })
                
                # Simulate initial push
                for sym in subscribed_symbols:
                    await websocket.send_json({
                        "type": "prediction",
                        "symbol": sym,
                        "timestamp": datetime.utcnow().isoformat(),
                        "payload": {
                            "direction": "bullish",
                            "confidence": 0.75,
                            "score": 75,
                            "meta": {"model_version": "v0.3-rule-hybrid"}
                        }
                    })
    
    except WebSocketDisconnect:
        predictions_manager.disconnect(websocket, "global")

# Background task simulator (In production: Listen to Redis pub/sub)
async def simulate_price_updates():
    """Simulate incoming price updates and broadcast to subscribers"""
    while True:
        await asyncio.sleep(2)  # Every 2 seconds
        # Mock price update
        update = {
            "type": "quote",
            "symbol": "NABIL",
            "timestamp": datetime.utcnow().isoformat(),
            "payload": {"last_price": 545.0 + (hash(datetime.utcnow().isoformat()) % 100) / 10.0}
        }
        await quotes_manager.broadcast_to_symbol("NABIL", update)

async def simulate_prediction_updates():
    """Simulate prediction updates on ingestion events"""
    while True:
        await asyncio.sleep(10)  # Every 10 seconds
        update = {
            "type": "prediction",
            "symbol": "NABIL",
            "timestamp": datetime.utcnow().isoformat(),
            "payload": {
                "direction": "bullish",
                "confidence": 0.80,
                "score": 80,
                "meta": {"model_version": "v0.3-rule-hybrid", "trigger": "ingestion_event"}
            }
        }
        await predictions_manager.broadcast_to_symbol("NABIL", update)

@router.on_event("startup")
async def start_background_tasks():
    asyncio.create_task(simulate_price_updates())
    asyncio.create_task(simulate_prediction_updates())
