import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Only process.env is used here; declared locally so the config needs no @types/node dependency.
declare const process: { env: Record<string, string | undefined> };

// The app calls the API at the same origin under /api (see src/services/api.ts). In development
// and `vite preview`, that path is forwarded to the FastAPI backend. Same-origin requests are what
// Stage 2's HttpOnly, SameSite=Lax session cookies need.
const backend = process.env.FASEEH_BACKEND_URL || 'http://127.0.0.1:8000';
const proxy = {
  '/api': { target: backend, changeOrigin: true, rewrite: (path: string) => path.replace(/^\/api/, '') },
};

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, proxy },
  preview: { host: '127.0.0.1', port: 4173, proxy },
});
