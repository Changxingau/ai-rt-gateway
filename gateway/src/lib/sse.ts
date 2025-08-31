import { FastifyReply } from 'fastify';
import { CloudEvent } from '../types';

export interface SSEConnection {
  reply: FastifyReply;
  lastEventId?: string;
  filters: {
    tenantId: string;
    domain: string;
    graphId?: string;
    fields?: string[];
  };
  throttle: {
    fps: number;
    lastSent: Map<string, number>; // asset_id -> timestamp
  };
}

export class SSEManager {
  private connections: Set<SSEConnection> = new Set();

  addConnection(connection: SSEConnection): void {
    this.connections.add(connection);
    
    // Setup SSE headers
    connection.reply.raw.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive',
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Headers': 'Cache-Control',
    });

    // Send initial connection event
    this.sendEvent(connection, {
      id: `conn-${Date.now()}`,
      event: 'connected',
      data: { status: 'connected', timestamp: new Date().toISOString() },
    });

    // Handle client disconnect
    connection.reply.raw.on('close', () => {
      this.connections.delete(connection);
    });
  }

  removeConnection(connection: SSEConnection): void {
    this.connections.delete(connection);
  }

  broadcast(event: CloudEvent, filters?: Partial<SSEConnection['filters']>): void {
    const matchingConnections = Array.from(this.connections).filter(conn => {
      if (filters?.tenantId && conn.filters.tenantId !== filters.tenantId) return false;
      if (filters?.domain && conn.filters.domain !== filters.domain) return false;
      if (filters?.graphId && conn.filters.graphId !== filters.graphId) return false;
      return true;
    });

    for (const connection of matchingConnections) {
      this.sendEventToConnection(connection, event);
    }
  }

  private sendEventToConnection(connection: SSEConnection, event: CloudEvent): void {
    // Extract asset_id for throttling
    const assetId = event.data?.asset_id;
    if (!assetId) return;

    // Apply FPS throttling
    const now = Date.now();
    const lastSent = connection.throttle.lastSent.get(assetId) || 0;
    const minInterval = 1000 / connection.throttle.fps;
    
    if (now - lastSent < minInterval) {
      return; // Skip this event due to throttling
    }

    connection.throttle.lastSent.set(assetId, now);

    // Apply field projection if specified
    let data = event.data;
    if (connection.filters.fields) {
      data = this.projectFields(data, connection.filters.fields);
    }

    this.sendEvent(connection, {
      id: event.id,
      event: event.type,
      data,
    });
  }

  private sendEvent(connection: SSEConnection, event: { id: string; event: string; data: any }): void {
    try {
      const sseData = [
        `id: ${event.id}`,
        `event: ${event.event}`,
        `data: ${JSON.stringify(event.data)}`,
        '', // Empty line to end the event
      ].join('\n');

      connection.reply.raw.write(sseData + '\n');
    } catch (error) {
      console.error('Failed to send SSE event:', error);
      this.connections.delete(connection);
    }
  }

  private projectFields(data: any, fields: string[]): any {
    const result: any = {};
    for (const field of fields) {
      if (field in data) {
        result[field] = data[field];
      }
    }
    return result;
  }

  getConnectionCount(): number {
    return this.connections.size;
  }

  // Parse Last-Event-ID header for resumption
  static parseLastEventId(lastEventId?: string): { timestamp?: number; assetId?: string } {
    if (!lastEventId) return {};
    
    try {
      const parts = lastEventId.split('-');
      if (parts.length >= 3) {
        return {
          assetId: parts[1],
          timestamp: parseInt(parts[2], 10),
        };
      }
    } catch {
      // Ignore parsing errors
    }
    
    return {};
  }
}