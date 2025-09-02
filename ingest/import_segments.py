#!/usr/bin/env python3
"""
Import GeoJSON line segments into ClickHouse topology_segments table.
Computes H3 cells for spatial indexing.
"""

import json
import argparse
import httpx
import h3
from datetime import datetime, timezone
from typing import List, Dict, Any


def line_to_h3_cells(coordinates: List[List[float]], h3_level: int = 9) -> List[int]:
    """Convert LineString coordinates to H3 cells."""
    cells = set()
    
    # Sample points along the line and get their H3 cells
    for i in range(len(coordinates) - 1):
        start = coordinates[i]
        end = coordinates[i + 1]
        
        # Add cells for start and end points
        cells.add(h3.latlng_to_cell(start[1], start[0], h3_level))
        cells.add(h3.latlng_to_cell(end[1], end[0], h3_level))
        
        # Sample intermediate points for longer segments
        distance = ((end[0] - start[0])**2 + (end[1] - start[1])**2)**0.5
        if distance > 0.001:  # ~100m at equator
            samples = max(2, int(distance * 1000))  # Sample every ~1m
            for j in range(1, samples):
                t = j / samples
                lat = start[1] + t * (end[1] - start[1])
                lon = start[0] + t * (end[0] - start[0])
                cells.add(h3.latlng_to_cell(lat, lon, h3_level))
    
    # Convert hex strings to integers for ClickHouse UInt64 array
    return [int(cell, 16) for cell in cells]


async def import_geojson(
    geojson_path: str,
    tenant_id: str,
    domain: str,
    graph_id: str,
    clickhouse_url: str = "http://localhost:8123",
    h3_level: int = 9,
) -> None:
    """Import GeoJSON features into ClickHouse."""
    
    print(f"Loading GeoJSON from {geojson_path}")
    
    with open(geojson_path, 'r') as f:
        geojson = json.load(f)
    
    if geojson.get('type') != 'FeatureCollection':
        raise ValueError("GeoJSON must be a FeatureCollection")
    
    features = geojson.get('features', [])
    print(f"Found {len(features)} features")
    
    # Prepare data for insertion
    rows = []
    now = datetime.now(timezone.utc)
    
    for i, feature in enumerate(features):
        if feature.get('geometry', {}).get('type') != 'LineString':
            print(f"Skipping non-LineString feature {i}")
            continue
        
        coordinates = feature['geometry']['coordinates']
        properties = feature.get('properties', {})
        
        # Generate segment ID if not provided
        segment_id = properties.get('id') or properties.get('segment_id') or f"{graph_id}-{i:05d}"
        
        # Compute H3 cells
        h3_cells = line_to_h3_cells(coordinates, h3_level)
        
        row = {
            'tenant_id': tenant_id,
            'domain': domain,
            'graph_id': graph_id,
            'segment_id': segment_id,
            'geom': json.dumps(feature['geometry']),
            'h3_cells': h3_cells,
            'valid_from': now.strftime('%Y-%m-%d %H:%M:%S'),
            'valid_to': '2099-12-31 23:59:59',  # Far future
            'attrs': json.dumps(properties),
        }
        
        rows.append(row)
    
    if not rows:
        print("No valid LineString features found")
        return
    
    print(f"Inserting {len(rows)} segments into ClickHouse...")
    
    # Insert into ClickHouse
    async with httpx.AsyncClient() as client:
        # Use proper ClickHouse HTTP interface
        insert_sql = "INSERT INTO data.topology_segments FORMAT JSONEachRow"
        body = '\n'.join(json.dumps(row) for row in rows)
        
        response = await client.post(
            f"{clickhouse_url}/?query={insert_sql}",
            content=body,
            headers={'Content-Type': 'application/x-ndjson'},
        )
        
        if response.status_code != 200:
            raise Exception(f"ClickHouse insert failed: {response.text}")
    
    print(f"Successfully imported {len(rows)} segments")


def create_sample_geojson(output_path: str) -> None:
    """Create a sample GeoJSON file for testing."""
    
    # Sample railway line segments around London
    features = [
        {
            "type": "Feature",
            "properties": {
                "segment_id": "LNW-00001",
                "name": "Euston to Camden",
                "direction": "up",
                "speed_limit": 60
            },
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [-0.1338, 51.5282],  # Euston
                    [-0.1426, 51.5412],  # Camden
                ]
            }
        },
        {
            "type": "Feature", 
            "properties": {
                "segment_id": "LNW-00002",
                "name": "Camden to Kentish Town",
                "direction": "up",
                "speed_limit": 60
            },
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [-0.1426, 51.5412],  # Camden
                    [-0.1404, 51.5507],  # Kentish Town
                ]
            }
        },
        {
            "type": "Feature",
            "properties": {
                "segment_id": "LNW-00003", 
                "name": "Kentish Town to Gospel Oak",
                "direction": "up",
                "speed_limit": 45
            },
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [-0.1404, 51.5507],  # Kentish Town
                    [-0.1523, 51.5567],  # Gospel Oak
                ]
            }
        }
    ]
    
    geojson = {
        "type": "FeatureCollection",
        "features": features
    }
    
    with open(output_path, 'w') as f:
        json.dump(geojson, f, indent=2)
    
    print(f"Created sample GeoJSON at {output_path}")


async def main():
    parser = argparse.ArgumentParser(description="Import GeoJSON segments to ClickHouse")
    parser.add_argument("--tenant", help="Tenant ID")
    parser.add_argument("--domain", default="rail", help="Domain name")
    parser.add_argument("--graph", help="Graph ID")
    parser.add_argument("--geojson", help="Path to GeoJSON file")
    parser.add_argument("--clickhouse", default="http://localhost:8123", 
                       help="ClickHouse URL")
    parser.add_argument("--h3-level", type=int, default=9, help="H3 resolution level")
    parser.add_argument("--create-sample", help="Create sample GeoJSON file")
    
    args = parser.parse_args()
    
    if args.create_sample:
        create_sample_geojson(args.create_sample)
        return
    
    # For import operations, require tenant, graph, and geojson
    if not args.tenant:
        parser.error("--tenant is required for import operations")
    
    if not args.graph:
        parser.error("--graph is required for import operations")
    
    if not args.geojson:
        parser.error("--geojson is required for import operations")
    
    await import_geojson(
        geojson_path=args.geojson,
        tenant_id=args.tenant,
        domain=args.domain,
        graph_id=args.graph,
        clickhouse_url=args.clickhouse,
        h3_level=args.h3_level,
    )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())