from fastapi import FastAPI
from contextlib import asynccontextmanager
import asyncio
import logging
from .config import settings
from .worker import MatcherWorker

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global worker instance
worker: MatcherWorker | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    global worker
    
    # Startup
    logger.info("Starting matcher service...")
    worker = MatcherWorker()
    
    # Start worker in background task
    worker_task = asyncio.create_task(
        worker.start(settings.input_topic, settings.output_topic)
    )
    
    yield
    
    # Shutdown
    logger.info("Shutting down matcher service...")
    if worker_task:
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="AI RT Matcher",
    description="Geometry matching service for realtime position data",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/healthz")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "service": "matcher",
    }


@app.get("/metrics")
async def get_metrics():
    """Get service metrics."""
    if worker:
        stats = worker.get_stats()
        matcher_stats = worker.matcher.get_stats()
        
        return {
            "worker": stats,
            "matcher": matcher_stats,
            "timestamp": "2025-08-31T00:00:00Z",  # Would use actual timestamp
        }
    
    return {"error": "Worker not initialized"}


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "ai-rt-matcher",
        "version": "1.0.0",
        "endpoints": ["/healthz", "/metrics"],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.health_port,
        log_level="info",
    )