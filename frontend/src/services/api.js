import axios from 'axios';
import { API_BASE_URL, IS_BACKEND_CONFIGURED, STORAGE_KEY_USER } from '../config/env';

// ── Backend Wake / Connection Status Listeners ───────────────────────────────
const statusListeners = new Set();
let currentServerStatus = {
  state: 'unknown', // unknown | waking | ready | error | unconfigured
  message: '',
};

export function subscribeServerStatus(cb) {
  statusListeners.add(cb);
  cb(currentServerStatus);
  return () => statusListeners.delete(cb);
}

function emitServerStatus(state, message = '') {
  currentServerStatus = { state, message };
  statusListeners.forEach((cb) => {
    try {
      cb(currentServerStatus);
    } catch (_) {}
  });
}

// ── Axios Clients ─────────────────────────────────────────────────────────────
const apiClient = axios.create({
  baseURL: API_BASE_URL || undefined,
  timeout: 65000, // 65s timeout accommodates Render free-tier cold start (~35-55s)
});

function readStoredUser() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY_USER);
    return raw ? JSON.parse(raw) : null;
  } catch (_) {
    return null;
  }
}

apiClient.interceptors.request.use((config) => {
  if (!IS_BACKEND_CONFIGURED) {
    emitServerStatus(
      'unconfigured',
      'Backend API URL is not configured (set VITE_API_BASE_URL in Vercel).'
    );
    return Promise.reject(
      new Error('Backend API URL is not configured. Set VITE_API_BASE_URL in environment variables.')
    );
  }
  const userData = readStoredUser();
  if (userData?.token) {
    config.headers.Authorization = `Bearer ${userData.token}`;
  }
  return config;
});

function isColdStartOrTransient(error) {
  if (!error) return false;
  if (error.code === 'ECONNABORTED' || error.message === 'Network Error') return true;
  const status = error.response?.status;
  return status === 502 || status === 503 || status === 504;
}

let refreshPromise = null;

apiClient.interceptors.response.use(
  (response) => {
    if (currentServerStatus.state !== 'ready') {
      emitServerStatus('ready', 'Backend connected');
    }
    return response;
  },
  async (error) => {
    const original = error?.config;
    if (!original) return Promise.reject(error);

    // Handle 401 by attempting a single token refresh if refreshToken exists
    if (
      error.response?.status === 401 &&
      !original._authRetried &&
      !original.url?.includes('/api/auth/')
    ) {
      original._authRetried = true;
      const stored = readStoredUser();
      if (stored?.refreshToken) {
        try {
          if (!refreshPromise) {
            refreshPromise = axios
              .post(`${API_BASE_URL}/api/auth/refresh`, {
                refreshToken: stored.refreshToken,
              })
              .finally(() => {
                refreshPromise = null;
              });
          }
          const refreshRes = await refreshPromise;
          const refreshedUser = refreshRes.data;
          localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(refreshedUser));
          original.headers.Authorization = `Bearer ${refreshedUser.token}`;
          return apiClient(original);
        } catch (_) {
          localStorage.removeItem(STORAGE_KEY_USER);
          window.dispatchEvent(new CustomEvent('truthlens:session-expired'));
        }
      }
    }

    // Retry transient/cold-start failures up to 2 times for non-polling requests
    const isFramePoll = original.url?.includes('/analyze');
    const retryCount = original._coldRetryCount || 0;
    if (
      !isFramePoll &&
      retryCount < 2 &&
      isColdStartOrTransient(error)
    ) {
      original._coldRetryCount = retryCount + 1;
      emitServerStatus(
        'waking',
        `Waking up Render backend server (attempt ${original._coldRetryCount}/2; free-tier cold start takes ~30–50s)...`
      );
      await new Promise((r) => setTimeout(r, original._coldRetryCount === 1 ? 3000 : 5000));
      return apiClient(original);
    }

    if (isColdStartOrTransient(error)) {
      emitServerStatus(
        'error',
        'Backend server is unreachable or still starting up. Please retry in a few seconds.'
      );
    }
    return Promise.reject(error);
  }
);

export function formatApiError(err, fallback = 'Request failed. Please try again.') {
  const apiMsg = err?.response?.data?.error || err?.response?.data?.detail;
  if (apiMsg) return apiMsg;
  if (err?.code === 'ECONNABORTED') {
    return 'Server took too long to respond (Render free tier may be waking up). Please try again.';
  }
  if (err?.message === 'Network Error') {
    return 'Unable to reach backend server. If on free hosting, wait 30 seconds for wake-up and retry.';
  }
  return err?.message || fallback;
}

export async function wakeBackend() {
  if (!IS_BACKEND_CONFIGURED) {
    emitServerStatus('unconfigured', 'Set VITE_API_BASE_URL to connect to the backend.');
    return { ready: false, state: 'unconfigured' };
  }
  emitServerStatus('waking', 'Connecting to AI backend...');
  try {
    const res = await apiClient.get('/health', { timeout: 65000 });
    emitServerStatus('ready', 'Backend & AI engine ready');
    return { ready: true, ...res.data };
  } catch (err) {
    emitServerStatus('waking', 'Backend is waking up from sleep — retrying...');
    return { ready: false, error: formatApiError(err) };
  }
}

// ============================================================
//  EMOTION ANALYSIS
// ============================================================
export const emotionAPI = {
  analyzeFrame: async (imageBlob, sessionCode = '') => {
    const formData = new FormData();
    formData.append('file', imageBlob, 'frame.jpg');
    if (sessionCode) {
      formData.append('session_code', sessionCode);
    }
    const response = await apiClient.post('/analyze', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 30000,
    });
    return response.data;
  },
};

// ============================================================
//  AUTHENTICATION
// ============================================================
export const authAPI = {
  login: async (credentials) => {
    const res = await apiClient.post('/api/auth/login', credentials);
    return res.data;
  },
  signup: async (userData) => {
    const res = await apiClient.post('/api/auth/signup', userData);
    return res.data;
  },
  me: async () => {
    const res = await apiClient.get('/api/auth/me');
    return res.data;
  },
  faceLogin: async (data) => {
    const res = await apiClient.post('/api/auth/face-login', data);
    return res.data;
  },
  faceSignup: async (data) => {
    const res = await apiClient.post('/api/auth/face-signup', data);
    return res.data;
  },
  refresh: async (refreshToken) => {
    const res = await apiClient.post('/api/auth/refresh', { refreshToken });
    return res.data;
  },
  logout: async () => {
    try {
      await apiClient.post('/api/auth/logout');
    } catch (_) {}
  },
};

// ============================================================
//  WEBRTC CONFIGURATION
// ============================================================
export const webrtcAPI = {
  getConfig: async () => {
    const res = await apiClient.get('/api/webrtc/config');
    return res.data;
  },
};

// ============================================================
//  INTERVIEW SESSIONS, QUESTIONS & REPORTS
// ============================================================
export const sessionAPI = {
  create: async (metadata = {}) => {
    const response = await apiClient.post('/api/sessions/create', metadata);
    return response.data;
  },

  list: async () => {
    const response = await apiClient.get('/api/sessions');
    return response.data;
  },

  get: async (sessionCode) => {
    const response = await apiClient.get(`/api/sessions/${sessionCode.toUpperCase()}`);
    return response.data;
  },

  validate: async (code, candidateName = '') => {
    const response = await apiClient.post('/api/sessions/validate', {
      code: code.toUpperCase().trim(),
      candidateName,
    });
    return response.data;
  },

  getQuestions: async (sessionCode) => {
    const response = await apiClient.get(`/api/sessions/${sessionCode.toUpperCase()}/questions`);
    return response.data;
  },

  addQuestion: async (sessionCode, question, questionType = 'custom') => {
    const response = await apiClient.post(`/api/sessions/${sessionCode.toUpperCase()}/questions`, {
      question,
      question_type: questionType,
    });
    return response.data;
  },

  saveAnswer: async (sessionCode, questionId, candidateAnswer) => {
    const response = await apiClient.patch(
      `/api/sessions/${sessionCode.toUpperCase()}/questions/${questionId}/answer`,
      { candidate_answer: candidateAnswer }
    );
    return response.data;
  },

  saveResults: async (sessionCode, results) => {
    const response = await apiClient.post(`/api/sessions/${sessionCode.toUpperCase()}/results`, results);
    return response.data;
  },

  getReport: async (sessionCode) => {
    const response = await apiClient.get(`/api/sessions/${sessionCode.toUpperCase()}/report`);
    return response.data;
  },

  generateStorageReport: async (sessionCode) => {
    const response = await apiClient.post(`/api/sessions/${sessionCode.toUpperCase()}/report/generate`);
    return response.data;
  },

  getSignedReportUrl: async (sessionCode) => {
    const response = await apiClient.get(`/api/sessions/${sessionCode.toUpperCase()}/report/signed-url`);
    return response.data;
  },

  downloadStoredPDF: async (sessionCode) => {
    const code = sessionCode.toUpperCase();
    const response = await apiClient.get(`/api/sessions/${code}/report/pdf`, {
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `TruthLens_Report_${code}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
};
