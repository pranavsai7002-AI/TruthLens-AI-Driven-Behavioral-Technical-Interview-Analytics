// Centralized runtime API & WebSocket configuration.
// cra-runner.js automatically bridges VITE_API_BASE_URL -> REACT_APP_API_BASE_URL at build/start time.

const rawConfiguredBase = (
  process.env.REACT_APP_API_BASE_URL ||
  process.env.REACT_APP_FASTAPI_URL ||
  ''
).trim().replace(/\/+$/, '');

const isLocalHost =
  typeof window !== 'undefined' &&
  ['localhost', '127.0.0.1'].includes(window.location.hostname);

export const API_BASE_URL = rawConfiguredBase || (isLocalHost ? 'http://127.0.0.1:8000' : '');
export const IS_BACKEND_CONFIGURED = Boolean(API_BASE_URL);

const rawWsBase = (process.env.REACT_APP_WS_URL || '').trim().replace(/\/+$/, '');
export const WS_BASE_URL =
  rawWsBase || (API_BASE_URL ? API_BASE_URL.replace(/^http/i, 'ws') : '');

export const STORAGE_KEY_USER = 'truthlens_user';

export function getFallbackIceServers() {
  const servers = [
    { urls: 'stun:stun.l.google.com:19302' },
    { urls: 'stun:stun1.l.google.com:19302' },
    { urls: 'stun:stun2.l.google.com:19302' },
  ];
  const turnUrl = (process.env.REACT_APP_TURN_URL || '').trim();
  if (turnUrl) {
    const entry = { urls: turnUrl.split(',').map((u) => u.trim()).filter(Boolean) };
    if (process.env.REACT_APP_TURN_USERNAME) {
      entry.username = process.env.REACT_APP_TURN_USERNAME;
    }
    if (process.env.REACT_APP_TURN_CREDENTIAL) {
      entry.credential = process.env.REACT_APP_TURN_CREDENTIAL;
    }
    servers.push(entry);
  }
  return servers;
}
