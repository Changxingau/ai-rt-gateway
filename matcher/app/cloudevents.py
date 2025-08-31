import json
import time
from datetime import datetime
from typing import Any, Dict
from pydantic import BaseModel


class CloudEvent(BaseModel):
    specversion: str = "1.0"
    id: str
    type: str
    source: str = "ai-rt-matcher"
    time: str
    datacontenttype: str = "application/json"
    data: Dict[str, Any]


def create_state_matched_event(
    tenant_id: str,
    domain: str,
    asset_id: str,
    position_data: Dict[str, Any],
    match_result: Dict[str, Any] | None = None,
) -> CloudEvent:
    """Create a state.matched.v1 CloudEvent."""
    
    # Generate event ID: st-{asset_id}-{epoch_ms}
    epoch_ms = int(time.time() * 1000)
    event_id = f"st-{asset_id}-{epoch_ms}"
    
    # Build event data
    data = {
        "tenant_id": tenant_id,
        "domain": domain,
        "asset_id": asset_id,
        "ts": position_data.get("ts", datetime.utcnow().isoformat() + "Z"),
        "lat": position_data["lat"],
        "lon": position_data["lon"],
        "metrics": {
            "speed": position_data.get("speed", 0.0),
            "heading": position_data.get("heading", 0.0),
        },
        "attrs": position_data.get("attrs", {}),
        "quality": {"confidence": 0.0},
    }
    
    # Add topology matching results if available
    if match_result:
        data.update({
            "graph_id": match_result["graph_id"],
            "segment_id": match_result["segment_id"],
            "offset_m": match_result["offset_m"],
            "direction": match_result["direction"],
        })
        data["quality"]["confidence"] = match_result["confidence"]
    
    return CloudEvent(
        id=event_id,
        type="state.matched.v1",
        time=datetime.utcnow().isoformat() + "Z",
        data=data,
    )


def serialize_cloudevent(event: CloudEvent) -> bytes:
    """Serialize CloudEvent to JSON bytes for Kafka."""
    return json.dumps(event.model_dump()).encode("utf-8")