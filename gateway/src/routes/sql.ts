import { FastifyInstance } from 'fastify';
import { SQLBodySchema } from '../types';
import { ClickHouseClient } from '../lib/clickhouse';

// Whitelisted SQL templates for security
const SQL_TEMPLATES: Record<string, string> = {
  'recent_positions': `
    SELECT asset_id, ts, lat, lon, speed, heading, segment_id, confidence
    FROM data.position_matched
    WHERE tenant_id = {tenant_id}
      AND domain = {domain}
      AND ts > now() - INTERVAL {window} MINUTE
      AND ({graph_id} = '' OR graph_id = {graph_id})
    ORDER BY ts DESC
    LIMIT {limit}
  `,
  'asset_history': `
    SELECT ts, lat, lon, speed, heading, segment_id, offset_m, direction
    FROM data.position_matched
    WHERE tenant_id = {tenant_id}
      AND domain = {domain}
      AND asset_id = {asset_id}
      AND ts BETWEEN {start_time} AND {end_time}
    ORDER BY ts ASC
    LIMIT {limit}
  `,
  'segment_stats': `
    SELECT 
      segment_id,
      count() as position_count,
      avg(speed) as avg_speed,
      min(ts) as first_seen,
      max(ts) as last_seen
    FROM data.position_matched
    WHERE tenant_id = {tenant_id}
      AND domain = {domain}
      AND graph_id = {graph_id}
      AND ts > now() - INTERVAL {window} HOUR
    GROUP BY segment_id
    ORDER BY position_count DESC
    LIMIT {limit}
  `,
};

export async function sqlRoutes(fastify: FastifyInstance) {
  fastify.post('/sql', async (request, reply) => {
    const claims = fastify.auth.authenticateRequest(request);
    const { template_id, params } = SQLBodySchema.parse(request.body);

    // Check if user has SQL scope
    if (!fastify.auth.hasScope(claims, 'sql')) {
      return reply.code(403).send({ error: 'Insufficient permissions for SQL access' });
    }

    // Get template
    const template = SQL_TEMPLATES[template_id];
    if (!template) {
      return reply.code(400).send({ 
        error: 'Invalid template_id',
        available_templates: Object.keys(SQL_TEMPLATES),
      });
    }

    try {
      // Merge tenant_id into params and apply defaults
      const queryParams = {
        tenant_id: claims.tenant_id,
        domain: 'rail',
        window: 60,
        limit: 1000,
        graph_id: '',
        ...params,
      };

      // Validate limits for safety
      if (queryParams.limit > 10000) {
        queryParams.limit = 10000;
      }
      if (queryParams.window > 1440) { // Max 24 hours
        queryParams.window = 1440;
      }

      // Execute query with EXPLAIN first for safety
      const explainSql = `EXPLAIN ${template}`;
      await fastify.clickhouse.query(explainSql, queryParams);

      // Execute actual query
      const results = await fastify.clickhouse.query(template, queryParams);

      return {
        template_id,
        results,
        count: results.length,
        timestamp: new Date().toISOString(),
      };

    } catch (error) {
      fastify.log.error('SQL query failed:', error);
      return reply.code(400).send({ 
        error: 'Query execution failed',
        message: error instanceof Error ? error.message : 'Unknown error',
      });
    }
  });

  // List available templates
  fastify.get('/sql/templates', async (request, reply) => {
    fastify.auth.authenticateRequest(request);
    
    return {
      templates: Object.keys(SQL_TEMPLATES).map(id => ({
        id,
        description: getTemplateDescription(id),
      })),
    };
  });
}

function getTemplateDescription(templateId: string): string {
  const descriptions: Record<string, string> = {
    'recent_positions': 'Get recent positions for assets within a time window',
    'asset_history': 'Get position history for a specific asset',
    'segment_stats': 'Get statistics for segments within a graph',
  };
  return descriptions[templateId] || 'No description available';
}