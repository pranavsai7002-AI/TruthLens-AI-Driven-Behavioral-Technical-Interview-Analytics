import React, { createContext, useContext, useState, useCallback, useRef, useMemo, useEffect } from 'react';
import { sessionAPI } from '../services/api';

const InterviewContext = createContext(null);

const INITIAL_EMOTION_STATE = {
  emotion: 'neutral',
  confidence: 0,
  stress: 0,
  truth: 0,
  emotionDistribution: {
    angry: 0,
    disgust: 0,
    fear: 0,
    happy: 0,
    neutral: 1,
    sad: 0,
    surprise: 0,
  },
};

const FALLBACK_QUESTIONS = [
  { id: 'q1', question: 'Tell me about yourself and your background.', question_type: 'behavioral', candidate_answer: '' },
  { id: 'q2', question: 'Why do you want to work at this company?', question_type: 'behavioral', candidate_answer: '' },
  { id: 'q3', question: 'What are your greatest strengths?', question_type: 'behavioral', candidate_answer: '' },
  { id: 'q4', question: 'Describe a challenging technical or team situation and how you overcame it.', question_type: 'technical', candidate_answer: '' },
  { id: 'q5', question: 'Where do you see yourself in 5 years?', question_type: 'behavioral', candidate_answer: '' },
];

export function InterviewProvider({ children }) {
  const [sessionCode, setSessionCode] = useState('');
  const [sessionStatus, setSessionStatus] = useState('idle'); // idle | waiting | active | ended
  const [startTime, setStartTime] = useState(null);
  const [duration, setDuration] = useState(0);
  const [candidateName, setCandidateName] = useState('');
  const [interviewerName, setInterviewerName] = useState('');

  const [analyticsData, setAnalyticsData] = useState(INITIAL_EMOTION_STATE);
  const [emotionHistory, setEmotionHistory] = useState([]);
  const [aggregateStats, setAggregateStats] = useState({
    totalFrames: 0,
    dominantEmotion: 'neutral',
    avgConfidence: 0,
    avgStress: 0,
    avgTruth: 0,
    emotionCounts: {},
    consistencyScore: 0,
  });

  const [technicalScore, setTechnicalScore] = useState(80);
  const [communicationScore, setCommunicationScore] = useState(80);
  const [finalFeedback, setFinalFeedback] = useState('');

  const [messages, setMessages] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [chatOpen, setChatOpen] = useState(false);

  const [micOn, setMicOn] = useState(true);
  const [cameraOn, setCameraOn] = useState(true);
  const [screenSharing, setScreenSharing] = useState(false);
  const [analyticsOpen, setAnalyticsOpen] = useState(true);

  const [currentQuestionIdx, setCurrentQuestionIdx] = useState(0);
  const [questions, setQuestions] = useState(FALLBACK_QUESTIONS);

  const stateRef = useRef({
    sessionCode,
    startTime,
    analyticsData,
    emotionHistory,
    aggregateStats,
    messages,
    candidateName,
    interviewerName,
    technicalScore,
    communicationScore,
    finalFeedback,
  });

  useEffect(() => {
    stateRef.current = {
      sessionCode,
      startTime,
      analyticsData,
      emotionHistory,
      aggregateStats,
      messages,
      candidateName,
      interviewerName,
      technicalScore,
      communicationScore,
      finalFeedback,
    };
  }, [
    sessionCode,
    startTime,
    analyticsData,
    emotionHistory,
    aggregateStats,
    messages,
    candidateName,
    interviewerName,
    technicalScore,
    communicationScore,
    finalFeedback,
  ]);

  const loadQuestions = useCallback(async (code) => {
    if (!code) return;
    try {
      const qs = await sessionAPI.getQuestions(code);
      if (Array.isArray(qs) && qs.length > 0) {
        setQuestions(qs);
      }
    } catch (_) {
      // Keep fallback questions if offline
    }
  }, []);

  const updateAnalytics = useCallback((data) => {
    setAnalyticsData(data);

    const ts = Date.now();
    const entry = {
      time: ts,
      label: new Date(ts).toLocaleTimeString('en-US', { minute: '2-digit', second: '2-digit' }),
      emotion: data.emotion,
      confidence: Math.round(data.confidence * 100),
      stress: Math.round(data.stress * 100),
      truth: Math.round(data.truth * 100),
    };

    setEmotionHistory((prev) => {
      const next = [...prev, entry];
      return next.length > 200 ? next.slice(-200) : next;
    });

    setAggregateStats((prev) => {
      const newTotal = prev.totalFrames + 1;
      const newAvgConf = (prev.avgConfidence * prev.totalFrames + data.confidence) / newTotal;
      const newAvgStress = (prev.avgStress * prev.totalFrames + data.stress) / newTotal;
      const newAvgTruth = (prev.avgTruth * prev.totalFrames + data.truth) / newTotal;
      const counts = { ...prev.emotionCounts, [data.emotion]: (prev.emotionCounts[data.emotion] || 0) + 1 };
      const dominant = Object.entries(counts).sort(([, a], [, b]) => b - a)[0]?.[0] || 'neutral';
      return {
        totalFrames: newTotal,
        dominantEmotion: dominant,
        avgConfidence: newAvgConf,
        avgStress: newAvgStress,
        avgTruth: newAvgTruth,
        emotionCounts: counts,
        consistencyScore: Math.max(0, 1 - newAvgStress),
      };
    });
  }, []);

  const startSession = useCallback(
    (code) => {
      setSessionCode(code);
      setSessionStatus('active');
      setStartTime((prev) => prev || Date.now());
      setEmotionHistory([]);
      setAggregateStats({
        totalFrames: 0,
        dominantEmotion: 'neutral',
        avgConfidence: 0,
        avgStress: 0,
        avgTruth: 0,
        emotionCounts: {},
        consistencyScore: 0,
      });
      setMessages([
        {
          id: '0',
          type: 'system',
          text: 'Interview session initialized. Audio/video encrypted via WebRTC.',
          timestamp: new Date().toLocaleTimeString(),
        },
      ]);
      loadQuestions(code);
    },
    [loadQuestions]
  );

  // Only invoked explicitly by the Interviewer when finishing the interview
  const endSession = useCallback(async (role = 'interviewer') => {
    const {
      sessionCode: sCode,
      startTime: sTime,
      analyticsData: aData,
      emotionHistory: eHist,
      aggregateStats: aStats,
      messages: msgs,
      candidateName: cName,
      interviewerName: iName,
      technicalScore: tScore,
      communicationScore: cScore,
      finalFeedback: feedback,
    } = stateRef.current;

    setSessionStatus('ended');
    const now = Date.now();
    const dur = sTime ? Math.floor((now - sTime) / 1000) : 0;
    setDuration(dur);

    if (role !== 'interviewer' || !sCode) {
      return null;
    }

    const report = {
      sessionCode: sCode,
      createdAt: sTime ? new Date(sTime).toISOString() : new Date().toISOString(),
      duration: dur,
      analyticsData: aData,
      emotionHistory: eHist,
      aggregateStats: aStats,
      messages: msgs,
      candidateName: cName,
      interviewerName: iName,
      technicalScore: Number(tScore),
      communicationScore: Number(cScore),
      finalFeedback: feedback,
      endTime: new Date(now).toISOString(),
    };

    try {
      const saved = await sessionAPI.saveResults(sCode, report);
      return saved;
    } catch (err) {
      console.error('Failed to save session results to backend:', err);
      throw err;
    }
  }, []);

  const setParticipantNames = useCallback((cName, iName) => {
    if (cName) setCandidateName(cName);
    if (iName) setInterviewerName(iName);
  }, []);

  const sendMessage = useCallback(
    (text, senderName, senderId) => {
      const msg = {
        id: Date.now().toString(),
        text,
        senderId,
        senderName,
        timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }),
        type: 'user',
      };
      setMessages((prev) => [...prev, msg]);
      if (!chatOpen) setUnreadCount((p) => p + 1);
    },
    [chatOpen]
  );

  const receiveMessage = useCallback(
    (text, senderName, senderId) => {
      const msg = {
        id: Date.now().toString() + Math.random().toString(),
        text,
        senderId,
        senderName,
        timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }),
        type: 'remote',
      };
      setMessages((prev) => [...prev, msg]);
      if (!chatOpen) setUnreadCount((p) => p + 1);
    },
    [chatOpen]
  );

  const openChat = useCallback(() => {
    setChatOpen(true);
    setUnreadCount(0);
  }, []);

  const nextQuestion = useCallback(() => {
    setCurrentQuestionIdx((p) => Math.min(p + 1, questions.length - 1));
  }, [questions.length]);

  const prevQuestion = useCallback(() => {
    setCurrentQuestionIdx((p) => Math.max(p - 1, 0));
  }, []);

  const updateCurrentAnswer = useCallback((questionId, answerText) => {
    setQuestions((prev) =>
      prev.map((q) => (q.id === questionId ? { ...q, candidate_answer: answerText } : q))
    );
  }, []);

  const currentQuestionObj = questions[currentQuestionIdx] || questions[0];

  const value = useMemo(
    () => ({
      sessionCode,
      setSessionCode,
      sessionStatus,
      startSession,
      endSession,
      startTime,
      duration,
      candidateName,
      interviewerName,
      setParticipantNames,
      analyticsData,
      updateAnalytics,
      emotionHistory,
      aggregateStats,
      technicalScore,
      setTechnicalScore,
      communicationScore,
      setCommunicationScore,
      finalFeedback,
      setFinalFeedback,
      messages,
      sendMessage,
      receiveMessage,
      chatOpen,
      openChat,
      setChatOpen,
      unreadCount,
      setUnreadCount,
      micOn,
      setMicOn,
      cameraOn,
      setCameraOn,
      screenSharing,
      setScreenSharing,
      analyticsOpen,
      setAnalyticsOpen,
      questions,
      setQuestions,
      currentQuestionIdx,
      setCurrentQuestionIdx,
      nextQuestion,
      prevQuestion,
      updateCurrentAnswer,
      currentQuestionObj,
      currentQuestion: currentQuestionObj?.question || '',
    }),
    [
      sessionCode,
      sessionStatus,
      startTime,
      duration,
      analyticsData,
      emotionHistory,
      aggregateStats,
      technicalScore,
      communicationScore,
      finalFeedback,
      messages,
      chatOpen,
      unreadCount,
      micOn,
      cameraOn,
      screenSharing,
      analyticsOpen,
      questions,
      currentQuestionIdx,
      candidateName,
      interviewerName,
      startSession,
      endSession,
      updateAnalytics,
      setParticipantNames,
      sendMessage,
      receiveMessage,
      openChat,
      nextQuestion,
      prevQuestion,
      updateCurrentAnswer,
      currentQuestionObj,
    ]
  );

  return <InterviewContext.Provider value={value}>{children}</InterviewContext.Provider>;
}

export function useInterview() {
  const ctx = useContext(InterviewContext);
  if (!ctx) throw new Error('useInterview must be inside InterviewProvider');
  return ctx;
}
