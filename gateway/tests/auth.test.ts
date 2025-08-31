import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { FastifyInstance } from 'fastify';
import { buildApp } from '../src/index';

describe('Authentication', () => {
  let app: FastifyInstance;
  let testToken: string;

  beforeAll(async () => {
    app = await buildApp();
    // Generate test token
    testToken = app.auth.generateTestToken('lp', ['read', 'write']);
  });

  afterAll(async () => {
    await app.close();
  });

  it('should reject requests without authorization header', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/assets?graph_id=TEST',
    });

    expect(response.statusCode).toBe(401);
  });

  it('should reject requests with invalid token', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/assets?graph_id=TEST',
      headers: {
        authorization: 'Bearer invalid-token',
      },
    });

    expect(response.statusCode).toBe(401);
  });

  it('should accept requests with valid token', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/assets?graph_id=TEST',
      headers: {
        authorization: `Bearer ${testToken}`,
      },
    });

    // Should not be 401 (may be 404 or 500 due to missing data, but not auth error)
    expect(response.statusCode).not.toBe(401);
  });

  it('should extract tenant_id from JWT', async () => {
    const claims = app.auth.verifyToken(testToken);
    expect(claims.tenant_id).toBe('lp');
    expect(claims.scopes).toContain('read');
    expect(claims.scopes).toContain('write');
  });

  it('should validate scopes correctly', async () => {
    const claims = app.auth.verifyToken(testToken);
    
    expect(app.auth.hasScope(claims, 'read')).toBe(true);
    expect(app.auth.hasScope(claims, 'write')).toBe(true);
    expect(app.auth.hasScope(claims, 'admin')).toBe(false);
  });
});