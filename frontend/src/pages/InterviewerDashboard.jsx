import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Plus,
  Calendar,
  Users,
  Clock,
  BarChart,
  LogOut,
  Search,
  Download,
  ShieldCheck,
  Video,
  TrendingUp,
  Settings,
  ChevronRight,
  Copy,
  CheckCheck,
  RefreshCw,
  ExternalLink,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { sessionAPI, wakeBackend, formatApiError } from '../services/api';
import ServerStatusBanner from '../components/ServerStatusBanner';

const InterviewerDashboard = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [positionInput, setPositionInput] = useState('Senior Software Engineer');
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [activeTab, setActiveTab] = useState('dashboard');
  const [copiedCode, setCopiedCode] = useState('');
  const [healthInfo, setHealthInfo] = useState(null);

  const fetchSessions = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await sessionAPI.list();
      setSessions(Array.isArray(data) ? data : []);
    } catch (err) {
      setLoadError(formatApiError(err, 'Failed to load interview sessions.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  useEffect(() => {
    if (activeTab === 'settings') {
      wakeBackend().then(setHealthInfo).catch(() => {});
    }
  }, [activeTab]);

  const handleCreateSession = async () => {
    setIsCreating(true);
    setLoadError('');
    try {
      const newSession = await sessionAPI.create({
        position: positionInput.trim() || 'Senior Software Engineer',
      });
      setSessions((prev) => [newSession, ...prev]);
      navigate(`/room/${newSession.sessionCode}`);
    } catch (err) {
      setLoadError(formatApiError(err, 'Failed to create interview session.'));
    } finally {
      setIsCreating(false);
    }
  };

  const handleCopyCode = (code, e) => {
    e?.stopPropagation();
    navigator.clipboard.writeText(code).then(() => {
      setCopiedCode(code);
      setTimeout(() => setCopiedCode(''), 2000);
    });
  };

  const handleDownloadPDF = async (sess, e) => {
    e?.stopPropagation();
    try {
      await sessionAPI.downloadStoredPDF(sess.sessionCode);
    } catch (err) {
      alert(formatApiError(err, 'Unable to download PDF report.'));
    }
  };

  const stats = useMemo(() => {
    const completed = sessions.filter((s) => s.status === 'completed');
    const activeCount = sessions.filter((s) => s.status === 'active').length;
    const withScores = completed.filter((s) => s.scores);
    const avgResilience = withScores.length
      ? Math.round(
          (withScores.reduce((acc, s) => acc + (s.scores.confidence || 0), 0) / withScores.length) * 100
        )
      : 0;
    const avgDurationSec = completed.length
      ? Math.round(completed.reduce((acc, s) => acc + (s.duration || 0), 0) / completed.length)
      : 0;
    const avgDurationMin = Math.round(avgDurationSec / 60);
    return {
      avgResilience: withScores.length ? `${avgResilience}%` : '—',
      totalSessions: sessions.length,
      activeCount,
      avgDuration: completed.length ? `${avgDurationMin}m` : '—',
    };
  }, [sessions]);

  const getStatusStyle = (status) => {
    switch (status) {
      case 'completed':
        return 'bg-cyber-500/10 text-cyber-400 border-cyber-500/20';
      case 'scheduled':
        return 'bg-neon-400/10 text-neon-400 border-neon-400/20';
      case 'active':
        return 'bg-danger-500/10 text-danger-400 border-danger-500/20';
      default:
        return 'bg-slate-700/30 text-slate-400 border-slate-700/50';
    }
  };

  const filteredSessions = sessions.filter((s) => {
    const matchesSearch =
      (s.candidate || 'Pending').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (s.position || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      s.sessionCode.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesStatus = statusFilter === 'all' || s.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  const navItems = [
    { id: 'dashboard', icon: BarChart, label: 'Dashboard' },
    { id: 'history', icon: Clock, label: 'History' },
    { id: 'candidates', icon: Users, label: 'Candidates' },
    { id: 'templates', icon: Video, label: 'Templates' },
    { id: 'settings', icon: Settings, label: 'System Status' },
  ];

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col lg:flex-row font-sans">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex w-72 bg-slate-900 border-r border-slate-800 flex-col py-8 px-6 shrink-0">
        <div className="flex items-center gap-2 mb-12 px-2">
          <div className="w-8 h-8 bg-gradient-neon rounded flex items-center justify-center shadow-neon">
            <ShieldCheck className="text-white w-5 h-5" />
          </div>
          <span className="text-xl font-black tracking-tighter text-white uppercase">TruthLens</span>
        </div>

        <nav className="flex-1 space-y-1">
          {navItems.map((item) => (
            <SidebarItem
              key={item.id}
              icon={item.icon}
              label={item.label}
              active={activeTab === item.id}
              onClick={() => setActiveTab(item.id)}
            />
          ))}
        </nav>

        <div className="mt-auto border-t border-slate-800 pt-6">
          <div className="flex items-center gap-3 px-2 mb-6">
            <div className="w-10 h-10 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-neon-400 font-bold">
              {user?.avatar || 'IN'}
            </div>
            <div className="overflow-hidden">
              <div className="text-sm font-bold text-white truncate">{user?.name}</div>
              <div className="text-xs text-slate-500 truncate">{user?.company || 'Interviewer'}</div>
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-3 px-2 text-slate-400 hover:text-danger-400 transition-colors text-sm font-medium w-full"
          >
            <LogOut className="w-4 h-4" />
            Logout Session
          </button>
        </div>
      </aside>

      {/* Mobile Top Bar */}
      <div className="lg:hidden glass-dark border-b border-slate-800 px-4 py-3 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 bg-gradient-neon rounded flex items-center justify-center">
            <ShieldCheck className="text-white w-4 h-4" />
          </div>
          <span className="text-base font-black tracking-tighter text-white uppercase">TruthLens</span>
        </div>
        <div className="flex items-center gap-2 overflow-x-auto">
          {navItems.slice(0, 4).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveTab(item.id)}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] font-bold uppercase ${
                activeTab === item.id ? 'bg-neon-400/15 text-neon-400' : 'text-slate-400'
              }`}
            >
              {item.label}
            </button>
          ))}
          <button
            type="button"
            onClick={logout}
            title="Logout"
            className="p-1.5 text-slate-400 hover:text-danger-400"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6 lg:p-10 flex flex-col">
        <ServerStatusBanner />

        {loadError && (
          <div className="mb-6 bg-danger-500/10 border border-danger-500/30 text-danger-400 px-4 py-3 rounded-xl text-sm flex items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{loadError}</span>
            </div>
            <button
              type="button"
              onClick={fetchSessions}
              className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-700 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <RefreshCw className="w-3 h-3" /> Retry
            </button>
          </div>
        )}

        {(activeTab === 'dashboard' || activeTab === 'history') && (
          <div className="flex-1">
            <header className="flex flex-col md:flex-row justify-between items-start md:items-center gap-6 mb-10">
              <div>
                <h1 className="text-3xl font-bold text-white mb-2">
                  Welcome Back, {(user?.name || 'Interviewer').split(' ')[0]}
                </h1>
                <p className="text-slate-500 font-medium">
                  Managing {sessions.length} private interview sessions.
                </p>
              </div>
              <div className="flex flex-col sm:flex-row gap-3 w-full md:w-auto">
                <input
                  type="text"
                  value={positionInput}
                  onChange={(e) => setPositionInput(e.target.value)}
                  placeholder="Role / Position"
                  className="input-dark py-2.5 text-sm sm:w-56"
                />
                <button
                  disabled={isCreating}
                  onClick={handleCreateSession}
                  className="btn-primary flex items-center justify-center gap-2 shrink-0"
                >
                  {isCreating ? (
                    <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin"></div>
                  ) : (
                    <>
                      <Plus className="w-5 h-5" />
                      Create New Session
                    </>
                  )}
                </button>
              </div>
            </header>

            {activeTab === 'dashboard' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mb-10">
                <StatCard icon={TrendingUp} label="Avg Confidence" value={stats.avgResilience} sub="Completed sessions" />
                <StatCard icon={BarChart} label="Total Sessions" value={stats.totalSessions} sub="Your records" />
                <StatCard icon={Users} label="Active Rooms" value={stats.activeCount} sub="Ready to join" />
                <StatCard icon={Clock} label="Avg Duration" value={stats.avgDuration} sub="Completed interviews" />
              </div>
            )}

            <section className="card-dark p-0 overflow-hidden border-slate-800">
              <div className="p-6 border-b border-slate-800 flex flex-col md:flex-row justify-between gap-4">
                <h2 className="text-xl font-bold text-white flex items-center gap-2">
                  {activeTab === 'history' ? 'Full Session Archive' : 'Recent Session History'}
                  <span className="text-xs bg-slate-700 text-slate-300 px-2 py-0.5 rounded-full font-normal">
                    {filteredSessions.length}
                  </span>
                </h2>
                <div className="flex flex-wrap gap-3">
                  <div className="relative">
                    <Search className="absolute left-3 top-2.5 w-4 h-4 text-slate-500" />
                    <input
                      type="text"
                      placeholder="Search candidate, role, or code..."
                      className="input-dark py-2 pl-10 text-sm w-full md:w-64"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                  </div>
                  <select
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    className="input-dark py-2 text-sm w-auto"
                  >
                    <option value="all">All Status</option>
                    <option value="active">Active</option>
                    <option value="completed">Completed</option>
                    <option value="expired">Expired</option>
                  </select>
                  <button
                    type="button"
                    onClick={fetchSessions}
                    className="glass p-2 rounded-lg border-slate-700 hover:border-neon-400/50 transition-colors"
                    title="Refresh"
                  >
                    <RefreshCw className={`w-5 h-5 text-slate-400 ${loading ? 'animate-spin' : ''}`} />
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="table-dark">
                  <thead>
                    <tr>
                      <th>Candidate</th>
                      <th>Code</th>
                      <th>Position</th>
                      <th>Date / Time</th>
                      <th>Status</th>
                      <th>Performance</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {loading ? (
                      [...Array(4)].map((_, i) => (
                        <tr key={i}>
                          <td colSpan="7" className="py-5">
                            <div className="skeleton h-4 w-full rounded"></div>
                          </td>
                        </tr>
                      ))
                    ) : filteredSessions.length === 0 ? (
                      <tr>
                        <td colSpan="7" className="py-12 text-center text-slate-500">
                          No interview sessions found. Click <strong>Create New Session</strong> to start one.
                        </td>
                      </tr>
                    ) : (
                      filteredSessions.map((sess) => (
                        <tr
                          key={sess.sessionCode}
                          onClick={() =>
                            sess.status === 'completed'
                              ? navigate(`/report/${sess.sessionCode}`)
                              : navigate(`/room/${sess.sessionCode}`)
                          }
                        >
                          <td className="font-bold text-white">
                            <div className="flex items-center gap-3">
                              <div className="w-8 h-8 rounded-full bg-slate-800 flex items-center justify-center text-xs text-neon-400">
                                {(sess.candidate || 'PE')
                                  .split(' ')
                                  .map((n) => n[0])
                                  .join('')
                                  .slice(0, 2)
                                  .toUpperCase()}
                              </div>
                              <span>{sess.candidate || 'Pending'}</span>
                            </div>
                          </td>
                          <td>
                            <button
                              type="button"
                              onClick={(e) => handleCopyCode(sess.sessionCode, e)}
                              className="inline-flex items-center gap-1.5 font-mono text-xs font-bold text-neon-400 bg-neon-400/10 border border-neon-400/20 px-2.5 py-1 rounded-lg hover:bg-neon-400/20"
                              title="Copy session code"
                            >
                              {sess.sessionCode}
                              {copiedCode === sess.sessionCode ? (
                                <CheckCheck className="w-3 h-3 text-cyber-400" />
                              ) : (
                                <Copy className="w-3 h-3" />
                              )}
                            </button>
                          </td>
                          <td className="text-slate-400 text-xs">{sess.position}</td>
                          <td className="text-slate-400 text-xs">
                            {new Date(sess.createdAt).toLocaleDateString()} <br />
                            <span className="text-[10px] text-slate-600">
                              {new Date(sess.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                            </span>
                          </td>
                          <td>
                            <span
                              className={`px-2 py-1 rounded text-[10px] uppercase font-bold border ${getStatusStyle(
                                sess.status
                              )}`}
                            >
                              {sess.status}
                            </span>
                          </td>
                          <td>
                            {sess.scores ? (
                              <div className="flex flex-col gap-1 w-28">
                                <div className="flex justify-between text-[10px] font-bold">
                                  <span className="text-cyber-400">STB {Math.round(sess.scores.truth * 100)}%</span>
                                  <span className="text-slate-400">CNF {Math.round(sess.scores.confidence * 100)}%</span>
                                </div>
                                <div className="score-bar h-1">
                                  <div
                                    className="score-bar-fill bg-cyber-500"
                                    style={{ width: `${Math.round(sess.scores.truth * 100)}%` }}
                                  ></div>
                                </div>
                              </div>
                            ) : (
                              <span className="text-slate-600 text-xs">In progress / waiting</span>
                            )}
                          </td>
                          <td>
                            <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
                              {sess.status === 'completed' ? (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => navigate(`/report/${sess.sessionCode}`)}
                                    className="p-2 hover:bg-slate-700 rounded-lg text-neon-400 transition-colors"
                                    title="View Analytics Report"
                                  >
                                    <ExternalLink className="w-4 h-4" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={(e) => handleDownloadPDF(sess, e)}
                                    className="p-2 hover:bg-slate-700 rounded-lg text-slate-400 hover:text-white transition-colors"
                                    title="Download PDF Report"
                                  >
                                    <Download className="w-4 h-4" />
                                  </button>
                                </>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => navigate(`/room/${sess.sessionCode}`)}
                                  className="px-3 py-1.5 rounded-lg bg-neon-400/10 border border-neon-400/30 text-neon-400 hover:bg-neon-400/20 text-xs font-bold"
                                >
                                  Enter Room
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {activeTab === 'dashboard' && sessions.length > 0 && (
                <div className="p-4 bg-slate-900/40 border-t border-slate-800 text-center">
                  <button
                    type="button"
                    onClick={() => setActiveTab('history')}
                    className="text-slate-500 text-xs font-medium hover:text-neon-400 flex items-center gap-1 mx-auto"
                  >
                    <Calendar className="w-3 h-3" /> View Full Archive <ChevronRight className="w-3 h-3" />
                  </button>
                </div>
              )}
            </section>
          </div>
        )}

        {activeTab === 'candidates' && (
          <div className="card-dark border-slate-800">
            <h2 className="text-2xl font-bold text-white mb-4">Candidates Directory</h2>
            <p className="text-slate-400 text-sm mb-6">
              Candidates who have joined your private interview sessions.
            </p>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
              {sessions
                .filter((s) => s.candidate && s.candidate !== 'Pending')
                .map((s) => (
                  <div
                    key={s.sessionCode}
                    className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between"
                  >
                    <div>
                      <div className="text-white font-bold">{s.candidate}</div>
                      <div className="text-xs text-slate-500">{s.position}</div>
                      <div className="text-[11px] text-neon-400 font-mono mt-1">
                        {s.sessionCode} • {s.status}
                      </div>
                    </div>
                    {s.status === 'completed' && (
                      <button
                        type="button"
                        onClick={() => navigate(`/report/${s.sessionCode}`)}
                        className="btn-secondary py-1.5 px-3 text-xs"
                      >
                        Report
                      </button>
                    )}
                  </div>
                ))}
            </div>
          </div>
        )}

        {activeTab === 'templates' && (
          <div className="card-dark border-slate-800 max-w-3xl">
            <h2 className="text-2xl font-bold text-white mb-4">Role Interview Templates</h2>
            <p className="text-slate-400 text-sm mb-6">
              Select a role template to quickly create an interview room with pre-seeded behavioral and technical prompts.
            </p>
            <div className="grid sm:grid-cols-2 gap-4">
              {[
                'Senior Software Engineer',
                'Backend Systems Engineer',
                'Frontend React Engineer',
                'Machine Learning Engineer',
              ].map((roleTitle) => (
                <button
                  key={roleTitle}
                  type="button"
                  onClick={() => {
                    setPositionInput(roleTitle);
                    setActiveTab('dashboard');
                  }}
                  className="p-4 rounded-xl bg-slate-900 border border-slate-800 hover:border-neon-400/50 text-left transition-all"
                >
                  <div className="text-white font-bold mb-1">{roleTitle}</div>
                  <div className="text-xs text-slate-500">Click to apply to new session creator</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'settings' && (
          <div className="card-dark border-slate-800 max-w-3xl space-y-6">
            <div>
              <h2 className="text-2xl font-bold text-white mb-2">System & AI Engine Status</h2>
              <p className="text-slate-400 text-sm">
                Live health telemetry for your Render backend, Supabase PostgreSQL connection, and CNN-BiLSTM + SE Attention model.
              </p>
            </div>
            <div className="grid sm:grid-cols-2 gap-4 text-sm">
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-xs text-slate-500 uppercase font-bold mb-1">Database Mode</div>
                <div className="text-white font-mono">
                  {healthInfo?.database?.mode || 'Checking...'} (
                  {healthInfo?.database?.connected ? 'Connected' : 'Disconnected'})
                </div>
              </div>
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-xs text-slate-500 uppercase font-bold mb-1">AI Model</div>
                <div className="text-neon-400 font-mono">
                  {healthInfo?.model?.architecture || 'CNN-BiLSTM + SE Attention'}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  Weights: {healthInfo?.model?.weights_file || 'emotion_model_omni_mlx.npz'}
                </div>
              </div>
            </div>
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 text-xs text-slate-400 leading-relaxed">
              <strong className="text-white">Ethical Guideline:</strong> Facial-expression outputs represent estimated
              7-class classifications (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`) and advisory
              composure indicators — never proof of honesty, deception, or psychological state.
            </div>
          </div>
        )}
      </main>
    </div>
  );
};

const SidebarItem = ({ icon: Icon, label, active = false, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    className={`w-full flex items-center gap-4 px-4 py-3 rounded-xl transition-all ${
      active
        ? 'bg-neon-400/10 text-neon-400 border border-neon-400/20'
        : 'text-slate-400 hover:text-white hover:bg-slate-800'
    }`}
  >
    <Icon className="w-5 h-5" />
    <span className="font-bold text-sm tracking-wide uppercase">{label}</span>
  </button>
);

const StatCard = ({ icon: Icon, label, value, sub }) => (
  <motion.div
    whileHover={{ y: -4 }}
    className="card-dark p-5 border-slate-800 flex items-center justify-between"
  >
    <div>
      <div className="text-xs font-semibold text-slate-500 uppercase tracking-widest mb-1">{label}</div>
      <div className="text-2xl font-black text-white">{value}</div>
      <div className="text-[10px] mt-1 font-medium text-slate-500">{sub}</div>
    </div>
    <div className="w-12 h-12 bg-slate-900 rounded-2xl flex items-center justify-center border border-slate-800">
      <Icon className="w-6 h-6 text-neon-400" />
    </div>
  </motion.div>
);

export default InterviewerDashboard;
