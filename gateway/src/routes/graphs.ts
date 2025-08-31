import { FastifyInstance } from 'fastify';
import { GraphParamsSchema } from '../types';
import { ClickHouseClient } from '../lib/clickhouse';

export async function graphRoutes(fastify: FastifyInstance) {
  fastify.get('/graphs/:graph_id', async (request, reply) => {
    const claims = fastify.auth.authenticateRequest(request);
    const { graph_id } = GraphParamsSchema.parse(request.params);

    // Get table URL from registry
    const tableUrl = fastify.registry.resolveTable(claims.tenant_id, 'rail', 'topology.segments');
    if (!tableUrl) {
      return reply.code(404).send({ error: 'Domain or table not found' });
    }

    const tableName = ClickHouseClient.parseTableFromUrl(tableUrl);

    try {
      const segments = await fastify.clickhouse.query(`
        SELECT segment_id, geom, attrs
        FROM ${tableName}
        WHERE tenant_id = {tenant_id}
          AND domain = 'rail'
          AND graph_id = {graph_id}
          AND valid_to > now()
        ORDER BY segment_id
      `, {
        tenant_id: claims.tenant_id,
        graph_id,
      });

      // Build GeoJSON FeatureCollection
      const features = segments.map((segment: any) => ({
        type: 'Feature',
        id: segment.segment_id,
        geometry: JSON.parse(segment.geom),
        properties: {
          segment_id: segment.segment_id,
          ...JSON.parse(segment.attrs || '{}'),
        },
      }));

      const featureCollection = {
        type: 'FeatureCollection',
        features,
      };

      // Generate ETag based on content
      const etag = `"${Buffer.from(JSON.stringify(featureCollection)).toString('base64').slice(0, 16)}"`;
      
      // Check If-None-Match header
      const ifNoneMatch = request.headers['if-none-match'];
      if (ifNoneMatch === etag) {
        return reply.code(304).send();
      }

      return reply
        .header('ETag', etag)
        .header('Cache-Control', 'public, max-age=300')
        .send(featureCollection);

    } catch (error) {
      fastify.log.error('Failed to fetch graph segments:', error);
      return reply.code(500).send({ error: 'Internal server error' });
    }
  });
}