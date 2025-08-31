#!/usr/bin/env python3
"""
Synthetic data generator for raw train location observations.
Publishes to Kafka topic at configurable rate.
"""

import json
import asyncio
import argparse
import time
import random
from datetime import datetime, timezone
from typing import List, Tuple
from aiokafka import AIOKafkaProducer


class TrainSimulator:
    """Simulates train movement along a predefined route."""
    
    def __init__(self, asset_id: str, route: List[Tuple[float, float]], speed_kmh: float = 60):
        self.asset_id = asset_id
        self.route = route  # List of (lat, lon) waypoints
        self.speed_kmh = speed_kmh
        self.speed_ms = speed_kmh / 3.6  # Convert to m/s
        self.position_index = 0
        self.progress = 0.0  # Progress between current and next waypoint
        
        # Calculate distances between waypoints
        self.segment_distances = []
        for i in range(len(route) - 1):
            dist = self._haversine_distance(route[i], route[i + 1])
            self.segment_distances.append(dist)
    
    def _haversine_distance(self, pos1: Tuple[float, float], pos2: Tuple[float, float]) -> float:
        """Calculate distance between two lat/lon points in meters."""
        import math
        
        lat1, lon1 = pos1
        lat2, lon2 = pos2
        
        # Convert to radians
        lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
        
        # Haversine formula
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        r = 6371000  # Earth radius in meters
        
        return c * r
    
    def update(self, dt: float) -> Tuple[float, float, float]:
        """
        Update train position based on elapsed time.
        Returns (lat, lon, heading) with some noise.
        """
        if self.position_index >= len(self.route) - 1:
            # Reached end, restart
            self.position_index = 0
            self.progress = 0.0
        
        # Calculate distance traveled in this time step
        distance_traveled = self.speed_ms * dt
        
        # Move along current segment
        current_segment_distance = self.segment_distances[self.position_index]
        distance_progress = distance_traveled / current_segment_distance
        self.progress += distance_progress
        
        # Check if we've reached the next waypoint
        while self.progress >= 1.0 and self.position_index < len(self.route) - 1:
            self.progress -= 1.0
            self.position_index += 1
            
            if self.position_index < len(self.segment_distances):
                # Adjust progress for new segment
                remaining_distance = (self.progress) * self.segment_distances[self.position_index - 1]
                if self.segment_distances[self.position_index] > 0:
                    self.progress = remaining_distance / self.segment_distances[self.position_index]
        
        # Interpolate position
        if self.position_index >= len(self.route) - 1:
            lat, lon = self.route[-1]
            heading = 0.0
        else:
            start_pos = self.route[self.position_index]
            end_pos = self.route[self.position_index + 1]
            
            lat = start_pos[0] + self.progress * (end_pos[0] - start_pos[0])
            lon = start_pos[1] + self.progress * (end_pos[1] - start_pos[1])
            
            # Calculate heading
            import math
            dlat = end_pos[0] - start_pos[0]
            dlon = end_pos[1] - start_pos[1]
            heading = math.degrees(math.atan2(dlon, dlat))
            heading = (heading + 360) % 360  # Normalize to 0-360
        
        # Add some noise to make it realistic
        lat += random.gauss(0, 0.00001)  # ~1m noise
        lon += random.gauss(0, 0.00001)
        heading += random.gauss(0, 2)  # 2 degree heading noise
        
        return lat, lon, heading


async def generate_observations(
    tenant_id: str,
    domain: str,
    graph_id: str,
    topic: str,
    kafka_brokers: str = "localhost:19092",
    rate_hz: float = 1.0,
    duration_seconds: int = 3600,
) -> None:
    """Generate and publish synthetic train observations."""
    
    # Define sample routes (London area)
    routes = {
        "LNW-001": [
            (51.5282, -0.1338),  # Euston
            (51.5412, -0.1426),  # Camden
            (51.5507, -0.1404),  # Kentish Town
            (51.5567, -0.1523),  # Gospel Oak
            (51.5631, -0.1642),  # Hampstead Heath
        ],
        "LNW-002": [
            (51.5631, -0.1642),  # Hampstead Heath
            (51.5567, -0.1523),  # Gospel Oak
            (51.5507, -0.1404),  # Kentish Town
            (51.5412, -0.1426),  # Camden
            (51.5282, -0.1338),  # Euston
        ],
        "LNW-003": [
            (51.5282, -0.1338),  # Euston
            (51.5154, -0.1235),  # King's Cross
            (51.5074, -0.1278),  # Russell Square
            (51.5014, -0.1419),  # Goodge Street
        ],
    }
    
    # Create train simulators
    simulators = []
    for asset_id, route in routes.items():
        speed = random.uniform(45, 75)  # Random speed between 45-75 km/h
        simulators.append(TrainSimulator(asset_id, route, speed))
    
    # Initialize Kafka producer
    producer = AIOKafkaProducer(
        bootstrap_servers=kafka_brokers.split(','),
        value_serializer=lambda x: json.dumps(x).encode('utf-8'),
    )
    
    await producer.start()
    
    print(f"Starting generator: {len(simulators)} trains, {rate_hz} Hz, {duration_seconds}s")
    print(f"Publishing to topic: {topic}")
    
    try:
        start_time = time.time()
        message_count = 0
        
        while time.time() - start_time < duration_seconds:
            loop_start = time.time()
            
            # Update all trains and generate observations
            for simulator in simulators:
                dt = 1.0 / rate_hz  # Time step
                lat, lon, heading = simulator.update(dt)
                
                # Create observation message
                observation = {
                    "tenant_id": tenant_id,
                    "domain": domain,
                    "asset_id": simulator.asset_id,
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "speed": round(simulator.speed_kmh + random.gauss(0, 2), 1),
                    "heading": round(heading % 360, 1),
                    "graph_id": graph_id,
                }
                
                # Publish to Kafka
                await producer.send(
                    topic,
                    value=observation,
                    key=simulator.asset_id.encode('utf-8'),
                )
                
                message_count += 1
            
            # Sleep to maintain rate
            elapsed = time.time() - loop_start
            sleep_time = (1.0 / rate_hz) - elapsed
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
            
            # Progress update
            if message_count % (len(simulators) * 10) == 0:
                elapsed_total = time.time() - start_time
                rate_actual = message_count / elapsed_total
                print(f"Generated {message_count} messages, rate: {rate_actual:.1f}/s")
    
    finally:
        await producer.stop()
        print(f"Generator stopped. Total messages: {message_count}")


async def main():
    parser = argparse.ArgumentParser(description="Generate synthetic train observations")
    parser.add_argument("--tenant", required=True, help="Tenant ID")
    parser.add_argument("--domain", default="rail", help="Domain name")
    parser.add_argument("--graph", required=True, help="Graph ID")
    parser.add_argument("--topic", required=True, help="Kafka topic name")
    parser.add_argument("--brokers", default="localhost:19092", help="Kafka brokers")
    parser.add_argument("--rate", type=float, default=1.0, help="Messages per second")
    parser.add_argument("--duration", type=int, default=3600, help="Duration in seconds")
    
    args = parser.parse_args()
    
    await generate_observations(
        tenant_id=args.tenant,
        domain=args.domain,
        graph_id=args.graph,
        topic=args.topic,
        kafka_brokers=args.brokers,
        rate_hz=args.rate,
        duration_seconds=args.duration,
    )


if __name__ == "__main__":
    asyncio.run(main())