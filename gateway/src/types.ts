import { z } from 'zod';

// JWT Claims
export const JWTClaimsSchema = z.object({
  tenant_id: z.string(),
  scopes: z.array(z.string()),
  iat: z.number().optional(),
  exp: z.number().optional(),
});

export type JWTClaims = z.infer<typeof JWTClaimsSchema>;

// Registry types
export interface RegistryDomain {
  aliases?: string[];
  streams: Record<string, string>;
  tables: Record<string, string>;
}

export interface RegistryConfig {
  tenant: string;
  domains: Record<string, RegistryDomain>;
}

// CloudEvents envelope
export interface CloudEvent<T = any> {
  specversion: string;
  id: string;
  type: string;
  source: string;
  time: string;
  datacontenttype: string;
  data: T;
}

// Position data
export interface PositionData {
  tenant_id: string;
  domain: string;
  asset_id: string;
  ts: string;
  lat: number;
  lon: number;
  graph_id?: string;
  segment_id?: string;
  offset_m?: number;
  direction?: string;
  metrics?: Record<string, any>;
  attrs?: Record<string, any>;
  quality?: Record<string, any>;
}

// API Request schemas
export const GraphParamsSchema = z.object({
  graph_id: z.string(),
});

export const AssetsQuerySchema = z.object({
  graph_id: z.string(),
  since: z.string().default('5m'),
  domain: z.string().default('rail'),
});

export const SubscribeQuerySchema = z.object({
  stream: z.string().default('state.matched'),
  domain: z.string().default('rail'),
  graph_id: z.string().optional(),
  fps: z.coerce.number().min(0.1).max(10).default(1),
  fields: z.string().optional(),
});

export const SQLBodySchema = z.object({
  template_id: z.string(),
  params: z.record(z.any()).default({}),
});

export type GraphParams = z.infer<typeof GraphParamsSchema>;
export type AssetsQuery = z.infer<typeof AssetsQuerySchema>;
export type SubscribeQuery = z.infer<typeof SubscribeQuerySchema>;
export type SQLBody = z.infer<typeof SQLBodySchema>;