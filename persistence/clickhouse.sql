-- AI Realtime Data Gateway - ClickHouse DDL
-- Multi-tenant schema with row-level security

CREATE DATABASE IF NOT EXISTS data;

-- Position matched table (state.matched logical stream)
CREATE TABLE IF NOT EXISTS data.position_matched (
    tenant_id LowCardinality(String),
    domain LowCardinality(String),
    asset_id String,
    ts DateTime64(3),
    lat Float64,
    lon Float64,
    speed Float32,
    heading Float32,
    graph_id LowCardinality(String),
    segment_id String,
    offset_m Float32,
    direction LowCardinality(String),
    confidence Float32,
    metrics String, -- JSON stored as String (ClickHouse 23.8 compatibility)
    attrs String,   -- JSON stored as String (ClickHouse 23.8 compatibility)
    quality String  -- JSON stored as String (ClickHouse 23.8 compatibility)
) ENGINE = MergeTree()
PARTITION BY toDate(ts)
ORDER BY (tenant_id, domain, graph_id, ts, asset_id);

-- Topology segments table
CREATE TABLE IF NOT EXISTS data.topology_segments (
    tenant_id LowCardinality(String),
    domain LowCardinality(String),
    graph_id LowCardinality(String),
    segment_id String,
    geom String, -- GeoJSON LineString
    h3_cells Array(UInt64),
    valid_from DateTime,
    valid_to DateTime,
    attrs String -- JSON stored as String (ClickHouse 23.8 compatibility)
) ENGINE = ReplacingMergeTree()
ORDER BY (tenant_id, domain, graph_id, segment_id, valid_from);

-- Recent positions view (5 minute window)
CREATE OR REPLACE VIEW recent_positions AS
SELECT * FROM data.position_matched
WHERE ts > now() - INTERVAL 5 MINUTE;

-- Example tenant roles and row policies
CREATE ROLE IF NOT EXISTS role_lp_reader;
CREATE ROLE IF NOT EXISTS role_lp_writer;

-- Row policy for tenant "lp" - readers can only see their data
CREATE ROW POLICY IF NOT EXISTS rpol_lp_read ON data.position_matched
FOR SELECT USING tenant_id = 'lp' TO role_lp_reader;

CREATE ROW POLICY IF NOT EXISTS rpol_lp_write ON data.position_matched
FOR INSERT USING tenant_id = 'lp' TO role_lp_writer;

CREATE ROW POLICY IF NOT EXISTS rpol_lp_segments_read ON data.topology_segments
FOR SELECT USING tenant_id = 'lp' TO role_lp_reader;

CREATE ROW POLICY IF NOT EXISTS rpol_lp_segments_write ON data.topology_segments
FOR INSERT USING tenant_id = 'lp' TO role_lp_writer;

-- Grant permissions
GRANT SELECT ON data.* TO role_lp_reader;
GRANT INSERT, SELECT ON data.* TO role_lp_writer;