import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv, type Plugin, type ProxyOptions } from 'vite';

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

// Inlines the entry script and stylesheet into dist/index.html so the built app is one
// self-contained file that also renders when opened directly from disk (file://).
function inlineSingleFile(): Plugin {
  return {
    name: 'repopilot-inline-single-file',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const htmlItem = bundle['index.html'];
      if (!htmlItem || htmlItem.type !== 'asset') return;
      let html = String(htmlItem.source);

      for (const [fileName, item] of Object.entries(bundle)) {
        if (item.type === 'chunk' && item.isEntry) {
          const code = item.code.replace(/<\/script/gi, '<\\/script');
          const pattern = new RegExp(`<script[^>]*src="[^"]*${escapeRegExp(fileName)}"[^>]*></script>`);
          html = html.replace(pattern, () => `<script type="module">${code}</script>`);
          delete bundle[fileName];
        } else if (item.type === 'asset' && fileName.endsWith('.css')) {
          const css = String(item.source).replace(/<\/style/gi, '<\\/style');
          const pattern = new RegExp(`<link[^>]*href="[^"]*${escapeRegExp(fileName)}"[^>]*>`);
          html = html.replace(pattern, () => `<style>${css}</style>`);
          delete bundle[fileName];
        }
      }

      htmlItem.source = html;
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  // A launcher can select non-default ports and pass the backend URL through the
  // child process environment. Prefer that value over dotenv files.
  const runtimeEnv = (globalThis as typeof globalThis & { process?: { env?: Record<string, string | undefined> } }).process?.env ?? {};
  const apiTarget = runtimeEnv.VITE_API_TARGET || env.VITE_API_TARGET || 'http://127.0.0.1:8000';

  // The backend only accepts local Host headers and a known Origin on mutations, so the proxy
  // rewrites Host to the backend address and Origin to a local origin the backend allows.
  // This lets the same-origin UI work on any preview host without loosening the API guard.
  const proxy: Record<string, ProxyOptions> = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      configure: (proxyServer) => {
        proxyServer.on('proxyReq', (proxyReq: { setHeader: (name: string, value: string) => void }) => {
          proxyReq.setHeader('origin', 'http://localhost:3000');
        });
      },
    },
  };

  return {
    base: './',
    plugins: [react(), tailwindcss(), inlineSingleFile()],
    build: { cssCodeSplit: false },
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy,
      headers: {
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
      },
    },
    preview: {
      host: '127.0.0.1',
      port: 4173,
      proxy,
      headers: {
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
      },
    },
  };
});
