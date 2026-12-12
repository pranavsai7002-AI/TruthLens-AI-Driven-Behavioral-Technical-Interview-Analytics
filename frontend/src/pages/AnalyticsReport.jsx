import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Download,
  Share2,
  Calendar,
  Clock,
  Target,
  Activity,
  ShieldCheck,
  ArrowLeft,
  PieChart as PieIcon,
  CheckCircle2,
  RefreshCw,
  FileText,
} from 'lucide-react';
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  AreaChart,
  Area,
} from 'recharts';
import { sessionAPI, formatApiError } from '../services/api';
import ServerStatusBanner from '../components/ServerStatusBanner';

const COLORS = ['#38bdf8', '#10b981', '#f87171', '#fbbf24', '#a855f7', '#f472b6', '#94a3b8'];

const AnalyticsReport = () => {
  const { sessionCode } = useParams();
  const navigate = useNavigate();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');
  const [copiedLink, setCopiedLink] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);

  const fetchReport = useCallback(async () => {
    setLoading(true);
    setFetchError('');
    try {
      const data = await sessionAPI.getReport(sessionCode);
      setReport(data);
    } catch (err) {
      setFetchError(formatApiError(err, 'Unable to load session analytics report.'));
    } finally {
      setLoading(false);
    }
  }, [sessionCode]);

  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  const handleShareLink = () => {
    navigator.clipboard.writeText(window.location.href).then(() => {
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    });
  };

  const handleDownloadStoredPDF = async () => {
    setDownloadingPdf(true);
    try {
      await sessionAPI.downloadStoredPDF(sessionCode);
    } catch (err) {
      // Fallback to client-side jsPDF export if storage download unavailable
      try {
        const { downloadSessionPDF } = await import('../services/pdfUtils');
        downloadSessionPDF({
          sessionCode,
          candidateName: report?.candidateName || report?.candidate || 'Candidate',
          interviewerName: report?.interviewerName || report?.interviewer || 'Interviewer',
          duration: report?.duration || 0,
          aggregateStats: report?.aggregateStats || {},
          emotionHistory: report?.emotionHistory || [],
          technicalScore: report?.technicalScore,
          communicationScore: report?.communicationScore,
          finalFeedback: report?.finalFeedback || '',
          endTime: report?.completedAt || new Date().toISOString(),
        });
      } catch (_) {
        alert(formatApiError(err, 'PDF download failed.'));
      }
    } finally {
      setDownloadingPdf(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-10">
        <div className="w-16 h-16 border-4 border-slate-800 border-t-neon-400 rounded-full animate-spin mb-6"></div>
        <div className="text-slate-400 font-bold uppercase tracking-widest text-sm">Loading Interview Report...</div>
      </div>
    );
  }

  if (fetchError || !report) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-10 text-center">
        <ShieldCheck className="w-16 h-16 text-danger-400 mb-6 opacity-40" />
        <h2 className="text-2xl font-bold text-white mb-2">Report Unavailable</h2>
        <p className="text-slate-400 mb-8 max-w-md text-sm">
          {fetchError || 'This session report could not be found or you do not have permission to view it.'}
        </p>
        <div className="flex gap-3">
          <button onClick={fetchReport} className="btn-secondary flex items-center gap-2">
            <RefreshCw className="w-4 h-4" /> Retry
          </button>
          <button onClick={() => navigate('/dashboard/interviewer')} className="btn-primary">
            Return to Dashboard
          </button>
        </div>
      </div>
    );
  }

  const aggregateStats = report.aggregateStats || {
    totalFrames: 0,
    dominantEmotion: report.dominantEmotion || 'neutral',
    avgConfidence: 0,
    avgStress: 0,
    avgTruth: 0,
    consistencyScore: 0,
    emotionCounts: {},
  };
  const emotionHistory = report.emotionHistory || [];
  const questions = report.questions || [];
  const emotionEntries = Object.entries(aggregateStats.emotionCounts || {});

  return (
    <div className="min-h-screen bg-slate-950 text-slate-200 font-sans pb-20">
      <header className="glass-dark border-b border-slate-800/50 py-5 px-6 sticky top-0 z-20">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div className="flex items-center gap-4">
            <button
              onClick={() => navigate('/dashboard/interviewer')}
              className="p-2 hover:bg-slate-800 rounded-lg transition-colors text-slate-400"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-xl font-black text-white uppercase tracking-tighter">Session Analytics</h1>
              <p className="text-xs text-slate-500 font-bold font-mono">SESSION CODE: {sessionCode}</p>
            </div>
          </div>

          <div className="flex gap-3">
            <button onClick={handleShareLink} className="btn-secondary py-2 flex items-center gap-2 text-sm border-slate-700">
              <Share2 className="w-4 h-4" /> {copiedLink ? 'Copied!' : 'Copy Link'}
            </button>
            <button
              onClick={handleDownloadStoredPDF}
              disabled={downloadingPdf}
              className="btn-primary py-2 flex items-center gap-2 text-sm"
            >
              <Download className="w-4 h-4" /> {downloadingPdf ? 'Preparing PDF...' : 'Download PDF Report'}
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 pt-8">
        <ServerStatusBanner />

        {/* TOP OVERVIEW */}
        <div className="grid lg:grid-cols-3 gap-8 mb-10">
          <div className="lg:col-span-2 card-dark flex flex-col md:flex-row gap-8 items-center p-8 border-slate-800">
            <div className="w-28 h-28 rounded-3xl bg-gradient-neon flex items-center justify-center text-3xl font-black text-white shadow-neon-strong shrink-0">
              {((report.candidateName || report.candidate || 'CN')
                .split(' ')
                .map((n) => n[0])
                .join('')
                .substring(0, 2) || 'CN'
              ).toUpperCase()}
            </div>
            <div className="flex-1 text-center md:text-left">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyber-500/10 text-cyber-400 text-[10px] font-black uppercase tracking-widest mb-3">
                Persisted Supabase Report <CheckCircle2 className="w-3 h-3" />
              </div>
              <h2 className="text-3xl md:text-4xl font-black text-white mb-2 leading-none">
                {report.candidateName || report.candidate || 'Candidate'}
              </h2>
              <p className="text-slate-400 font-medium mb-6">Position: {report.position || 'Software Engineer'}</p>

              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div>
                  <div className="text-[10px] font-bold text-slate-600 uppercase tracking-widest mb-1">Duration</div>
                  <div className="text-white font-mono flex items-center justify-center md:justify-start gap-1.5 text-sm">
                    <Clock className="w-3.5 h-3.5 text-neon-400" />
                    {report.duration ? `${Math.floor(report.duration / 60)}:${String(report.duration % 60).padStart(2, '0')}` : '0:00'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] font-bold text-slate-600 uppercase tracking-widest mb-1">Date</div>
                  <div className="text-white font-mono flex items-center justify-center md:justify-start gap-1.5 text-sm">
                    <Calendar className="w-3.5 h-3.5 text-neon-400" />
                    {report.createdAt ? new Date(report.createdAt).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : 'Unknown'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] font-bold text-slate-600 uppercase tracking-widest mb-1">Technical</div>
                  <div className="text-neon-400 font-mono font-bold text-sm">
                    {report.technicalScore !== undefined ? `${Math.round(report.technicalScore)} / 100` : '—'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] font-bold text-slate-600 uppercase tracking-widest mb-1">Communication</div>
                  <div className="text-cyber-400 font-mono font-bold text-sm">
                    {report.communicationScore !== undefined ? `${Math.round(report.communicationScore)} / 100` : '—'}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="card-dark border-neon-400/20 shadow-neon flex flex-col items-center justify-center text-center p-8 bg-neon-400/5">
            <div className="mb-4 text-[10px] font-black text-neon-400 uppercase tracking-[0.25em]">Behavioral Stability Index</div>
            <div className="relative w-32 h-32 flex items-center justify-center mb-4">
              <svg className="w-full h-full -rotate-90">
                <circle cx="64" cy="64" r="58" className="stroke-slate-800 fill-none" strokeWidth="12" />
                <circle
                  cx="64"
                  cy="64"
                  r="58"
                  className="stroke-neon-400 fill-none transition-all duration-1000"
                  strokeWidth="12"
                  strokeDasharray={364}
                  strokeDashoffset={364 - 364 * (aggregateStats.avgTruth || 0)}
                  strokeLinecap="round"
                />
              </svg>
              <span className="absolute text-3xl font-black text-white">
                {Math.round((aggregateStats.avgTruth || 0) * 100)}%
              </span>
            </div>
            <div className="text-xs font-medium text-slate-400">
              Estimated facial composure index across {aggregateStats.totalFrames || 0} frames.
            </div>
          </div>
        </div>

        {/* DETAILED METRICS */}
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6 mb-10">
          <ReportStat
            label="Avg Confidence"
            value={((aggregateStats.avgConfidence || 0) * 100).toFixed(1) + '%'}
            desc="Model expression certainty"
            color="neon"
          />
          <ReportStat
            label="Stress Indicator"
            value={((aggregateStats.avgStress || 0) * 100).toFixed(1) + '%'}
            desc="Estimated facial tension"
            color="danger"
          />
          <ReportStat
            label="Dominant Expression"
            value={aggregateStats.dominantEmotion || 'neutral'}
            desc="Most frequent 7-class mode"
            color="cyber"
            uppercase
          />
          <ReportStat
            label="Temporal Stability"
            value={((aggregateStats.consistencyScore || 0) * 100).toFixed(1) + '%'}
            desc="Sequence smoothness"
            color="neon"
          />
        </div>

        {/* CHARTS */}
        <div className="grid lg:grid-cols-3 gap-8 mb-10">
          <div className="lg:col-span-2 card-dark border-slate-800 p-8">
            <div className="flex justify-between items-center mb-6">
              <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2">
                <Activity className="w-4 h-4 text-neon-400" />
                Expression Timeline
              </h3>
              <div className="flex gap-4 text-[10px] font-bold">
                <div className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-neon-400"></span> Stability
                </div>
                <div className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-danger-400"></span> Stress
                </div>
              </div>
            </div>
            <div className="h-72 w-full">
              {emotionHistory.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={emotionHistory}>
                    <defs>
                      <linearGradient id="colorTruth" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.2} />
                        <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="colorStress" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f87171" stopOpacity={0.1} />
                        <stop offset="95%" stopColor="#f87171" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#1e293b" />
                    <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px' }} />
                    <Area type="monotone" dataKey="truth" stroke="#38bdf8" fillOpacity={1} fill="url(#colorTruth)" strokeWidth={2} />
                    <Area type="monotone" dataKey="stress" stroke="#f87171" fillOpacity={1} fill="url(#colorStress)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-slate-500 text-sm">
                  No frame timeline samples recorded for this session.
                </div>
              )}
            </div>
          </div>

          <div className="card-dark border-slate-800 p-8 flex flex-col">
            <h3 className="text-sm font-black text-white uppercase tracking-widest flex items-center gap-2 mb-6">
              <PieIcon className="w-4 h-4 text-neon-400" />
              7-Class Distribution
            </h3>
            <div className="flex-1 min-h-[220px]">
              {emotionEntries.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={emotionEntries.map(([name, value]) => ({ name, value }))}
                      cx="50%"
                      cy="50%"
                      innerRadius={55}
                      outerRadius={78}
                      paddingAngle={5}
                      dataKey="value"
                    >
                      {emotionEntries.map((_, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-slate-500 text-sm">No distribution data</div>
              )}
            </div>
            <div className="grid grid-cols-2 gap-y-2 mt-4">
              {emotionEntries.map(([name, val], i) => (
                <div key={name} className="flex items-center gap-2 text-[10px] font-bold uppercase">
                  <span className="w-2 h-2 rounded-full" style={{ backgroundColor: COLORS[i % COLORS.length] }}></span>
                  <span className="text-slate-500">{name}:</span>
                  <span className="text-white">{val}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* QUESTIONS & FEEDBACK */}
        <div className="grid lg:grid-cols-2 gap-8 mb-10">
          <div className="card-dark border-slate-800 p-6">
            <h3 className="text-sm font-black text-white uppercase tracking-widest mb-4 flex items-center gap-2">
              <FileText className="w-4 h-4 text-neon-400" /> Questions & Candidate Notes
            </h3>
            {questions.length === 0 ? (
              <p className="text-slate-500 text-sm">No questions recorded.</p>
            ) : (
              <div className="space-y-3">
                {questions.map((q, idx) => (
                  <div key={q.id || idx} className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-xs font-bold text-neon-400 uppercase mb-1">
                      Q{idx + 1} • {q.question_type || 'behavioral'}
                    </div>
                    <div className="text-sm text-white font-semibold mb-1">{q.question}</div>
                    <div className="text-xs text-slate-400">
                      Answer Notes: {q.candidate_answer || '—'}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card-dark border-slate-800 p-6 flex flex-col justify-between gap-4">
            <div>
              <h3 className="text-sm font-black text-white uppercase tracking-widest mb-3 flex items-center gap-2">
                <Target className="w-4 h-4 text-cyber-400" /> Interviewer Assessment
              </h3>
              <p className="text-sm text-slate-300 leading-relaxed">
                {report.finalFeedback || 'No written interviewer feedback was submitted for this session.'}
              </p>
              {report.reportPath && (
                <p className="text-xs text-slate-500 font-mono mt-4 break-all">
                  Stored Path: {report.reportPath}
                </p>
              )}
            </div>
            <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-400 leading-relaxed">
              <strong className="text-white">Ethical Notice:</strong> Emotion classifications are estimated facial-expression
              signals generated by the TruthLens CNN-BiLSTM + SE Attention model, not proof of honesty, deception, or
              psychological state.
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};

const ReportStat = ({ label, value, desc, color, uppercase = false }) => {
  const colorMap = {
    neon: 'text-neon-400',
    cyber: 'text-cyber-400',
    danger: 'text-danger-400',
  };

  return (
    <div className="card-dark border-slate-800 hover:border-slate-700 transition-all p-6">
      <div className="text-[10px] font-black text-slate-500 uppercase tracking-[0.2em] mb-3">{label}</div>
      <div className={`text-3xl font-black mb-1 ${colorMap[color]} ${uppercase ? 'uppercase' : ''}`}>{value}</div>
      <div className="text-[10px] text-slate-600 font-medium">{desc}</div>
    </div>
  );
};

export default AnalyticsReport;
