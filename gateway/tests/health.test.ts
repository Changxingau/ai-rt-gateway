import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { FastifyInstance } from 'fastify';
import { buildApp } from '../src/index';

describe('Health Routes', () => {
  let app: FastifyInstance;

  beforeAll(async () => {
    app = await buildApp();
  });

  afterAll(async () => {
    await app.close();
  });

  it('should return health status', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/healthz',
    });

    expect(response.statusCode).toBe(200);
    
    const body = JSON.parse(response.body);
    expect(body).toHaveProperty('status');
    expect(body).toHaveProperty('version');
    expect(body).toHaveProperty('timestamp');
    expect(body).toHaveProperty('services');
    expect(body.services).toHaveProperty('kafka');
    expect(body.services).toHaveProperty('clickhouse');
  });

  it('should not require authentication for health check', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/healthz',
      headers: {
        // No Authorization header
      },
    });

    expect(response.statusCode).toBe(200);
  });
});