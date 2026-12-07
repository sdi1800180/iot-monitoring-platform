import { defineConfig } from 'vite';
export default defineConfig({
  base: '/dashboard/',
  server: { proxy: Object.fromEntries(['/health', '/iot', '/mobiles', '/events', '/anomalies', '/docs', '/openapi.json'].map(path => [path, 'http://127.0.0.1:8000'])) },
});
