import { render, screen } from '@testing-library/react';
import App from './App';
import { authAPI, sessionAPI } from './services/api';

beforeEach(() => {
  localStorage.clear();
  window.history.pushState({}, '', '/');
});

afterEach(() => {
  jest.restoreAllMocks();
});

test('renders TruthLens landing page', () => {
  render(<App />);
  const headings = screen.getAllByText(/Behavioral Intelligence/i);
  expect(headings.length).toBeGreaterThan(0);
});

test('renders AuthPage login & role selection at /login', () => {
  window.history.pushState({}, '', '/login');
  render(<App />);
  expect(screen.getByText(/Welcome Back/i)).toBeInTheDocument();
  expect(screen.getByText(/Interviewer/i)).toBeInTheDocument();
  expect(screen.getByText(/Candidate/i)).toBeInTheDocument();
});

test('redirects unauthenticated users from protected dashboard to /auth', () => {
  window.history.pushState({}, '', '/dashboard/interviewer');
  render(<App />);
  expect(screen.getByText(/Welcome Back/i)).toBeInTheDocument();
});

test('blocks candidate role from accessing interviewer-only analytics report route', async () => {
  jest.spyOn(authAPI, 'me').mockResolvedValue({
    id: 'cand-1',
    name: 'Test Candidate',
    email: 'cand@test.com',
    role: 'candidate',
    avatar: 'TC',
  });
  jest.spyOn(sessionAPI, 'list').mockResolvedValue([]);

  localStorage.setItem(
    'truthlens_user',
    JSON.stringify({
      id: 'cand-1',
      name: 'Test Candidate',
      email: 'cand@test.com',
      role: 'candidate',
      avatar: 'TC',
      token: 'fake-token',
    })
  );
  window.history.pushState({}, '', '/report/ABC123');
  render(<App />);
  expect(await screen.findByText(/Interview Access Code/i)).toBeInTheDocument();
});
