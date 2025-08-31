from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    kafka_brokers: str = "localhost:19092"
    clickhouse_url: str = "http://localhost:8123"
    h3_level: int = 9
    distance_threshold: float = 50.0  # meters
    heading_threshold: float = 45.0   # degrees
    confidence_decay: float = 0.1     # per meter distance
    
    # Kafka topics (can be overridden by CLI args)
    input_topic: str = "lp.rail.observation.raw.v1"
    output_topic: str = "lp.rail.state.matched.v1"
    
    # Consumer settings
    consumer_group: str = "matcher-service"
    max_poll_records: int = 100
    
    # Health check settings
    health_port: int = 8000
    
    class Config:
        env_file = ".env"


settings = Settings()