import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Resolve a UI override from an env var: either a path relative to this
// directory ("./src/...") or a bare package name from your npm registry
// (e.g. an internal kit pulled from JFrog Artifactory — see docs/UI_KIT.md).
const local = (p) => fileURLToPath(new URL(p, import.meta.url));
const overridable = (envValue, fallback) => {
  if (!envValue) return local(fallback);
  return envValue.startsWith('.') || envValue.startsWith('/')
    ? local(envValue)
    : envValue; // bare package specifier — resolved from node_modules
};

// React Native code runs in the browser by aliasing `react-native` to
// `react-native-web` — the components in src/ are written against RN
// primitives (View, Text, Pressable, ...) and would also run in a native
// RN app with a different transport shim.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      'react-native': 'react-native-web',
      // Swap points for an internal design system (JFrog/Artifactory pkg):
      //   UI_THEME=@yourco/agent-theme    npm run dev   (tokens only)
      //   UI_KIT=./src/ui-kit/internal.js npm run build (full components)
      '@theme': overridable(process.env.UI_THEME, './src/theme.js'),
      '@ui-kit': overridable(process.env.UI_KIT, './src/ui-kit/default.js'),
    },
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
