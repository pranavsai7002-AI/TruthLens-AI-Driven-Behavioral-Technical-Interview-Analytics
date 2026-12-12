import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Key,
  HelpCircle,
  ShieldCheck,
  BrainCircuit,
  Video,
  LogOut,
  ArrowRight,
  Clock,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { sessionAPI, formatApiError } from '../services/api';
import ServerStatusBanner from '../components/ServerStatusBanner';

const CandidateDashboard = () => {
  const { user, logout, updateProfile } = useAuth();
  const navigate = useNavigate();
  const [sessionCode, setSessionCode] = useState('');
  const [candidateName, setCandidateName] = useState(user?.name || '');
  const [isJoining, setIsJoining] = useState(false);
  const [error, setError] = useState('');
  const [recentSessions, setRecentSessions] = useState([]);

  useEffect(() => {
    sessionAPI
      .list()
      .then((rows) => {
        if (Array.isArray(rows)) setRecentSessions(rows);
      })
      .catch(() => {});
  }, []);

  const handleJoin = async (e) => {
    e.preventDefault();
    const trimmedCode = sessionCode.trim().toUpperCase();
    const trimmedName = candidateName.trim();
    if (!trimmedCode || !trimmedName) {
      setError('Please enter both your full name and the 6-character session code.');
      return;
    }

    setIsJoining(true);
    setError('');

    try {
      updateProfile({ name: trimmedName });
      await sessionAPI.validate(trimmedCode, trimmedName);
      navigate(`/room/${trimmedCode}`);
    } catch (err) {
      setError(
        formatApiError(
          err,
          'Invalid or expired interview code. Please verify with your interviewer.'
        )
      );
      setIsJoining(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 font-sans flex flex-col">
      <nav className="glass border-b border-slate-800/50 px-6 py-4">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-gradient-neon rounded flex items-center justify-center shadow-neon">
              <ShieldCheck className="text-white w-5 h-5" />
            </div>
            <span className="text-xl font-black tracking-tighter text-white uppercase">TruthLens</span>
          </div>
          <div className="flex items-center gap-4">
            <div className="hidden md:flex items-center gap-2 text-slate-300 text-sm font-medium">
              <div className="w-8 h-8 rounded-full bg-slate-800 flex items-center justify-center text-neon-400 font-bold">
                {user?.avatar || 'CN'}
              </div>
              <span>{user?.name}</span>
            </div>
            <button
              type="button"
              onClick={logout}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-800 text-slate-400 hover:text-danger-400 hover:border-danger-500/30 transition-colors text-xs font-semibold"
            >
              <LogOut className="w-4 h-4" />
              <span>Logout</span>
            </button>
          </div>
        </div>
      </nav>

      <main className="flex-1 max-w-7xl mx-auto w-full p-6 lg:p-12 flex flex-col items-center justify-center">
        <div className="w-full max-w-2xl">
          <ServerStatusBanner />

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-center mb-10"
          >
            <h1 className="text-4xl md:text-5xl font-black text-white mb-4 leading-tight">
              Ready for your <span className="text-neon-400 px-2">Interview?</span>
            </h1>
            <p className="text-slate-400 text-lg">
              Enter the 6-character unique session code provided by your interviewer to join the live video room.
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="glass-card p-8 md:p-12 border-neon-400/20 shadow-neon"
          >
            <form onSubmit={handleJoin} className="space-y-6">
              <div className="space-y-6">
                <div>
                  <label className="text-xs font-bold text-slate-500 uppercase tracking-widest block mb-3 text-center">
                    Your Full Name
                  </label>
                  <input
                    type="text"
                    value={candidateName}
                    onChange={(e) => setCandidateName(e.target.value)}
                    placeholder="ENTER YOUR NAME"
                    className="input-dark text-center text-xl font-bold tracking-wider"
                  />
                </div>

                <div>
                  <label className="text-xs font-bold text-slate-500 uppercase tracking-widest block mb-3 text-center">
                    Interview Access Code
                  </label>
                  <div className="relative group">
                    <Key className="absolute left-6 top-1/2 -translate-y-1/2 text-slate-500 w-6 h-6 group-focus-within:text-neon-400 transition-colors" />
                    <input
                      type="text"
                      value={sessionCode}
                      onChange={(e) => setSessionCode(e.target.value.toUpperCase())}
                      placeholder="E.G. XK1R9P"
                      maxLength={10}
                      className="w-full bg-slate-900 border-2 border-slate-800 text-white rounded-2xl px-16 py-6 text-2xl font-black tracking-[0.2em] focus:outline-none focus:border-neon-400/50 focus:ring-4 focus:ring-neon-400/10 transition-all uppercase placeholder:text-slate-700 placeholder:tracking-normal text-center"
                    />
                  </div>
                </div>
              </div>

              {error && (
                <div className="bg-danger-500/10 border border-danger-500/20 text-danger-400 px-4 py-3 rounded-xl text-sm font-medium text-center">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={isJoining || !sessionCode.trim()}
                className="btn-primary w-full py-5 text-xl flex items-center justify-center gap-3 transition-all disabled:opacity-50"
              >
                {isJoining ? (
                  <div className="w-6 h-6 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                ) : (
                  <>
                    Join Interview Room
                    <ArrowRight className="w-6 h-6" />
                  </>
                )}
              </button>
            </form>
          </motion.div>

          {recentSessions.filter((s) => s.status === 'active').length > 0 && (
            <div className="mt-8 glass-card p-6 border-slate-800">
              <div className="text-xs font-bold text-slate-400 uppercase tracking-widest mb-4 flex items-center gap-2">
                <Clock className="w-4 h-4 text-neon-400" /> Active Joined Sessions
              </div>
              <div className="space-y-3">
                {recentSessions
                  .filter((s) => s.status === 'active')
                  .map((s) => (
                    <div
                      key={s.sessionCode}
                      className="flex items-center justify-between bg-slate-900/70 border border-slate-800 rounded-xl px-4 py-3"
                    >
                      <div>
                        <div className="text-sm font-bold text-white">{s.position}</div>
                        <div className="text-xs text-slate-500 font-mono">
                          Code: {s.sessionCode} • Interviewer: {s.interviewer}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => navigate(`/room/${s.sessionCode}`)}
                        className="btn-secondary py-2 px-4 text-xs"
                      >
                        Rejoin
                      </button>
                    </div>
                  ))}
              </div>
            </div>
          )}

          <div className="mt-14 grid md:grid-cols-3 gap-6">
            <InstructionCard
              icon={Video}
              title="Camera & Audio Check"
              text="Ensure your face is well-lit and grant camera/microphone permissions when prompted."
            />
            <InstructionCard
              icon={BrainCircuit}
              title="Expression Insights"
              text="Facial expressions are classified as advisory engagement metrics by the interviewer's AI assistant."
            />
            <InstructionCard
              icon={HelpCircle}
              title="Two-Laptop Ready"
              text="Connects securely over WebRTC from any modern browser using your session code."
            />
          </div>
        </div>
      </main>
    </div>
  );
};

const InstructionCard = ({ icon: Icon, title, text }) => (
  <div className="flex flex-col items-center text-center group">
    <div className="w-12 h-12 rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center mb-4 group-hover:border-neon-400/30 transition-colors">
      <Icon className="w-6 h-6 text-slate-500 group-hover:text-neon-400 transition-colors" />
    </div>
    <h3 className="text-white font-bold text-sm mb-2">{title}</h3>
    <p className="text-slate-500 text-xs leading-relaxed px-4">{text}</p>
  </div>
);

export default CandidateDashboard;
