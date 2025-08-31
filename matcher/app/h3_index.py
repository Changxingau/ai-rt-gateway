import json
import h3
import httpx
from typing import List, Dict, Any, Tuple
from shapely.geometry import LineString, Point
from shapely.ops import transform
import pyproj
from dataclasses import dataclass


@dataclass
class Segment:
    segment_id: str
    graph_id: str
    geometry: LineString
    h3_cells: List[str]
    attrs: Dict[str, Any]


class H3SegmentIndex:
    """H3-based spatial index for line segments."""
    
    def __init__(self, h3_level: int = 9):
        self.h3_level = h3_level
        self.segments: Dict[str, Segment] = {}
        self.h3_to_segments: Dict[str, List[str]] = {}
        
        # WGS84 to Web Mercator transformer for distance calculations
        self.transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    
    async def load_from_clickhouse(self, clickhouse_url: str, tenant_id: str, domain: str = "rail") -> None:
        """Load segments from ClickHouse."""
        query = """
        SELECT segment_id, graph_id, geom, attrs
        FROM data.topology_segments
        WHERE tenant_id = '{tenant_id}'
          AND domain = '{domain}'
          AND valid_to > now()
        """.format(tenant_id=tenant_id, domain=domain)
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{clickhouse_url}/?query={query}&default_format=JSONEachRow"
            )
            response.raise_for_status()
            
            for line in response.text.strip().split('\n'):
                if not line:
                    continue
                    
                row = json.loads(line)
                await self._add_segment(
                    segment_id=row["segment_id"],
                    graph_id=row["graph_id"],
                    geom_json=row["geom"],
                    attrs=json.loads(row.get("attrs", "{}")),
                )
    
    async def _add_segment(self, segment_id: str, graph_id: str, geom_json: str, attrs: Dict[str, Any]) -> None:
        """Add a segment to the index."""
        try:
            geom_data = json.loads(geom_json)
            if geom_data["type"] != "LineString":
                return
                
            coords = geom_data["coordinates"]
            geometry = LineString(coords)
            
            # Generate H3 cells for the line
            h3_cells = self._line_to_h3_cells(coords)
            
            segment = Segment(
                segment_id=segment_id,
                graph_id=graph_id,
                geometry=geometry,
                h3_cells=h3_cells,
                attrs=attrs,
            )
            
            self.segments[segment_id] = segment
            
            # Update H3 index
            for cell in h3_cells:
                if cell not in self.h3_to_segments:
                    self.h3_to_segments[cell] = []
                self.h3_to_segments[cell].append(segment_id)
                
        except Exception as e:
            print(f"Failed to add segment {segment_id}: {e}")
    
    def _line_to_h3_cells(self, coordinates: List[List[float]]) -> List[str]:
        """Convert LineString coordinates to H3 cells."""
        cells = set()
        
        # Sample points along the line and get their H3 cells
        for i in range(len(coordinates) - 1):
            start = coordinates[i]
            end = coordinates[i + 1]
            
            # Add cells for start and end points
            cells.add(h3.geo_to_h3(start[1], start[0], self.h3_level))
            cells.add(h3.geo_to_h3(end[1], end[0], self.h3_level))
            
            # Sample intermediate points for longer segments
            distance = ((end[0] - start[0])**2 + (end[1] - start[1])**2)**0.5
            if distance > 0.001:  # ~100m at equator
                samples = max(2, int(distance * 1000))  # Sample every ~1m
                for j in range(1, samples):
                    t = j / samples
                    lat = start[1] + t * (end[1] - start[1])
                    lon = start[0] + t * (end[0] - start[0])
                    cells.add(h3.geo_to_h3(lat, lon, self.h3_level))
        
        return list(cells)
    
    def find_candidate_segments(self, lat: float, lon: float, radius_km: float = 0.5) -> List[str]:
        """Find candidate segments near a point using H3 k-ring."""
        center_cell = h3.geo_to_h3(lat, lon, self.h3_level)
        
        # Calculate k-ring size based on radius
        k = max(1, int(radius_km * 2))  # Rough approximation
        
        candidate_segments = set()
        for cell in h3.k_ring(center_cell, k):
            if cell in self.h3_to_segments:
                candidate_segments.update(self.h3_to_segments[cell])
        
        return list(candidate_segments)
    
    def get_segment(self, segment_id: str) -> Segment | None:
        """Get segment by ID."""
        return self.segments.get(segment_id)
    
    def point_to_line_distance(self, point_lat: float, point_lon: float, segment: Segment) -> Tuple[float, float, str]:
        """
        Calculate distance from point to line segment.
        Returns (distance_m, offset_m, direction).
        """
        # Transform to Web Mercator for accurate distance calculation
        point_mercator = self.transformer.transform(point_lon, point_lat)
        line_mercator = transform(self.transformer.transform, segment.geometry)
        
        point_geom = Point(point_mercator)
        
        # Find closest point on line
        closest_point = line_mercator.interpolate(line_mercator.project(point_geom))
        distance_m = point_geom.distance(closest_point)
        
        # Calculate offset along line
        offset_m = line_mercator.project(closest_point)
        
        # Determine direction (simplified - could be enhanced with segment attributes)
        direction = "up"  # Default direction
        if "direction" in segment.attrs:
            direction = segment.attrs["direction"]
        
        return distance_m, offset_m, direction
    
    def get_stats(self) -> Dict[str, Any]:
        """Get index statistics."""
        return {
            "segments_count": len(self.segments),
            "h3_cells_count": len(self.h3_to_segments),
            "h3_level": self.h3_level,
        }