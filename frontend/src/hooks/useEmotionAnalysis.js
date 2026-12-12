import { useState, useEffect, useCallback, useRef } from 'react';
import { emotionAPI, formatApiError } from '../services/api';
import { useInterview } from '../context/InterviewContext';

/**
 * useEmotionAnalysis - Captures frames from the candidate's remote WebRTC stream
 * and sends them to the FastAPI CNN-BiLSTM + SE Attention inference endpoint.
 * Never fabricates fake/random scores on error.
 */
export function useEmotionAnalysis({
  active = false,
  captureInterval = 3000,
  captureFrameAsBlob,
  videoRef,
  sessionCode = '',
}) {
  const { updateAnalytics, sessionStatus } = useInterview();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [aiStatus, setAiStatus] = useState('idle'); // idle | ready | no_face | waking | error
  const [faceDetected, setFaceDetected] = useState(false);
  const [error, setError] = useState(null);
  const timerRef = useRef(null);
  const inFlightRef = useRef(false);

  const performAnalysis = useCallback(async () => {
    if (!captureFrameAsBlob || sessionStatus !== 'active' || inFlightRef.current) return;

    const blob = await captureFrameAsBlob(videoRef?.current);
    if (!blob) return;

    inFlightRef.current = true;
    setIsAnalyzing(true);
    try {
      const result = await emotionAPI.analyzeFrame(blob, sessionCode);

      const detected = result.face_detected !== false;
      setFaceDetected(detected);
      setAiStatus(detected ? 'ready' : 'no_face');
      setError(null);

      updateAnalytics({
        emotion: result.emotion || 'neutral',
        confidence: result.confidence !== undefined ? result.confidence : result.confidence_score,
        stress: result.stress || 0,
        truth: result.truth || 0,
        emotionDistribution: result.emotion_distribution || {},
      });
    } catch (err) {
      const status = err?.response?.status;
      if (status === 503 || err?.code === 'ECONNABORTED' || err?.message === 'Network Error') {
        setAiStatus('waking');
        setError('AI backend warming up — retrying automatically...');
      } else {
        setAiStatus('error');
        setError(formatApiError(err, 'AI analysis temporarily unavailable — retrying...'));
      }
    } finally {
      inFlightRef.current = false;
      setIsAnalyzing(false);
    }
  }, [captureFrameAsBlob, sessionStatus, updateAnalytics, videoRef, sessionCode]);

  useEffect(() => {
    if (active && sessionStatus === 'active') {
      timerRef.current = setInterval(performAnalysis, captureInterval);
      performAnalysis();
    } else {
      if (timerRef.current) clearInterval(timerRef.current);
    }

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [active, sessionStatus, captureInterval, performAnalysis]);

  return {
    isAnalyzing,
    aiStatus,
    faceDetected,
    error,
    performAnalysis,
  };
}
