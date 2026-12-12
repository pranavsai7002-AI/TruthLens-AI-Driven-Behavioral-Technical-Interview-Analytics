import { useRef, useState, useEffect, useCallback } from 'react';
import { WS_BASE_URL, STORAGE_KEY_USER, getFallbackIceServers } from '../config/env';
import { webrtcAPI } from '../services/api';

// ============================================================
//  useWebRTC — Real peer-to-peer video via WebRTC
//  Signaling: Authenticated FastAPI WebSocket at /ws/{room_code}
//  Features: STUN + optional TURN support, WS heartbeat, auto-reconnect
// ============================================================
export function useWebRTC({
  role = 'candidate',
  sessionCode = '',
  userName = 'User',
  onChatMessage,
  onQuestionSync,
  onAnswerSync,
} = {}) {
  const localVideoRef = useRef(null);
  const remoteVideoRef = useRef(null);

  const peerRef = useRef(null);
  const wsRef = useRef(null);
  const localStreamRef = useRef(null);
  const screenStreamRef = useRef(null);
  const pendingCandidateRef = useRef([]);
  const remoteStreamRef = useRef(null);
  const tracksAddedRef = useRef(false);
  const offerSentRef = useRef(false);
  const iceServersRef = useRef(getFallbackIceServers());
  const heartbeatRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const reconnectAttemptRef = useRef(0);

  const roleRef = useRef(role);
  const userNameRef = useRef(userName);
  const onChatRef = useRef(onChatMessage);
  const onQuestionSyncRef = useRef(onQuestionSync);
  const onAnswerSyncRef = useRef(onAnswerSync);
  useEffect(() => { roleRef.current = role; }, [role]);
  useEffect(() => { userNameRef.current = userName; }, [userName]);
  useEffect(() => { onChatRef.current = onChatMessage; }, [onChatMessage]);
  useEffect(() => { onQuestionSyncRef.current = onQuestionSync; }, [onQuestionSync]);
  useEffect(() => { onAnswerSyncRef.current = onAnswerSync; }, [onAnswerSync]);

  const [micEnabled, setMicEnabled] = useState(true);
  const [cameraEnabled, setCameraEnabled] = useState(true);
  const [screenSharing, setScreenSharing] = useState(false);
  const [connected, setConnected] = useState(false);
  const [remoteConnected, setRemoteConnected] = useState(false);
  const [remoteName, setRemoteName] = useState('');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [audioLevel, setAudioLevel] = useState(0);
  const [wsStatus, setWsStatus] = useState('disconnected'); // disconnected | connecting | connected | reconnecting | error
  const [iceState, setIceState] = useState('new');
  const [turnConfigured, setTurnConfigured] = useState(false);

  const attachRemoteStream = useCallback((stream) => {
    remoteStreamRef.current = stream;
    if (remoteVideoRef.current) {
      remoteVideoRef.current.srcObject = stream;
      remoteVideoRef.current.play().catch(() => {});
    }
    setRemoteConnected(true);
  }, []);

  const createPeer = useCallback(() => {
    peerRef.current?.close();
    offerSentRef.current = false;

    const pc = new RTCPeerConnection({ iceServers: iceServersRef.current });

    pc.ontrack = (event) => {
      let stream = event.streams[0];
      if (!stream && event.track) {
        stream = new MediaStream([event.track]);
      }
      if (stream) {
        attachRemoteStream(stream);
      }
    };

    pc.onicecandidate = (event) => {
      if (event.candidate && wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: 'ice-candidate',
            candidate: event.candidate,
          })
        );
      }
    };

    pc.onconnectionstatechange = () => {
      if (pc.connectionState === 'connected') {
        setRemoteConnected(true);
        setError(null);
      } else if (pc.connectionState === 'disconnected' || pc.connectionState === 'failed') {
        setRemoteConnected(false);
        if (pc.connectionState === 'failed' && roleRef.current === 'interviewer') {
          // Attempt ICE restart when interviewer connection drops across networks
          pc.restartIce();
          offerSentRef.current = false;
        }
      }
    };

    pc.oniceconnectionstatechange = () => {
      setIceState(pc.iceConnectionState);
    };

    if (localStreamRef.current) {
      localStreamRef.current.getTracks().forEach((track) => pc.addTrack(track, localStreamRef.current));
      tracksAddedRef.current = true;
    }

    return pc;
  }, [attachRemoteStream]);

  const sendOffer = useCallback(async (iceRestart = false) => {
    const pc = peerRef.current;
    const ws = wsRef.current;
    if (!pc || !ws || ws.readyState !== WebSocket.OPEN) return;
    if (offerSentRef.current && !iceRestart) return;
    offerSentRef.current = true;

    try {
      const offer = await pc.createOffer(iceRestart ? { iceRestart: true } : undefined);
      await pc.setLocalDescription(offer);
      ws.send(JSON.stringify({ type: 'offer', sdp: offer }));
    } catch (err) {
      console.error('[WebRTC] createOffer error:', err);
      offerSentRef.current = false;
    }
  }, []);

  const handleSignalRef = useRef(null);
  handleSignalRef.current = async (data) => {
    if (data.type === 'pong') return;
    if (data.type === 'error') {
      setError(data.error || 'WebSocket signaling rejected.');
      setWsStatus('error');
      return;
    }
    if (data.type === 'chat') {
      onChatRef.current?.(data);
      return;
    }
    if (data.type === 'question-sync') {
      onQuestionSyncRef.current?.(data);
      return;
    }
    if (data.type === 'answer-sync') {
      onAnswerSyncRef.current?.(data);
      return;
    }

    let pc = peerRef.current;
    if (!pc) {
      pc = createPeer();
      peerRef.current = pc;
    }

    try {
      if (data.type === 'offer') {
        if (pc.signalingState !== 'stable') {
          pc = createPeer();
          peerRef.current = pc;
        }
        await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
        for (const c of pendingCandidateRef.current) {
          await pc.addIceCandidate(new RTCIceCandidate(c)).catch(() => {});
        }
        pendingCandidateRef.current = [];

        const answer = await pc.createAnswer();
        await pc.setLocalDescription(answer);
        wsRef.current?.send(JSON.stringify({ type: 'answer', sdp: answer }));
      } else if (data.type === 'answer') {
        await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
        for (const c of pendingCandidateRef.current) {
          await pc.addIceCandidate(new RTCIceCandidate(c)).catch(() => {});
        }
        pendingCandidateRef.current = [];
      } else if (data.type === 'ice-candidate') {
        if (pc.remoteDescription) {
          await pc.addIceCandidate(new RTCIceCandidate(data.candidate)).catch(() => {});
        } else {
          pendingCandidateRef.current.push(data.candidate);
        }
      } else if (data.type === 'peer-joined') {
        setRemoteName(data.name || '');
        if (roleRef.current === 'interviewer' && data.role === 'candidate') {
          offerSentRef.current = false;
          if (tracksAddedRef.current) {
            sendOffer();
          } else {
            setTimeout(() => sendOffer(), 400);
          }
        }
      } else if (data.type === 'peer-left') {
        setRemoteConnected(false);
        if (remoteVideoRef.current) remoteVideoRef.current.srcObject = null;
        remoteStreamRef.current = null;
        offerSentRef.current = false;
        // Recreate clean PeerConnection for next reconnect
        peerRef.current = createPeer();
      }
    } catch (err) {
      console.error('[WebRTC] Signal handling error:', err);
    }
  };

  useEffect(() => {
    if (!sessionCode) return;
    let cancelled = false;
    tracksAddedRef.current = false;
    offerSentRef.current = false;
    pendingCandidateRef.current = [];
    reconnectAttemptRef.current = 0;

    const connectWebSocket = () => {
      if (cancelled) return;
      if (!WS_BASE_URL) {
        setWsStatus('error');
        setError('WebSocket signaling URL is not configured (set VITE_API_BASE_URL).');
        return;
      }
      const codeUpper = sessionCode.toUpperCase().trim();
      let token = '';
      try {
        token = JSON.parse(localStorage.getItem(STORAGE_KEY_USER) || '{}').token || '';
      } catch (_) {}

      setWsStatus(reconnectAttemptRef.current > 0 ? 'reconnecting' : 'connecting');
      const wsUrl = `${WS_BASE_URL}/ws/${codeUpper}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        reconnectAttemptRef.current = 0;
        setWsStatus('connected');
        ws.send(
          JSON.stringify({
            token,
            role: roleRef.current,
            name: userNameRef.current,
          })
        );

        if (heartbeatRef.current) clearInterval(heartbeatRef.current);
        heartbeatRef.current = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }));
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          handleSignalRef.current?.(data);
        } catch (_) {}
      };

      ws.onerror = () => {
        setWsStatus('error');
      };

      ws.onclose = (ev) => {
        if (heartbeatRef.current) clearInterval(heartbeatRef.current);
        if (cancelled) return;
        // Do not retry on explicit auth/forbidden rejection
        if (ev.code === 4401 || ev.code === 4403) {
          setWsStatus('error');
          setError('Session authorization denied. Please check your session code or account.');
          return;
        }
        setWsStatus('reconnecting');
        const delay = Math.min(10000, 1500 * Math.pow(1.5, reconnectAttemptRef.current));
        reconnectAttemptRef.current += 1;
        reconnectTimerRef.current = setTimeout(connectWebSocket, delay);
      };
    };

    const init = async () => {
      setLoading(true);
      setError(null);

      // 1. Fetch dynamic ICE / TURN servers from backend if configured
      try {
        const rtcCfg = await webrtcAPI.getConfig();
        if (Array.isArray(rtcCfg?.iceServers) && rtcCfg.iceServers.length > 0) {
          iceServersRef.current = rtcCfg.iceServers;
        }
        setTurnConfigured(Boolean(rtcCfg?.turnConfigured));
      } catch (_) {}

      try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          throw new Error('Camera/microphone API requires HTTPS or localhost.');
        }

        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
          audio: { echoCancellation: true, noiseSuppression: true },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }

        localStreamRef.current = stream;
        if (localVideoRef.current) {
          localVideoRef.current.srcObject = stream;
        }
        setConnected(true);

        try {
          const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
          const analyser = audioCtx.createAnalyser();
          audioCtx.createMediaStreamSource(stream).connect(analyser);
          analyser.fftSize = 256;
          const buf = new Uint8Array(analyser.frequencyBinCount);
          const tick = () => {
            if (!localStreamRef.current || cancelled) return;
            analyser.getByteFrequencyData(buf);
            const avg = buf.reduce((a, b) => a + b, 0) / buf.length;
            setAudioLevel(Math.min(100, avg * 2));
            requestAnimationFrame(tick);
          };
          tick();
        } catch (_) {}

        peerRef.current = createPeer();
        connectWebSocket();
      } catch (err) {
        if (!cancelled) {
          const msg =
            err.name === 'NotAllowedError'
              ? 'Camera/microphone permission denied. Please allow access and reload.'
              : `WebRTC error: ${err.message}`;
          setError(msg);
          // Still connect signaling WS so chat/questions can work even if camera failed
          peerRef.current = createPeer();
          connectWebSocket();
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    init();

    return () => {
      cancelled = true;
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
      screenStreamRef.current?.getTracks().forEach((t) => t.stop());
      peerRef.current?.close();
      wsRef.current?.close();
      localStreamRef.current = null;
      screenStreamRef.current = null;
      peerRef.current = null;
    };
  }, [sessionCode, createPeer]);

  useEffect(() => {
    if (remoteConnected && remoteStreamRef.current && remoteVideoRef.current) {
      if (!remoteVideoRef.current.srcObject) {
        remoteVideoRef.current.srcObject = remoteStreamRef.current;
        remoteVideoRef.current.play().catch(() => {});
      }
    }
  }, [remoteConnected]);

  const toggleMic = useCallback(() => {
    localStreamRef.current?.getAudioTracks().forEach((t) => {
      t.enabled = !t.enabled;
    });
    setMicEnabled((prev) => !prev);
  }, []);

  const toggleCamera = useCallback(() => {
    localStreamRef.current?.getVideoTracks().forEach((t) => {
      t.enabled = !t.enabled;
    });
    setCameraEnabled((prev) => !prev);
  }, []);

  const stopScreenShare = useCallback(() => {
    screenStreamRef.current?.getTracks().forEach((t) => t.stop());
    screenStreamRef.current = null;
    if (localStreamRef.current && localVideoRef.current) {
      localVideoRef.current.srcObject = localStreamRef.current;
    }
    const camTrack = localStreamRef.current?.getVideoTracks()[0];
    const sender = peerRef.current?.getSenders().find((s) => s.track?.kind === 'video');
    if (sender && camTrack) sender.replaceTrack(camTrack);
    setScreenSharing(false);
  }, []);

  const startScreenShare = useCallback(async () => {
    try {
      const screenStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
      screenStreamRef.current = screenStream;
      if (localVideoRef.current) localVideoRef.current.srcObject = screenStream;
      const screenTrack = screenStream.getVideoTracks()[0];
      const sender = peerRef.current?.getSenders().find((s) => s.track?.kind === 'video');
      if (sender && screenTrack) sender.replaceTrack(screenTrack);
      setScreenSharing(true);
      screenTrack.addEventListener('ended', stopScreenShare);
    } catch (err) {
      console.error('[WebRTC] Screen share error:', err);
    }
  }, [stopScreenShare]);

  const sendWSMessage = useCallback((payload) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
    }
  }, []);

  const sendChatMessage = useCallback(
    (text, senderId, senderName) => {
      sendWSMessage({ type: 'chat', text, senderId, senderName });
    },
    [sendWSMessage]
  );

  const sendQuestionSync = useCallback(
    (index, questions) => {
      sendWSMessage({ type: 'question-sync', index, questions });
    },
    [sendWSMessage]
  );

  const sendAnswerSync = useCallback(
    (questionId, answer) => {
      sendWSMessage({ type: 'answer-sync', questionId, answer });
    },
    [sendWSMessage]
  );

  const captureFrameAsBlob = useCallback((videoEl = null) => {
    return new Promise((resolve) => {
      const video = videoEl || localVideoRef.current;
      if (!video || !video.videoWidth || !video.videoHeight) return resolve(null);
      const canvas = document.createElement('canvas');
      // Downscale large WebRTC frames slightly to keep upload fast & light on Render
      const maxDim = 480;
      const scale = Math.min(1, maxDim / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(resolve, 'image/jpeg', 0.85);
    });
  }, []);

  return {
    localVideoRef,
    remoteVideoRef,
    connected,
    remoteConnected,
    remoteName,
    loading,
    error,
    micEnabled,
    cameraEnabled,
    screenSharing,
    audioLevel,
    wsStatus,
    iceState,
    turnConfigured,
    toggleMic,
    toggleCamera,
    startScreenShare,
    stopScreenShare,
    captureFrameAsBlob,
    sendChatMessage,
    sendQuestionSync,
    sendAnswerSync,
  };
}
