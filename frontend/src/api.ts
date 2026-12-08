import { z } from 'zod';
export const riskSchema = z.enum(['LOW_RISK', 'MEDIUM_RISK', 'HIGH_RISK']);
const position = z.object({ id: z.string(), lat: z.number(), lon: z.number() });
const device = position.extend({
  smoke: z.number().nullable(), gas: z.number().nullable(), temperature: z.number().nullable(),
  uv: z.number().nullable(), battery: z.number().nullable(), riskLevel: riskSchema, received_at: z.string().datetime({ offset: true }),
});
const event = z.object({ id: z.number(), device });
const anomaly = z.object({ status:z.enum(['warming_up','ready']), samples:z.number(), window_size:z.number(),
  score:z.number().nullable(), threshold:z.number(), is_anomaly:z.boolean().nullable(),
  model_version:z.string(), received_at:z.string(),
  window:z.array(z.object({ received_at:z.string(), temperature:z.number(), smoke:z.number(), gas:z.number(), uv:z.number() })).default([]),
  feature_errors:z.record(z.string(),z.number()).default({}) });
const anomalies = z.object({ enabled:z.boolean(), devices:z.record(z.string(),anomaly) });
export type Anomaly = z.infer<typeof anomaly>;
const health = z.object({ status: z.string(), storage: z.string(), mqtt: z.string() });
export type Risk = z.infer<typeof riskSchema>;
export type Device = z.infer<typeof device>;
export type RiskEvent = z.infer<typeof event>;
export type Snapshot = { anomalies: z.infer<typeof anomalies>; devices: Record<string, Device>; mobiles: Record<string, z.infer<typeof position>>; events: RiskEvent[]; health: z.infer<typeof health> };
async function get<T>(path: string, schema: z.ZodType<T>, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: 'no-store' });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return schema.parse(await response.json());
}
export async function fetchSnapshot(signal: AbortSignal): Promise<Snapshot> {
  const [devices, mobiles, events, status, ml] = await Promise.all([
    get('/iot', z.record(z.string(), device), signal),
    get('/mobiles', z.record(z.string(), position), signal),
    get('/events', z.array(event), signal), get('/health', health, signal),
    get('/anomalies', anomalies, signal),
  ]);
  return { devices, mobiles, events, health: status, anomalies: ml };
}
