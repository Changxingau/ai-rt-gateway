import math
from typing import Dict, Any, Optional
from .h3_index import H3SegmentIndex


class GeometryMatcher:
    """Matches GPS positions to topology segments."""
    
    def __init__(
        self,
        index: H3SegmentIndex,
        distance_threshold: float = 50.0,
        heading_threshold: float = 45.0,
        confidence_decay: float = 0.1,
    ):
        self.index = index
        self.distance_threshold = distance_threshold
        self.heading_threshold = heading_threshold
        self.confidence_decay = confidence_decay
    
    def match_position(
        self,
        lat: float,
        lon: float,
        heading: Optional[float] = None,
        speed: Optional[float] = None,
        graph_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Match a GPS position to the nearest topology segment.
        
        Returns match result with segment_id, offset_m, direction, confidence.
        """
        # Find candidate segments using H3 index
        candidates = self.index.find_candidate_segments(lat, lon)
        
        if not candidates:
            return None
        
        best_match = None
        best_score = float('inf')
        
        for segment_id in candidates:
            segment = self.index.get_segment(segment_id)
            if not segment:
                continue
            
            # Filter by graph_id if specified
            if graph_id and segment.graph_id != graph_id:
                continue
            
            # Calculate distance to segment
            distance_m, offset_m, direction = self.index.point_to_line_distance(
                lat, lon, segment
            )
            
            # Skip if too far
            if distance_m > self.distance_threshold:
                continue
            
            # Calculate heading consistency if available
            heading_score = 0.0
            if heading is not None:
                segment_heading = self._estimate_segment_heading(segment, offset_m)
                if segment_heading is not None:
                    heading_diff = abs(self._normalize_heading_diff(heading - segment_heading))
                    if heading_diff > self.heading_threshold:
                        continue  # Skip if heading is too different
                    heading_score = heading_diff / self.heading_threshold
            
            # Calculate composite score (lower is better)
            distance_score = distance_m / self.distance_threshold
            composite_score = distance_score + 0.3 * heading_score
            
            if composite_score < best_score:
                best_score = composite_score
                best_match = {
                    "segment_id": segment_id,
                    "graph_id": segment.graph_id,
                    "offset_m": round(offset_m, 1),
                    "direction": direction,
                    "distance_m": round(distance_m, 1),
                    "confidence": self._calculate_confidence(distance_m, heading_score),
                }
        
        return best_match
    
    def _estimate_segment_heading(self, segment, offset_m: float) -> Optional[float]:
        """Estimate heading of segment at given offset."""
        try:
            # Get a small section around the offset point
            line = segment.geometry
            total_length = line.length
            
            if total_length == 0:
                return None
            
            # Normalize offset
            normalized_offset = max(0, min(1, offset_m / total_length))
            
            # Get points slightly before and after
            delta = 0.01  # 1% of line length
            start_offset = max(0, normalized_offset - delta)
            end_offset = min(1, normalized_offset + delta)
            
            start_point = line.interpolate(start_offset, normalized=True)
            end_point = line.interpolate(end_offset, normalized=True)
            
            # Calculate bearing
            dx = end_point.x - start_point.x
            dy = end_point.y - start_point.y
            
            if dx == 0 and dy == 0:
                return None
            
            bearing = math.degrees(math.atan2(dx, dy))
            return (bearing + 360) % 360  # Normalize to 0-360
            
        except Exception:
            return None
    
    def _normalize_heading_diff(self, diff: float) -> float:
        """Normalize heading difference to [-180, 180] range."""
        while diff > 180:
            diff -= 360
        while diff < -180:
            diff += 360
        return diff
    
    def _calculate_confidence(self, distance_m: float, heading_score: float) -> float:
        """Calculate match confidence score (0-1, higher is better)."""
        # Distance-based confidence (exponential decay)
        distance_confidence = math.exp(-distance_m * self.confidence_decay / 10)
        
        # Heading-based confidence
        heading_confidence = 1.0 - heading_score
        
        # Combine confidences
        combined = distance_confidence * 0.7 + heading_confidence * 0.3
        
        return round(max(0.0, min(1.0, combined)), 3)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get matcher statistics."""
        return {
            "distance_threshold": self.distance_threshold,
            "heading_threshold": self.heading_threshold,
            "index_stats": self.index.get_stats(),
        }