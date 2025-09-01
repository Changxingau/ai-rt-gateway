import Fastify from 'fastify';
import cors from '@fastify/cors';
import { Registry } from './registry';
import { AuthService } from './auth';
import { KafkaService } from './lib/kafka';
import { ClickHouseClient } from './lib/clickhouse';
import { healthRoutes } from './routes/health';
import { graphRoutes } from './routes/graphs';
import { assetRoutes } from './routes/assets';
import { sseRoutes } from './routes/sse';
import { sqlRoutes } from './routes/sql';

// Extend Fastify instance with our services
declare module 'fastify' {
  interface FastifyInstance {
    registry: Registry;
    auth: AuthService;
    kafka: KafkaService;
    clickhouse: ClickHouseClient;
  }
}

async function buildApp() {
  const fastify = Fastify({
    logger: {
      level: process.env.NODE_ENV === 'production' ? 'info' : 'debug',
    },
  });

  // Register CORS
  await fastify.register(cors, {
    origin: true,
    credentials: true,
  });

  // Initialize services
  const registryPath = process.env.REGISTRY_PATH || '../registry';
  const kafkaBrokers = (process.env.KAFKA_BROKERS || 'localhost:19092').split(',');
  const clickhouseUrl = process.env.CLICKHOUSE_URL || 'http://localhost:8123';
  const jwtSecret = process.env.JWT_SECRET || 'dev-secret-change-in-production';

  fastify.decorate('registry', new Registry(registryPath));
  fastify.decorate('auth', new AuthService(jwtSecret));
  fastify.decorate('kafka', new KafkaService(kafkaBrokers));
  fastify.decorate('clickhouse', new ClickHouseClient(clickhouseUrl));

  // Root route
  fastify.get('/', async (request, reply) => {
    return {
      service: 'ai-rt-gateway',
      version: '1.0.0',
      status: 'running',
      endpoints: {
        health: '/healthz',
        graphs: '/graphs/{graph_id}',
        assets: '/assets?graph_id={graph_id}',
        subscribe: '/subscribe?stream=state.matched&domain=rail&graph_id={graph_id}',
        sql: '/sql',
        templates: '/sql/templates'
      },
      documentation: '/docs (coming soon)'
    };
  });

  // Test token endpoint for development
  if (process.env.NODE_ENV === 'development') {
    fastify.get('/api/test-token', async (request, reply) => {
      const testToken = fastify.auth.generateTestToken('lp', ['read', 'write', 'sql']);
      return { token: testToken };
    });
  }

  // Register routes
  await fastify.register(healthRoutes);
  await fastify.register(graphRoutes);
  await fastify.register(assetRoutes);
  await fastify.register(sseRoutes);
  await fastify.register(sqlRoutes);

  // Global error handler
  fastify.setErrorHandler((error, request, reply) => {
    fastify.log.error(error);
    
    if (error.validation) {
      return reply.code(400).send({
        error: 'Validation failed',
        details: error.validation,
      });
    }

    if (error.message.includes('JWT') || error.message.includes('Authorization')) {
      return reply.code(401).send({
        error: 'Authentication failed',
        message: error.message,
      });
    }

    return reply.code(500).send({
      error: 'Internal server error',
      message: process.env.NODE_ENV === 'development' ? error.message : 'Something went wrong',
    });
  });

  // Graceful shutdown
  const gracefulShutdown = async () => {
    fastify.log.info('Shutting down gracefully...');
    try {
      await fastify.kafka.disconnect();
      await fastify.close();
      process.exit(0);
    } catch (error) {
      fastify.log.error('Error during shutdown:', error);
      process.exit(1);
    }
  };

  process.on('SIGTERM', gracefulShutdown);
  process.on('SIGINT', gracefulShutdown);

  return fastify;
}

async function start() {
  try {
    const app = await buildApp();
    const port = parseInt(process.env.PORT || '8080', 10);
    const host = process.env.HOST || '0.0.0.0';

    await app.listen({ port, host });
    app.log.info(`Gateway server listening on ${host}:${port}`);

    // Generate test JWT for development
    if (process.env.NODE_ENV === 'development') {
      const testToken = app.auth.generateTestToken('lp', ['read', 'write', 'sql']);
      app.log.info(`Test JWT for tenant 'lp': ${testToken}`);
    }

  } catch (error) {
    console.error('Failed to start server:', error);
    process.exit(1);
  }
}

if (require.main === module) {
  start();
}

export { buildApp };