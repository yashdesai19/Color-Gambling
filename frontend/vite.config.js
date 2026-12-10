import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev proxy: the browser talks only to :5173, so there is no CORS and the WebSocket shares the origin.
// Override the backend with API_TARGET=http://host:port npm run dev
const API_TARGET = process.env.API_TARGET || 'http://localhost:8010';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: API_TARGET, changeOrigin: true },
      '/ws': { target: API_TARGET.replace(/^http/, 'ws'), ws: true, changeOrigin: true },
    },
  },
});
