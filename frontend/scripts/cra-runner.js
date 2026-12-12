/**
 * Cross-platform Create React App runner (Windows, macOS, Linux, Vercel).
 * - Ensures CI=false without relying on POSIX shell inline env syntax.
 * - Bridges VITE_API_BASE_URL (and related VITE_* vars) to REACT_APP_* vars
 *   so Vercel/Vite-style env settings work seamlessly with react-scripts.
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const mode = process.argv[2] || 'start';
const validModes = new Set(['start', 'build', 'test']);
if (!validModes.has(mode)) {
  console.error(`Unsupported mode: ${mode}`);
  process.exit(1);
}

const env = { ...process.env, CI: 'false' };

// Load env files in CRA precedence order (highest priority first so `!(key in env)` preserves overrides)
const envFiles =
  mode === 'build'
    ? ['.env.production.local', '.env.local', '.env.production', '.env']
    : ['.env.local', '.env'];

for (const file of envFiles) {
  const fullPath = path.resolve(__dirname, '..', file);
  if (!fs.existsSync(fullPath)) continue;
  const lines = fs.readFileSync(fullPath, 'utf8').split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eqIdx = line.indexOf('=');
    if (eqIdx <= 0) continue;
    const key = line.slice(0, eqIdx).trim();
    let val = line.slice(eqIdx + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    if (!(key in env)) {
      env[key] = val;
    }
  }
}

const bridgeMap = [
  ['VITE_API_BASE_URL', 'REACT_APP_API_BASE_URL'],
  ['VITE_WS_URL', 'REACT_APP_WS_URL'],
  ['VITE_SUPABASE_URL', 'REACT_APP_SUPABASE_URL'],
  ['VITE_SUPABASE_ANON_KEY', 'REACT_APP_SUPABASE_ANON_KEY'],
];

for (const [viteKey, reactKey] of bridgeMap) {
  if (env[viteKey] && !env[reactKey]) {
    env[reactKey] = env[viteKey];
  }
}

const scriptPath = require.resolve(`react-scripts/scripts/${mode}`);
const extraArgs = process.argv.slice(3);
const result = spawnSync(process.execPath, [scriptPath, ...extraArgs], {
  stdio: 'inherit',
  env,
});

process.exit(result.status === null ? 1 : result.status);
