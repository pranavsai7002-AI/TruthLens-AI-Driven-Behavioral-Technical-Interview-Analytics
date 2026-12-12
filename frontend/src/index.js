import React from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import App from './App';
import { wakeBackend } from './services/api';

// Silently pre-warm the Render backend on initial page load so cold-start
// wake-up (~30-50s on free tier) finishes while the user navigates or signs in.
wakeBackend().catch(() => {});

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
