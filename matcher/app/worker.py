import asyncio
import json
import logging
import time
from typing import Dict, Any
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from .config import settings
from .h3_index import H3SegmentIndex
from .match import GeometryMatcher
from .cloudevents import create_state_matched_event, serialize_cloudevent

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MatcherWorker:
    """Main worker that consumes raw observations and produces matched state."""
    
    def __init__(self):
        self.index = H3SegmentIndex(h3_level=settings.h3_level)
        self.matcher = GeometryMatcher(
            index=self.index,
            distance_threshold=settings.distance_threshold,
            heading_threshold=settings.heading_threshold,
            confidence_decay=settings.confidence_decay,
        )
        self.consumer: AIOKafkaConsumer | None = None
        self.producer: AIOKafkaProducer | None = None
        self.stats = {
            "processed": 0,
            "matched": 0,
            "dropped": 0,
            "errors": 0,
            "start_time": time.time(),
        }
    
    async def start(self, input_topic: str, output_topic: str) -> None:
        """Start the matcher worker."""
        logger.info(f"Starting matcher worker: {input_topic} -> {output_topic}")
        
        # Load segment index
        await self._load_segments()
        
        # Initialize Kafka
        await self._init_kafka(input_topic, output_topic)
        
        # Start processing loop
        await self._process_messages()
    
    async def _load_segments(self) -> None:
        """Load topology segments into H3 index."""
        logger.info("Loading topology segments...")
        
        try:
            # For MVP, load segments for tenant 'lp' and domain 'rail'
            await self.index.load_from_clickhouse(
                clickhouse_url=settings.clickhouse_url,
                tenant_id="lp",
                domain="rail",
            )
            
            stats = self.index.get_stats()
            logger.info(f"Loaded {stats['segments_count']} segments into H3 index")
            
        except Exception as e:
            logger.error(f"Failed to load segments: {e}")
            raise
    
    async def _init_kafka(self, input_topic: str, output_topic: str) -> None:
        """Initialize Kafka consumer and producer."""
        brokers = settings.kafka_brokers.split(',')
        
        self.consumer = AIOKafkaConsumer(
            input_topic,
            bootstrap_servers=brokers,
            group_id=settings.consumer_group,
            auto_offset_reset='latest',
            max_poll_records=settings.max_poll_records,
            value_deserializer=lambda x: json.loads(x.decode('utf-8')),
        )
        
        self.producer = AIOKafkaProducer(
            bootstrap_servers=brokers,
            value_serializer=lambda x: x,  # We'll serialize manually
        )
        
        await self.consumer.start()
        await self.producer.start()
        
        logger.info(f"Kafka initialized: consuming from {input_topic}")
    
    async def _process_messages(self) -> None:
        """Main message processing loop."""
        try:
            async for msg in self.consumer:
                await self._process_message(msg.value)
                
        except Exception as e:
            logger.error(f"Error in message processing loop: {e}")
            raise
        finally:
            await self._cleanup()
    
    async def _process_message(self, message: Dict[str, Any]) -> None:
        """Process a single raw observation message."""
        start_time = time.time()
        
        try:
            self.stats["processed"] += 1
            
            # Extract required fields
            tenant_id = message.get("tenant_id")
            domain = message.get("domain")
            asset_id = message.get("asset_id")
            lat = message.get("lat")
            lon = message.get("lon")
            
            if not all([tenant_id, domain, asset_id, lat, lon]):
                logger.warning(f"Missing required fields in message: {message}")
                self.stats["dropped"] += 1
                return
            
            # Attempt to match position to topology
            match_result = self.matcher.match_position(
                lat=lat,
                lon=lon,
                heading=message.get("heading"),
                speed=message.get("speed"),
                graph_id=message.get("graph_id"),
            )
            
            # Create CloudEvent
            event = create_state_matched_event(
                tenant_id=tenant_id,
                domain=domain,
                asset_id=asset_id,
                position_data=message,
                match_result=match_result,
            )
            
            # Publish to output topic
            await self.producer.send(
                settings.output_topic,
                value=serialize_cloudevent(event),
                key=asset_id.encode('utf-8'),
            )
            
            if match_result:
                self.stats["matched"] += 1
                logger.debug(f"Matched {asset_id} to {match_result['segment_id']} "
                           f"(confidence: {match_result['confidence']})")
            else:
                logger.debug(f"No match found for {asset_id} at ({lat}, {lon})")
            
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            self.stats["errors"] += 1
        
        # Update latency stats
        latency_ms = (time.time() - start_time) * 1000
        if not hasattr(self, '_latencies'):
            self._latencies = []
        self._latencies.append(latency_ms)
        
        # Keep only recent latencies for p95 calculation
        if len(self._latencies) > 1000:
            self._latencies = self._latencies[-1000:]
    
    async def _cleanup(self) -> None:
        """Clean up resources."""
        if self.consumer:
            await self.consumer.stop()
        if self.producer:
            await self.producer.stop()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get worker statistics."""
        uptime = time.time() - self.stats["start_time"]
        
        stats = {
            **self.stats,
            "uptime_seconds": round(uptime, 1),
            "rate_per_second": round(self.stats["processed"] / max(uptime, 1), 2),
        }
        
        # Add latency stats if available
        if hasattr(self, '_latencies') and self._latencies:
            sorted_latencies = sorted(self._latencies)
            stats["latency_p95_ms"] = round(sorted_latencies[int(len(sorted_latencies) * 0.95)], 2)
            stats["latency_avg_ms"] = round(sum(sorted_latencies) / len(sorted_latencies), 2)
        
        return stats


async def main():
    """Main entry point for the worker."""
    import argparse
    
    parser = argparse.ArgumentParser(description="AI RT Matcher Worker")
    parser.add_argument("--in", dest="input_topic", default=settings.input_topic,
                       help="Input Kafka topic")
    parser.add_argument("--out", dest="output_topic", default=settings.output_topic,
                       help="Output Kafka topic")
    parser.add_argument("--h3", type=int, default=settings.h3_level,
                       help="H3 resolution level")
    parser.add_argument("--threshold", type=float, default=settings.distance_threshold,
                       help="Distance threshold in meters")
    
    args = parser.parse_args()
    
    # Update settings from CLI args
    settings.h3_level = args.h3
    settings.distance_threshold = args.threshold
    
    worker = MatcherWorker()
    
    try:
        await worker.start(args.input_topic, args.output_topic)
    except KeyboardInterrupt:
        logger.info("Shutting down worker...")
    except Exception as e:
        logger.error(f"Worker failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())