import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
import { RegistryConfig } from './types';

export class Registry {
  private configs: Map<string, RegistryConfig> = new Map();

  constructor(private registryPath: string) {
    this.loadConfigs();
  }

  private loadConfigs() {
    try {
      const files = readdirSync(this.registryPath).filter(f => f.endsWith('.json'));
      
      for (const file of files) {
        const content = readFileSync(join(this.registryPath, file), 'utf-8');
        const config: RegistryConfig = JSON.parse(content);
        this.configs.set(config.tenant, config);
      }
      
      console.log(`Loaded ${this.configs.size} tenant configurations`);
    } catch (error) {
      console.error('Failed to load registry configs:', error);
      throw error;
    }
  }

  getTenantConfig(tenantId: string): RegistryConfig | undefined {
    return this.configs.get(tenantId);
  }

  resolveStream(tenantId: string, domain: string, stream: string): string | undefined {
    const config = this.getTenantConfig(tenantId);
    if (!config) return undefined;

    const domainConfig = config.domains[domain];
    if (!domainConfig) return undefined;

    return domainConfig.streams[stream];
  }

  resolveTable(tenantId: string, domain: string, table: string): string | undefined {
    const config = this.getTenantConfig(tenantId);
    if (!config) return undefined;

    const domainConfig = config.domains[domain];
    if (!domainConfig) return undefined;

    return domainConfig.tables[table];
  }

  validateDomain(tenantId: string, domain: string): boolean {
    const config = this.getTenantConfig(tenantId);
    if (!config) return false;

    return domain in config.domains;
  }

  getAllTenants(): string[] {
    return Array.from(this.configs.keys());
  }
}