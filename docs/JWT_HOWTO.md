# JWT Authentication Guide

The AI Realtime Data Gateway uses JWT (JSON Web Tokens) for authentication and authorization. This guide explains how to create and use JWTs with the system.

## JWT Structure

JWTs must contain these claims:

```json
{
  "tenant_id": "lp",           // Required: tenant identifier
  "scopes": ["read", "write"], // Required: array of permissions
  "iat": 1693440000,          // Optional: issued at timestamp
  "exp": 1693526400           // Optional: expiration timestamp
}
```

## Required Claims

### tenant_id (string)
- Identifies which tenant the user belongs to
- Used for data isolation and row-level security
- Must match a tenant configured in the registry
- Example: `"lp"`, `"acme"`, `"demo"`

### scopes (array of strings)
Available scopes:
- `"read"`: Access to GET endpoints (graphs, assets, subscribe)
- `"write"`: Access to POST/PUT endpoints (future use)
- `"sql"`: Access to SQL query endpoints
- `"admin"`: Administrative operations (future use)

## Creating JWTs

### Development (Node.js)

```javascript
const jwt = require('jsonwebtoken');

const payload = {
  tenant_id: 'lp',
  scopes: ['read', 'write', 'sql']
};

const secret = 'dev-secret-change-in-production';
const token = jwt.sign(payload, secret, { expiresIn: '24h' });

console.log('JWT Token:', token);
```

### Development (Python)

```python
import jwt
from datetime import datetime, timedelta

payload = {
    'tenant_id': 'lp',
    'scopes': ['read', 'write', 'sql'],
    'exp': datetime.utcnow() + timedelta(hours=24)
}

secret = 'dev-secret-change-in-production'
token = jwt.encode(payload, secret, algorithm='HS256')

print(f'JWT Token: {token}')
```

### Production Setup

In production, use a strong secret key:

```bash
# Generate a secure secret
openssl rand -base64 32

# Set environment variable
export JWT_SECRET="your-secure-secret-key-here"
```

## Using JWTs

### HTTP Header
Include the JWT in the Authorization header:

```bash
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  http://localhost:8080/assets?graph_id=LNW
```

### JavaScript Fetch
```javascript
const response = await fetch('http://localhost:8080/assets?graph_id=LNW', {
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  }
});
```

### Server-Sent Events
```javascript
const eventSource = new EventSource(
  'http://localhost:8080/subscribe?stream=state.matched&domain=rail',
  {
    headers: {
      'Authorization': `Bearer ${token}`
    }
  }
);
```

## Scope-Based Access Control

Different endpoints require different scopes:

| Endpoint | Required Scope | Description |
|----------|----------------|-------------|
| `GET /healthz` | None | Public health check |
| `GET /graphs/*` | `read` | Topology data |
| `GET /assets` | `read` | Asset positions |
| `GET /subscribe` | `read` | SSE streaming |
| `POST /sql` | `sql` | SQL queries |
| `GET /sql/templates` | `sql` | Available templates |

## Multi-Tenant Isolation

The `tenant_id` claim enforces data isolation:

1. **Database Level**: ClickHouse row policies filter by `tenant_id`
2. **Kafka Level**: Topics are prefixed with tenant (e.g., `lp.rail.state.matched.v1`)
3. **Registry Level**: Each tenant has separate configuration

Example row policy in ClickHouse:
```sql
CREATE ROW POLICY rpol_lp_read ON data.position_matched
FOR SELECT USING tenant_id = 'lp' TO role_lp_reader;
```

## Token Validation

The gateway validates JWTs by:

1. Verifying signature with the configured secret
2. Checking expiration (if present)
3. Extracting `tenant_id` and `scopes`
4. Ensuring required scopes for the endpoint

Invalid tokens result in `401 Unauthorized` responses.

## Development Tokens

For development, the gateway automatically generates test tokens on startup:

```bash
# Check gateway logs for test tokens
docker compose logs gateway | grep "Test JWT"
```

Example output:
```
gateway | Test JWT for tenant 'lp': eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

## Security Best Practices

### Production
- Use strong, randomly generated secrets (32+ bytes)
- Set reasonable expiration times (1-24 hours)
- Rotate secrets regularly
- Use HTTPS in production
- Store secrets securely (environment variables, secret managers)

### Development
- Never commit secrets to version control
- Use different secrets for different environments
- Consider shorter expiration times for testing

## Troubleshooting

### 401 Unauthorized
- Check that Authorization header is present and properly formatted
- Verify JWT signature with the correct secret
- Ensure token hasn't expired
- Check that required scopes are present

### 403 Forbidden
- User is authenticated but lacks required scopes
- Add necessary scopes to the JWT

### Invalid Token Format
```bash
# Decode JWT to inspect claims (without verification)
echo "YOUR_JWT_TOKEN" | cut -d. -f2 | base64 -d | jq .
```

### Test Token Validation
```bash
# Use jwt.io to decode and verify tokens
# Or use online tools for debugging (never use with production secrets)
```

## Example Workflows

### Basic Read Access
```javascript
const readToken = jwt.sign({
  tenant_id: 'lp',
  scopes: ['read']
}, secret, { expiresIn: '1h' });

// Can access graphs and assets, but not SQL
```

### Full Access
```javascript
const adminToken = jwt.sign({
  tenant_id: 'lp', 
  scopes: ['read', 'write', 'sql', 'admin']
}, secret, { expiresIn: '8h' });

// Can access all endpoints
```

### Service Account
```javascript
const serviceToken = jwt.sign({
  tenant_id: 'lp',
  scopes: ['read', 'write'],
  sub: 'service-account-matcher'  // Optional subject
}, secret, { expiresIn: '30d' });

// Long-lived token for automated services
```