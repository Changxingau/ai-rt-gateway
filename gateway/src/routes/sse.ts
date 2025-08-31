import { FastifyInstance } from 'fastify';
import { SubscribeQuerySchema, CloudEvent } from '../types';
import { SSEManager, SSEConnection } from '../lib/sse';
import { KafkaService } from '../lib/kafka';

export async function sseRoutes(fastify: FastifyInstance) {
  const sseManager = new SSEManager();

  fastify.get('/subscribe', async (request, reply) => {
    const claims = fastify.auth.authenticateRequest(request);
    const query = SubscribeQuerySchema.parse(request.query);

    // Validate domain
    if (!fastify.registry.validateDomain(claims.tenant_id, query.domain)) {
      return reply.code(400).send({ error: 'Invalid domain' });
    }

    // Resolve stream URL
    const streamUrl = fastify.registry.resolveStream(claims.tenant_id, query.domain, query.stream);
    if (!streamUrl) {
      return reply.code(404).send({ error: 'Stream not found' });
    }

    const topic = KafkaService.parseTopicFromUrl(streamUrl);

    // Parse field projection
    const fields = query.fields ? query.fields.split(',').map(f => f.trim()) : undefined;

    // Create SSE connection
    const connection: SSEConnection = {
      reply,
      lastEventId: request.headers['last-event-id'] as string,
      filters: {
        tenantId: claims.tenant_id,
        domain: query.domain,
        graphId: query.graph_id,
        fields,
      },
      throttle: {
        fps: query.fps,
        lastSent: new Map(),
      },
    };

    sseManager.addConnection(connection);

    // Start consuming from Kafka topic
    const groupId = `sse-${claims.tenant_id}-${Date.now()}`;
    
    try {
      await fastify.kafka.subscribeToTopic(groupId, topic, async ({ message }) => {
        if (!message.value) return;

        try {
          const event: CloudEvent = JSON.parse(message.value.toString());
          
          // Filter by tenant and domain
          if (event.data?.tenant_id !== claims.tenant_id) return;
          if (event.data?.domain !== query.domain) return;
          if (query.graph_id && event.data?.graph_id !== query.graph_id) return;

          // Broadcast to matching connections
          sseManager.broadcast(event, {
            tenantId: claims.tenant_id,
            domain: query.domain,
            graphId: query.graph_id,
          });

        } catch (error) {
          fastify.log.error('Failed to process Kafka message:', error);
        }
      });

    } catch (error) {
      fastify.log.error('Failed to subscribe to Kafka topic:', error);
      return reply.code(500).send({ error: 'Failed to establish subscription' });
    }

    // Keep connection alive
    return new Promise((resolve) => {
      reply.raw.on('close', () => {
        sseManager.removeConnection(connection);
        resolve(undefined);
      });
    });
  });

  // Add metrics endpoint
  fastify.get('/subscribe/metrics', async (request, reply) => {
    fastify.auth.authenticateRequest(request);
    
    return {
      active_connections: sseManager.getConnectionCount(),
      timestamp: new Date().toISOString(),
    };
  });
}