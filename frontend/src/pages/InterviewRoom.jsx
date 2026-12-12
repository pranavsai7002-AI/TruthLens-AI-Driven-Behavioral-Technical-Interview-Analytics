import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Mic,
  MicOff,
  Video as VideoIcon,
  VideoOff,
  PhoneOff,
  MessageCircle,
  BarChart2,
  Monitor,
  Users,
  Brain,
  ChevronRight,
  ShieldAlert,
  Clock,
  Send,
  Activity,
  Maximize2,
  Download,
  Wifi,
  WifiOff,
  Copy,
  CheckCheck,
  Plus,
  Save,
} from 'lucide-react';
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as ChartTooltip,
  ResponsiveContainer,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  Radar,
  AreaChart,
  Area,
} from 'recharts';

import { useAuth } from '../context/AuthContext';
import { useInterview } from '../context/InterviewContext';
import { useWebRTC } from '../hooks/useWebRTC';
import { useEmotionAnalysis } from '../hooks/useEmotionAnalysis';
import { sessionAPI, formatApiError } from '../services/api';

const InterviewRoom = () => {
  const { code } = useParams();
  const navigate = useNavigate();
  const { user, updateProfile } = useAuth();
  const {
    startSession,
    endSession,
    analyticsData,
    emotionHistory,
    aggregateStats,
    setParticipantNames,
    messages,
    sendMessage,
    receiveMessage,
    chatOpen,
    setChatOpen,
    unreadCount,
    micOn,
    setMicOn,
    cameraOn,
    setCameraOn,
    screenSharing,
    setScreenSharing,
    analyticsOpen,
    setAnalyticsOpen,
    currentQuestion,
    currentQuestionObj,
    nextQuestion,
    currentQuestionIdx,
    questions,
    setQuestions,
    setCurrentQuestionIdx,
    updateCurrentAnswer,
    technicalScore,
    setTechnicalScore,
    communicationScore,
    setCommunicationScore,
    finalFeedback,
    setFinalFeedback,
  } = useInterview();

  const [sessionTime, setSessionTime] = useState(0);
  const [chatInput, setChatInput] = useState('');
  const [codeCopied, setCodeCopied] = useState(false);
  const [nameInput, setNameInput] = useState(user?.name || '');
  const [showNameModal, setShowNameModal] = useState(!user?.name);
  const [roomAuthError, setRoomAuthError] = useState('');
  const [roomValidated, setRoomValidated] = useState(false);

  const [answerDraft, setAnswerDraft] = useState('');
  const [answerSaved, setAnswerSaved] = useState(false);
  const [newQuestionText, setNewQuestionText] = useState('');
  const [showEndModal, setShowEndModal] = useState(false);
  const [isEnding, setIsEnding] = useState(false);
  const [endError, setEndError] = useState('');

  const chatEndRef = useRef(null);
  const effectiveName = user?.name || nameInput;
  const activeCode = showNameModal || !roomValidated ? '' : code;

  // Validate room access upon entry
  useEffect(() => {
    if (!code || showNameModal) return;
    let active = true;
    sessionAPI
      .validate(code, effectiveName)
      .then(() => {
        if (active) {
          setRoomValidated(true);
          setRoomAuthError('');
        }
      })
      .catch((err) => {
        if (active) {
          setRoomAuthError(formatApiError(err, 'Unable to join this interview session.'));
        }
      });
    return () => {
      active = false;
    };
  }, [code, showNameModal, effectiveName]);

  const handleQuestionSync = useCallback(
    (data) => {
      if (Array.isArray(data.questions)) {
        setQuestions(data.questions);
      }
      if (typeof data.index === 'number') {
        setCurrentQuestionIdx(data.index);
      }
    },
    [setQuestions, setCurrentQuestionIdx]
  );

  const handleAnswerSync = useCallback(
    (data) => {
      if (data.questionId) {
        updateCurrentAnswer(data.questionId, data.answer || '');
      }
    },
    [updateCurrentAnswer]
  );

  const {
    localVideoRef,
    remoteVideoRef,
    remoteConnected,
    remoteName,
    toggleMic,
    toggleCamera,
    startScreenShare,
    stopScreenShare,
    captureFrameAsBlob,
    sendChatMessage,
    sendQuestionSync,
    sendAnswerSync,
    audioLevel,
    wsStatus,
    turnConfigured,
    loading,
    error,
  } = useWebRTC({
    role: user?.role || 'candidate',
    sessionCode: activeCode,
    userName: effectiveName,
    onChatMessage: (data) => receiveMessage(data.text, data.senderName, data.senderId),
    onQuestionSync: handleQuestionSync,
    onAnswerSync: handleAnswerSync,
  });

  const { aiStatus, faceDetected, error: aiError } = useEmotionAnalysis({
    active: !showNameModal && roomValidated && user?.role === 'interviewer' && remoteConnected,
    captureFrameAsBlob,
    videoRef: remoteVideoRef,
    sessionCode: code,
  });

  // Start timer once validated — NEVER endSession() on StrictMode unmount!
  useEffect(() => {
    if (!roomValidated || !code) return;
    startSession(code.toUpperCase());
    const iv = setInterval(() => setSessionTime((p) => p + 1), 1000);
    return () => clearInterval(iv);
  }, [code, roomValidated, startSession]);

  useEffect(() => {
    setAnswerDraft(currentQuestionObj?.candidate_answer || '');
    setAnswerSaved(false);
  }, [currentQuestionIdx, currentQuestionObj]);

  useEffect(() => {
    const cName = user?.role === 'interviewer' ? remoteName : effectiveName;
    const iName = user?.role === 'interviewer' ? effectiveName : remoteName;
    setParticipantNames(cName, iName);
  }, [user?.role, effectiveName, remoteName, setParticipantNames]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleToggleMic = () => {
    toggleMic();
    setMicOn((p) => !p);
  };
  const handleToggleCamera = () => {
    toggleCamera();
    setCameraOn((p) => !p);
  };
  const handleToggleScreen = () => {
    if (screenSharing) stopScreenShare();
    else startScreenShare();
    setScreenSharing((p) => !p);
  };

  const copyCode = () => {
    const joinLink = `${window.location.origin}/room/${code}`;
    navigator.clipboard.writeText(joinLink).then(() => {
      setCodeCopied(true);
      setTimeout(() => setCodeCopied(false), 2000);
    });
  };

  const handleSendMessage = (e) => {
    e.preventDefault();
    if (!chatInput.trim()) return;
    sendMessage(chatInput, effectiveName, user.id);
    sendChatMessage(chatInput, user.id, effectiveName);
    setChatInput('');
  };

  const handleNextQuestion = () => {
    const nextIdx = Math.min(currentQuestionIdx + 1, questions.length - 1);
    nextQuestion();
    sendQuestionSync(nextIdx, questions);
  };

  const handleAddQuestion = async (e) => {
    e.preventDefault();
    if (!newQuestionText.trim()) return;
    try {
      const added = await sessionAPI.addQuestion(code, newQuestionText.trim(), 'custom');
      const updatedList = [...questions, added];
      setQuestions(updatedList);
      const nextIdx = updatedList.length - 1;
      setCurrentQuestionIdx(nextIdx);
      sendQuestionSync(nextIdx, updatedList);
      setNewQuestionText('');
    } catch (err) {
      alert(formatApiError(err, 'Could not add question.'));
    }
  };

  const handleSaveCandidateAnswer = async (e) => {
    e.preventDefault();
    if (!currentQuestionObj?.id) return;
    try {
      await sessionAPI.saveAnswer(code, currentQuestionObj.id, answerDraft);
      updateCurrentAnswer(currentQuestionObj.id, answerDraft);
      sendAnswerSync(currentQuestionObj.id, answerDraft);
      setAnswerSaved(true);
      setTimeout(() => setAnswerSaved(false), 2000);
    } catch (err) {
      alert(formatApiError(err, 'Could not save answer.'));
    }
  };

  const handleDownloadPDF = useCallback(async () => {
    const { downloadSessionPDF } = await import('../services/pdfUtils');
    downloadSessionPDF({
      sessionCode: code,
      candidateName: user?.role === 'interviewer' ? remoteName || 'Candidate' : effectiveName,
      interviewerName: user?.role === 'interviewer' ? effectiveName : remoteName || 'Interviewer',
      duration: sessionTime,
      aggregateStats,
      emotionHistory,
      technicalScore,
      communicationScore,
      finalFeedback,
      endTime: new Date().toISOString(),
    });
  }, [
    code,
    user?.role,
    remoteName,
    effectiveName,
    sessionTime,
    aggregateStats,
    emotionHistory,
    technicalScore,
    communicationScore,
    finalFeedback,
  ]);

  const handleConfirmEndSession = async () => {
    setIsEnding(true);
    setEndError('');
    try {
      await endSession('interviewer');
      navigate(`/report/${code.toUpperCase()}`);
    } catch (err) {
      setEndError(formatApiError(err, 'Failed to save session results.'));
      setIsEnding(false);
    }
  };

  const handleEndClick = () => {
    if (user?.role === 'interviewer') {
      setShowEndModal(true);
    } else {
      endSession('candidate');
      navigate('/dashboard/candidate');
    }
  };

  const formatTime = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

  const remoteLabel =
    user?.role === 'interviewer' ? `Candidate: ${remoteName || '—'}` : `Interviewer: ${remoteName || '—'}`;

  const handleConfirmName = () => {
    const trimmed = nameInput.trim();
    if (!trimmed) return;
    updateProfile({ name: trimmed });
    setShowNameModal(false);
  };

  if (roomAuthError) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-6 text-center">
        <div className="glass-card p-10 max-w-md border-danger-500/30">
          <ShieldAlert className="w-12 h-12 text-danger-400 mx-auto mb-4" />
          <h2 className="text-2xl font-bold text-white mb-2">Session Access Blocked</h2>
          <p className="text-slate-400 text-sm mb-6">{roomAuthError}</p>
          <button
            type="button"
            onClick={() =>
              navigate(user?.role === 'interviewer' ? '/dashboard/interviewer' : '/dashboard/candidate')
            }
            className="btn-primary px-6 py-3"
          >
            Return to Dashboard
          </button>
        </div>
      </div>
    );
  }

  if (showNameModal) {
    return (
      <div className="h-screen bg-slate-950 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="glass-card p-8 md:p-10 w-full max-w-md border-neon-400/20 shadow-neon"
        >
          <div className="flex items-center gap-3 mb-8">
            <div className="w-12 h-12 bg-gradient-neon rounded-2xl flex items-center justify-center shadow-neon">
              <Users className="text-white w-6 h-6" />
            </div>
            <div>
              <div className="text-white font-black text-xl">Join Interview Room</div>
              <div className="text-slate-500 text-xs mt-0.5">
                Session: <span className="text-neon-400 font-mono font-bold">{code}</span>
              </div>
            </div>
          </div>

          <div className="mb-6">
            <label className="text-xs font-bold text-slate-500 uppercase tracking-widest block mb-3">
              Your Display Name
            </label>
            <input
              type="text"
              value={nameInput}
              onChange={(e) => setNameInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleConfirmName()}
              placeholder="Enter your full name…"
              className="input-dark text-lg font-bold tracking-wide"
              autoFocus
            />
          </div>

          <button
            onClick={handleConfirmName}
            disabled={!nameInput.trim()}
            className="btn-primary w-full py-4 text-base flex items-center justify-center gap-2 disabled:opacity-40"
          >
            <Activity className="w-4 h-4" />
            Enter Room
          </button>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="h-screen bg-slate-950 flex flex-col overflow-hidden text-slate-200 font-sans">
      {/* TOP BAR */}
      <header className="h-16 glass-dark border-b border-slate-800/50 flex items-center justify-between px-4 sm:px-6 z-10 shrink-0 gap-2">
        <div className="flex items-center gap-3 sm:gap-5">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-gradient-neon rounded flex items-center justify-center shadow-neon">
              <Activity className="text-white w-5 h-5" />
            </div>
            <span className="text-lg font-black tracking-tighter text-white uppercase hidden sm:inline">TruthLens</span>
          </div>
          <div className="h-6 w-px bg-slate-800 hidden sm:block" />
          <div className="flex items-center gap-2 sm:gap-3">
            <span className="text-xs font-bold text-slate-400 uppercase tracking-widest bg-slate-900 px-2 py-1 rounded font-mono">
              {code}
            </span>
            <div className="flex items-center gap-1.5 text-neon-400 font-mono text-xs sm:text-sm px-2.5 py-1 bg-neon-400/5 rounded-full border border-neon-400/10">
              <Clock className="w-3.5 h-3.5" />
              {formatTime(sessionTime)}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <div
            className={`hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs font-medium ${
              wsStatus === 'connected'
                ? 'border-cyber-500/30 bg-cyber-500/5 text-cyber-400'
                : 'border-amber-500/30 bg-amber-500/5 text-amber-400'
            }`}
            title={turnConfigured ? 'STUN + TURN relay configured' : 'STUN P2P configured'}
          >
            {wsStatus === 'connected' ? (
              <>
                <Wifi className="w-3 h-3" /> Signaling Ready
              </>
            ) : (
              <>
                <WifiOff className="w-3 h-3" /> {wsStatus === 'reconnecting' ? 'Reconnecting...' : 'Connecting...'}
              </>
            )}
          </div>

          {user?.role === 'interviewer' && (
            <button
              onClick={handleDownloadPDF}
              className="btn-secondary py-1.5 px-3 sm:px-4 text-xs hidden md:flex items-center gap-2"
            >
              <Download className="w-3.5 h-3.5" />
              Draft PDF
            </button>
          )}

          <button onClick={handleEndClick} className="btn-danger py-1.5 px-3 sm:px-4 text-xs flex items-center gap-2">
            <PhoneOff className="w-3.5 h-3.5" />
            <span>{user?.role === 'interviewer' ? 'End Session' : 'Leave'}</span>
          </button>
        </div>
      </header>

      {/* MAIN STAGE */}
      <div className="flex-1 flex overflow-hidden relative">
        <div className="flex-1 flex flex-col gap-0 p-3 sm:p-4 relative min-w-0">
          {error && (
            <div className="mb-3 px-4 py-2.5 rounded-xl bg-danger-500/10 border border-danger-500/30 text-danger-400 text-xs sm:text-sm font-medium">
              ⚠ {error}
            </div>
          )}

          {loading && (
            <div className="absolute inset-0 flex items-center justify-center bg-slate-950/80 z-50 backdrop-blur-sm">
              <div className="flex flex-col items-center gap-4">
                <div className="w-12 h-12 border-4 border-slate-800 border-t-neon-400 rounded-full animate-spin" />
                <p className="text-slate-400 text-sm font-medium">Setting up camera & WebRTC signaling…</p>
              </div>
            </div>
          )}

          {/* REMOTE VIDEO */}
          <div className="flex-1 rounded-2xl bg-slate-900 border border-slate-800 relative overflow-hidden group shadow-glass min-h-0">
            {user?.role === 'interviewer' && remoteConnected && (
              <motion.div
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                className="absolute top-4 left-4 z-10 flex flex-col gap-2"
              >
                <div className="glass border-neon-400/20 px-4 py-2 rounded-xl flex items-center gap-3">
                  <Brain className="w-5 h-5 text-neon-400" />
                  <div>
                    <div className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">
                      {aiStatus === 'waking'
                        ? 'AI Server Waking...'
                        : aiStatus === 'no_face'
                        ? 'No Face In Frame'
                        : 'Estimated Expression'}
                    </div>
                    <div className="text-white font-black text-sm uppercase tracking-wider flex items-center gap-2">
                      {analyticsData.emotion}
                      <span className={faceDetected ? 'live-dot-green' : 'live-dot'} />
                    </div>
                  </div>
                </div>
                {aiError && (
                  <div className="px-3 py-1 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 text-[11px]">
                    {aiError}
                  </div>
                )}
              </motion.div>
            )}

            <video
              ref={remoteVideoRef}
              autoPlay
              playsInline
              className="absolute inset-0 w-full h-full object-cover transition-opacity duration-700"
              style={{ opacity: remoteConnected ? 1 : 0 }}
            />

            {!remoteConnected && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-5 text-center p-6 bg-slate-900 z-10">
                <div className="w-16 h-16 border-4 border-slate-800 border-t-neon-400 rounded-full animate-spin" />
                <div>
                  <div className="text-white font-bold text-xl mb-1">
                    Waiting for {user?.role === 'interviewer' ? 'candidate' : 'interviewer'}…
                  </div>
                  <div className="text-slate-500 text-sm">
                    {wsStatus === 'connected'
                      ? 'Room connected — share the session code below'
                      : 'Establishing encrypted WebSocket signaling…'}
                  </div>
                </div>

                {user?.role === 'interviewer' && (
                  <div className="flex flex-col items-center gap-3 max-w-full">
                    <div className="flex flex-wrap items-center justify-center gap-3">
                      <div className="text-neon-400 font-mono text-lg font-black tracking-widest px-5 py-2.5 bg-neon-400/5 border border-neon-400/20 rounded-2xl">
                        {code}
                      </div>
                      <button
                        onClick={copyCode}
                        className="flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm font-bold"
                      >
                        {codeCopied ? (
                          <>
                            <CheckCheck className="w-4 h-4 text-cyber-400" /> Copied Link!
                          </>
                        ) : (
                          <>
                            <Copy className="w-4 h-4" /> Copy Invite Link
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {remoteConnected && (
              <div className="absolute bottom-4 left-4 z-10 px-3 py-1.5 rounded-lg glass-dark border border-slate-800 text-xs font-bold text-white flex items-center gap-2">
                <Users className="w-3.5 h-3.5 text-neon-400" />
                {remoteLabel}
              </div>
            )}
          </div>

          {/* QUESTION & ANSWER CARD */}
          <div className="mt-3 glass-card border-neon-400/10 p-4 sm:px-6 sm:py-4 relative shrink-0">
            <div className="absolute left-0 top-0 bottom-0 w-1 bg-neon-400" />
            <div className="flex flex-col gap-3">
              <div className="flex justify-between items-center gap-2">
                <span className="text-[10px] font-bold text-neon-400 uppercase tracking-[0.2em]">
                  Active Prompt ({currentQuestionObj?.question_type || 'behavioral'})
                </span>
                <span className="text-[10px] font-bold text-slate-500 uppercase">
                  {currentQuestionIdx + 1} / {questions.length}
                </span>
              </div>
              <div className="flex items-center justify-between gap-4">
                <h2 className="text-base sm:text-xl font-bold text-white leading-snug">{currentQuestion}</h2>
                {user?.role === 'interviewer' && (
                  <button
                    onClick={handleNextQuestion}
                    className="btn-primary p-3 rounded-full shrink-0"
                    title="Next Question"
                  >
                    <ChevronRight className="w-5 h-5" />
                  </button>
                )}
              </div>

              {user?.role === 'candidate' ? (
                <form onSubmit={handleSaveCandidateAnswer} className="flex gap-2">
                  <input
                    type="text"
                    value={answerDraft}
                    onChange={(e) => setAnswerDraft(e.target.value)}
                    placeholder="Optional: type key bullet notes for your answer..."
                    className="input-dark py-2 text-xs flex-1"
                  />
                  <button type="submit" className="btn-secondary py-2 px-3 text-xs flex items-center gap-1 shrink-0">
                    <Save className="w-3.5 h-3.5" />
                    {answerSaved ? 'Saved' : 'Save'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleAddQuestion} className="flex gap-2">
                  <input
                    type="text"
                    value={newQuestionText}
                    onChange={(e) => setNewQuestionText(e.target.value)}
                    placeholder="Add a custom question for this interview..."
                    className="input-dark py-1.5 text-xs flex-1"
                  />
                  <button type="submit" className="btn-secondary py-1.5 px-3 text-xs flex items-center gap-1 shrink-0">
                    <Plus className="w-3.5 h-3.5" /> Ask
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>

        {/* LOCAL VIDEO PiP */}
        <div
          className="hidden sm:block absolute right-6 w-48 aspect-video rounded-2xl bg-slate-900 border-2 border-slate-700 shadow-2xl overflow-hidden z-20"
          style={{ bottom: '6.8rem' }}
        >
          {!cameraOn ? (
            <div className="w-full h-full flex items-center justify-center bg-slate-900">
              <VideoOff className="w-8 h-8 text-slate-700" />
            </div>
          ) : (
            <video
              ref={localVideoRef}
              autoPlay
              muted
              playsInline
              className="w-full h-full object-cover"
              style={{ transform: 'scaleX(-1)' }}
            />
          )}
          <div className="absolute bottom-0 left-0 right-0 h-1 bg-slate-800">
            <div className="h-full bg-neon-400 transition-all duration-100" style={{ width: `${audioLevel}%` }} />
          </div>
          <div className="absolute top-2 right-2 px-2 py-0.5 bg-slate-950/70 rounded text-[9px] font-bold text-white uppercase tracking-widest">
            YOU: {effectiveName}
          </div>
        </div>

        {/* ANALYTICS PANEL (Interviewer Only) */}
        {user?.role === 'interviewer' && analyticsOpen && (
          <aside className="hidden lg:flex w-[400px] glass-dark border-l border-slate-800/50 flex-col shrink-0 overflow-y-auto">
            <div className="p-6">
              <div className="flex items-center justify-between mb-6">
                <h3 className="text-sm font-black text-white uppercase tracking-[0.2em] flex items-center gap-2">
                  <Brain className="w-4 h-4 text-neon-400" />
                  CNN-BiLSTM Neural Feed
                </h3>
                <span className="text-[10px] font-mono text-cyber-400">ADVISORY</span>
              </div>

              <div className="grid grid-cols-2 gap-4 mb-6">
                <MetricSquare label="Stability Index" value={Math.round(analyticsData.truth * 100)} color="cyber" icon={ShieldAlert} />
                <MetricSquare label="Stress Indicator" value={Math.round(analyticsData.stress * 100)} color="danger" icon={Activity} />
                <MetricSquare label="Confidence" value={Math.round(analyticsData.confidence * 100)} color="neon" icon={Brain} />
                <MetricSquare label="Consistency" value={Math.round(aggregateStats.consistencyScore * 100)} color="neon" icon={Activity} />
              </div>

              <div className="mb-6">
                <div className="flex justify-between items-end mb-3">
                  <span className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Confidence Trend</span>
                  <span className="text-[10px] font-mono text-neon-400">3s Interval</span>
                </div>
                <div className="h-36 w-full bg-slate-900/50 rounded-xl border border-slate-800/50 p-2 overflow-hidden">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={emotionHistory}>
                      <defs>
                        <linearGradient id="colorConf" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.3} />
                          <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#334155" />
                      <XAxis dataKey="label" hide />
                      <YAxis domain={[0, 100]} hide />
                      <ChartTooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: '8px', fontSize: '10px' }} />
                      <Area type="monotone" dataKey="confidence" stroke="#38bdf8" fillOpacity={1} fill="url(#colorConf)" strokeWidth={2} isAnimationActive={false} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <div className="text-[10px] font-bold text-slate-500 uppercase tracking-widest mb-3">7-Class Sentiment Radar</div>
                <div className="h-56 w-full flex items-center justify-center bg-slate-900/30 rounded-2xl border border-slate-800/50">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart
                      cx="50%"
                      cy="50%"
                      outerRadius="70%"
                      data={Object.entries(analyticsData.emotionDistribution).map(([name, value]) => ({ name, value }))}
                    >
                      <PolarGrid stroke="#334155" />
                      <PolarAngleAxis dataKey="name" tick={{ fill: '#64748b', fontSize: 10, fontWeight: 700 }} />
                      <Radar name="Intensity" dataKey="value" stroke="#10b981" fill="#10b981" fillOpacity={0.4} />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="mt-auto p-5 bg-slate-900/80 border-t border-slate-800 text-[10px]">
              <div className="flex justify-between font-bold text-slate-400 mb-2 tracking-widest">
                <span>DOMINANT EXPRESSION</span>
                <span className="text-white capitalize">{aggregateStats.dominantEmotion}</span>
              </div>
              <div className="flex justify-between font-bold text-slate-400 mb-2 tracking-widest">
                <span>FRAMES ANALYZED</span>
                <span className="text-white">{aggregateStats.totalFrames}</span>
              </div>
              <p className="text-slate-500 leading-relaxed mt-2">
                Advisory facial-expression estimates only — not proof of honesty or deception.
              </p>
            </div>
          </aside>
        )}

        {/* CHAT PANEL */}
        <AnimatePresence>
          {chatOpen && (
            <motion.aside
              initial={{ x: 400 }}
              animate={{ x: 0 }}
              exit={{ x: 400 }}
              className="w-80 sm:w-96 glass-dark border-l border-slate-800 flex flex-col z-30 absolute right-0 top-0 bottom-0 lg:static"
            >
              <div className="p-4 border-b border-slate-800 flex items-center justify-between">
                <h4 className="font-bold text-sm tracking-wide flex items-center gap-2">
                  <MessageCircle className="w-4 h-4 text-neon-400" />
                  Session Messenger
                </h4>
                <button onClick={() => setChatOpen(false)} className="text-slate-500 hover:text-white">
                  <Maximize2 className="w-4 h-4" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.map((msg) => (
                  <div key={msg.id} className={`flex flex-col ${msg.senderId === user.id ? 'items-end' : 'items-start'}`}>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">{msg.senderName}</span>
                      <span className="text-[9px] text-slate-700">{msg.timestamp}</span>
                    </div>
                    <div
                      className={`px-4 py-2 rounded-2xl text-sm max-w-[85%] ${
                        msg.type === 'system'
                          ? 'bg-slate-800/50 text-slate-400 border border-slate-700 italic'
                          : msg.senderId === user.id
                          ? 'bg-neon-400 text-slate-950 font-medium rounded-tr-none'
                          : 'bg-slate-800 text-slate-200 rounded-tl-none border border-slate-700'
                      }`}
                    >
                      {msg.text}
                    </div>
                  </div>
                ))}
                <div ref={chatEndRef} />
              </div>

              <form onSubmit={handleSendMessage} className="p-4 bg-slate-900 border-t border-slate-800">
                <div className="relative">
                  <input
                    type="text"
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    placeholder="Type your message..."
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl py-3 pl-4 pr-12 text-sm focus:outline-none focus:border-neon-400/50"
                  />
                  <button type="submit" className="absolute right-2 top-2 p-1.5 text-neon-400 hover:bg-neon-400/10 rounded-lg">
                    <Send className="w-5 h-5" />
                  </button>
                </div>
              </form>
            </motion.aside>
          )}
        </AnimatePresence>
      </div>

      {/* CONTROL BAR */}
      <footer className="h-20 bg-slate-950 border-t border-slate-800/50 px-6 flex items-center justify-between shrink-0">
        <div className="hidden md:flex items-center gap-4">
          <div className="flex flex-col">
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-widest">Active Participant</span>
            <span className="text-sm font-bold text-white uppercase">
              {user?.role === 'interviewer' ? remoteName || 'Waiting...' : effectiveName}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3 mx-auto md:mx-0">
          <ControlButton icon={micOn ? Mic : MicOff} active={micOn} onClick={handleToggleMic} title={micOn ? 'Mute' : 'Unmute'} />
          <ControlButton icon={cameraOn ? VideoIcon : VideoOff} active={cameraOn} onClick={handleToggleCamera} title={cameraOn ? 'Stop video' : 'Start video'} />
          <ControlButton icon={Monitor} active={screenSharing} onClick={handleToggleScreen} title="Share screen" />
          <div className="w-px h-8 bg-slate-800 mx-1" />
          <ControlButton icon={MessageCircle} active={chatOpen} badge={unreadCount > 0 ? unreadCount : null} onClick={() => setChatOpen(!chatOpen)} title="Chat" />
          {user?.role === 'interviewer' && (
            <ControlButton icon={BarChart2} active={analyticsOpen} onClick={() => setAnalyticsOpen(!analyticsOpen)} title="Analytics" />
          )}
        </div>

        <div className="hidden lg:flex items-center gap-3 text-right">
          <div className="flex flex-col">
            <span className="text-[10px] font-bold text-cyber-400 uppercase tracking-widest">Encrypted WebRTC</span>
            <span className="text-[10px] text-slate-500">
              {turnConfigured ? 'STUN + TURN Relay Active' : 'STUN Direct P2P'}
            </span>
          </div>
        </div>
      </footer>

      {/* END SESSION EVALUATION MODAL (Interviewer Only) */}
      {showEndModal && (
        <div className="modal-overlay p-4">
          <div className="glass-card p-6 md:p-8 w-full max-w-lg border-neon-400/30 shadow-neon-strong bg-slate-900">
            <h3 className="text-2xl font-black text-white mb-2">Complete Interview & Generate Report</h3>
            <p className="text-slate-400 text-xs mb-6">
              Save technical and communication scores alongside CNN-BiLSTM facial expression analytics to Supabase and upload the private PDF report.
            </p>
            <div className="grid grid-cols-2 gap-4 mb-4">
              <div>
                <label className="text-xs font-bold text-slate-400 uppercase block mb-2">Technical Score (0–100)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={technicalScore}
                  onChange={(e) => setTechnicalScore(e.target.value)}
                  className="input-dark"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-slate-400 uppercase block mb-2">Communication (0–100)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={communicationScore}
                  onChange={(e) => setCommunicationScore(e.target.value)}
                  className="input-dark"
                />
              </div>
            </div>
            <div className="mb-5">
              <label className="text-xs font-bold text-slate-400 uppercase block mb-2">Final Feedback Notes</label>
              <textarea
                rows={3}
                value={finalFeedback}
                onChange={(e) => setFinalFeedback(e.target.value)}
                placeholder="Summary of candidate problem-solving, architecture clarity, and communication..."
                className="input-dark text-sm"
              />
            </div>

            {endError && (
              <div className="mb-4 px-3 py-2 rounded-lg bg-danger-500/10 border border-danger-500/30 text-danger-400 text-xs">
                {endError}
              </div>
            )}

            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowEndModal(false)}
                disabled={isEnding}
                className="btn-secondary py-2.5 px-5 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmEndSession}
                disabled={isEnding}
                className="btn-primary py-2.5 px-6 text-sm flex items-center gap-2"
              >
                {isEnding ? 'Saving & Uploading PDF...' : 'Save & View Report'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const ControlButton = ({ icon: Icon, active, onClick, badge, title }) => (
  <button
    onClick={onClick}
    title={title}
    className={`relative w-11 h-11 rounded-2xl border flex items-center justify-center transition-all ${
      active
        ? 'bg-slate-800 border-slate-700 text-white hover:bg-slate-700'
        : 'bg-danger-500/10 border-danger-500/30 text-danger-500 hover:bg-danger-500/20'
    }`}
  >
    <Icon className="w-5 h-5" />
    {badge && (
      <span className="absolute -top-1.5 -right-1.5 w-5 h-5 bg-danger-500 text-white text-[10px] font-black rounded-full flex items-center justify-center border-2 border-slate-950">
        {badge}
      </span>
    )}
  </button>
);

const MetricSquare = ({ label, value, color, icon: Icon }) => {
  const colorMap = {
    neon: 'text-neon-400 border-neon-400/20 bg-neon-400/5',
    cyber: 'text-cyber-400 border-cyber-400/20 bg-cyber-400/5',
    danger: 'text-danger-400 border-danger-400/20 bg-danger-400/5',
  };
  return (
    <div className={`p-4 rounded-xl border ${colorMap[color] || colorMap.neon}`}>
      <div className="flex justify-between items-start mb-2">
        <span className="text-[9px] font-black uppercase tracking-widest opacity-70">{label}</span>
        <Icon className="w-4 h-4 opacity-50" />
      </div>
      <div className="text-2xl font-black">{value}%</div>
      <div className="mt-2 h-1 w-full bg-slate-900 rounded-full overflow-hidden">
        <div className="h-full bg-current opacity-60" style={{ width: `${value}%` }} />
      </div>
    </div>
  );
};

export default InterviewRoom;
