import jwt from 'jsonwebtoken';
import { FastifyRequest } from 'fastify';
import { JWTClaims, JWTClaimsSchema } from './types';

export class AuthService {
  constructor(private jwtSecret: string) {}

  verifyToken(token: string): JWTClaims {
    try {
      const decoded = jwt.verify(token, this.jwtSecret) as any;
      return JWTClaimsSchema.parse(decoded);
    } catch (error) {
      throw new Error('Invalid JWT token');
    }
  }

  extractTokenFromRequest(request: FastifyRequest): string {
    const authHeader = request.headers.authorization;
    if (!authHeader || !authHeader.startsWith('Bearer ')) {
      throw new Error('Missing or invalid Authorization header');
    }
    return authHeader.substring(7);
  }

  authenticateRequest(request: FastifyRequest): JWTClaims {
    const token = this.extractTokenFromRequest(request);
    return this.verifyToken(token);
  }

  hasScope(claims: JWTClaims, requiredScope: string): boolean {
    return claims.scopes.includes(requiredScope);
  }

  // Generate a test JWT for development
  generateTestToken(tenantId: string, scopes: string[] = ['read', 'write']): string {
    const payload: Omit<JWTClaims, 'iat' | 'exp'> = {
      tenant_id: tenantId,
      scopes,
    };
    
    return jwt.sign(payload, this.jwtSecret, { expiresIn: '24h' });
  }
}