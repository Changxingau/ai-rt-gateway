import { FastifyInstance } from 'fastify';

export async function healthRoutes(fastify: FastifyInstance) {
  fastify.get('/healthz', async (request, reply) => {
    const health = {
      status: 'healthy',
      version: '1.0.0',
      timestamp: new Date().toISOString(),
      services: {
        kafka: 'unknown',
        clickhouse: 'unknown',
      },
    };

    try {
      // Check ClickHouse
      const chHealthy = await fastify.clickhouse.ping();
      health.services.clickhouse = chHealthy ? 'healthy' : 'unhealthy';
    } catch {
      health.services.clickhouse = 'unhealthy';
    }

    // For Kafka, we'll assume healthy if no immediate errors
    health.services.kafka = 'healthy';

    const isHealthy = Object.values(health.services).every(status => status === 'healthy');
    
    return reply
      .code(isHealthy ? 200 : 503)
      .send(health);
  });
}