import { FastifyInstance } from 'fastify';
import { AssetsQuerySchema } from '../types';
import { ClickHouseClient } from '../lib/clickhouse';

export async function assetRoutes(fastify: FastifyInstance) {
  fastify.get('/assets', async (request, reply) => {
    const claims = fastify.auth.authenticateRequest(request);
    const query = AssetsQuerySchema.parse(request.query);

    // Validate domain
    if (!fastify.registry.validateDomain(claims.tenant_id, query.domain)) {
      return reply.code(400).send({ error: 'Invalid domain' });
    }

    // Get table URL from registry
    const tableUrl = fastify.registry.resolveTable(claims.tenant_id, query.domain, 'state.matched');
    if (!tableUrl) {
      return reply.code(404).send({ error: 'Table not found' });
    }

    const tableName = ClickHouseClient.parseTableFromUrl(tableUrl);

    try {
      // Parse time window
      const sinceInterval = parseSinceInterval(query.since);
      
      const positions = await fastify.clickhouse.query(`
        SELECT 
          asset_id,
          ts,
          lat,
          lon,
          speed,
          heading,
          graph_id,
          segment_id,
          offset_m,
          direction,
          confidence,
          metrics,
          attrs,
          quality
        FROM ${tableName}
        WHERE tenant_id = {tenant_id}
          AND domain = {domain}
          AND graph_id = {graph_id}
          AND ts > now() - INTERVAL {since_interval}
        ORDER BY ts DESC, asset_id
        LIMIT 10000
      `, {
        tenant_id: claims.tenant_id,
        domain: query.domain,
        graph_id: query.graph_id,
        since_interval: sinceInterval,
      });

      // Group by asset_id and get latest position for each
      const latestPositions = new Map();
      for (const pos of positions) {
        if (!latestPositions.has(pos.asset_id) || 
            new Date(pos.ts) > new Date(latestPositions.get(pos.asset_id).ts)) {
          latestPositions.set(pos.asset_id, {
            ...pos,
            metrics: JSON.parse(pos.metrics || '{}'),
            attrs: JSON.parse(pos.attrs || '{}'),
            quality: JSON.parse(pos.quality || '{}'),
          });
        }
      }

      const result = {
        assets: Array.from(latestPositions.values()),
        count: latestPositions.size,
        timestamp: new Date().toISOString(),
      };

      return reply
        .header('Cache-Control', 'public, max-age=30')
        .send(result);

    } catch (error) {
      fastify.log.error('Failed to fetch assets:', error);
      return reply.code(500).send({ error: 'Internal server error' });
    }
  });
}

function parseSinceInterval(since: string): string {
  // Convert shorthand like "5m", "1h", "30s" to ClickHouse interval
  const match = since.match(/^(\d+)([smhd])$/);
  if (!match) {
    throw new Error('Invalid since format. Use format like "5m", "1h", "30s"');
  }

  const [, amount, unit] = match;
  const unitMap: Record<string, string> = {
    's': 'SECOND',
    'm': 'MINUTE', 
    'h': 'HOUR',
    'd': 'DAY',
  };

  return `${amount} ${unitMap[unit]}`;
}