export class ClickHouseClient {
  constructor(private baseUrl: string) {}

  async query<T = any>(sql: string, params: Record<string, any> = {}): Promise<T[]> {
    const url = new URL('/?' + new URLSearchParams({
      query: this.interpolateParams(sql, params),
      default_format: 'JSONEachRow',
    }), this.baseUrl);

    const response = await fetch(url.toString(), {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      const error = await response.text();
      throw new Error(`ClickHouse query failed: ${error}`);
    }

    const text = await response.text();
    if (!text.trim()) return [];

    return text.trim().split('\n').map(line => JSON.parse(line));
  }

  async insert(table: string, data: any[]): Promise<void> {
    if (data.length === 0) return;

    const url = new URL('/', this.baseUrl);
    const insertSql = `INSERT INTO ${table} FORMAT JSONEachRow`;
    const body = data.map(row => JSON.stringify(row)).join('\n');

    const response = await fetch(url.toString(), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: insertSql + '\n' + body,
    });

    if (!response.ok) {
      const error = await response.text();
      throw new Error(`ClickHouse insert failed: ${error}`);
    }
  }

  async ping(): Promise<boolean> {
    try {
      const response = await fetch(new URL('/ping', this.baseUrl));
      return response.ok;
    } catch {
      return false;
    }
  }

  private interpolateParams(sql: string, params: Record<string, any>): string {
    let result = sql;
    for (const [key, value] of Object.entries(params)) {
      const placeholder = `{${key}}`;
      const escapedValue = typeof value === 'string' 
        ? `'${value.replace(/'/g, "''")}'` 
        : String(value);
      result = result.replace(new RegExp(placeholder, 'g'), escapedValue);
    }
    return result;
  }

  // Parse table name from ch:// URL
  static parseTableFromUrl(url: string): string {
    const match = url.match(/ch:\/\/(.+)$/);
    if (!match) {
      throw new Error(`Invalid ClickHouse URL format: ${url}`);
    }
    return match[1];
  }
}