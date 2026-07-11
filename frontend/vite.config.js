import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// React Native code runs in the browser by aliasing `react-native` to
// `react-native-web` — the components in src/ are written against RN
// primitives (View, Text, Pressable, ...) and would also run in a native
// RN app with a different transport shim.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { 'react-native': 'react-native-web' },
    extensions: ['.web.js', '.js', '.jsx', '.json'],
  },
  define: {
    // react-native-web checks this at runtime
    __DEV__: JSON.stringify(process.env.NODE_ENV !== 'production'),
  },
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
});
