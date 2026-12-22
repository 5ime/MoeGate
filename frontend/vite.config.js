import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function moegateBuildInfoPlugin() {
  return {
    name: 'moegate-build-info',
    closeBundle() {
      const pkgPath = path.resolve(__dirname, 'package.json');
      let version = '0.0.0';
      try {
        version = JSON.parse(fs.readFileSync(pkgPath, 'utf-8')).version || version;
      } catch {
        // ignore
      }
      const info = {
        app: 'moegate-webui',
        version,
        built_at: new Date().toISOString(),
      };
      fs.writeFileSync(
        path.resolve(__dirname, '../static/.moegate-build.json'),
        `${JSON.stringify(info, null, 2)}\n`,
        'utf-8',
      );
    },
  };
}

// 预压缩：runtime 不再做 gzip/brotli，直接发 .br/.gz，后端只负责按 Accept-Encoding 选文件。
// hashed 资源文件名会随内容变化，压缩文件不会过期，跟着一起落盘即可。
function moegatePrecompressPlugin() {
  const targets = new Set(['.html', '.js', '.css', '.svg', '.json', '.webmanifest']);
  const minBytes = 1024;
  const outDir = path.resolve(__dirname, '../static');

  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
        continue;
      }
      if (!targets.has(path.extname(entry.name))) continue;
      const raw = fs.readFileSync(full);
      if (raw.length < minBytes) continue;
      fs.writeFileSync(`${full}.br`, zlib.brotliCompressSync(raw, {
        params: {
          [zlib.constants.BROTLI_PARAM_QUALITY]: 11,
          [zlib.constants.BROTLI_PARAM_SIZE_HINT]: raw.length,
        },
      }));
      fs.writeFileSync(`${full}.gz`, zlib.gzipSync(raw, { level: 9 }));
    }
  }

  return {
    name: 'moegate-precompress',
    apply: 'build',
    closeBundle() {
      if (fs.existsSync(outDir)) walk(outDir);
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, __dirname, 'VITE_');
  const devApiTarget = env.VITE_DEV_API_TARGET || 'http://127.0.0.1:8080';

  return {
    plugins: [vue(), moegateBuildInfoPlugin(), moegatePrecompressPlugin()],
    base: '/static/',
    build: {
      outDir: '../static',
      emptyOutDir: true,
    },
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        '/api': {
          target: devApiTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
