"""
TruthLens Predictor — Facial Preprocessing & Temporal Emotion Tracking
======================================================================

Preserves the exact TruthLens preprocessing and temporal pipeline:
- Face detection (OpenCV Haar Cascade, 15% bounding-box padding)
- 48x48 grayscale normalization (/ 255.0)
- CNN-BiLSTM + Squeeze-Excitation + Temporal Attention inference
  (via Apple MLX on Apple Silicon or pure-NumPy CPU engine on Linux/Windows)
- 10-frame sliding sequence window (per-session isolated buffers)
- EMA temporal smoothing (ALPHA = 0.3) and confidence thresholding (0.4)
"""

from collections import OrderedDict, deque
import logging
import os
import threading
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from ai_engine.numpy_cnn_lstm import EMOTION_LABELS, NumpyCNNLSTMEngine

log = logging.getLogger("truthlens.ai")

SEQUENCE_LENGTH = 10
ALPHA = 0.3
CONFIDENCE_THRESHOLD = 0.4
MAX_TRACKED_SESSIONS = 200

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_OMNI_PATH = os.path.join(_ROOT_DIR, "model", "emotion_model_omni_mlx.npz")
_DEFAULT_BEST_PATH = os.path.join(_ROOT_DIR, "model", "emotion_model_best_mlx.npz")

_engine_lock = threading.Lock()
_numpy_engine: Optional[NumpyCNNLSTMEngine] = None
_mlx_model = None
_mlx_available = False
_mx = None
_active_backend_name = "uninitialized"
_active_weights_path = ""


def _resolve_weights_path() -> Optional[str]:
    candidates = [
        os.environ.get("MODEL_WEIGHTS_PATH", "").strip(),
        os.environ.get("MODEL_FALLBACK_WEIGHTS_PATH", "").strip(),
        _DEFAULT_OMNI_PATH,
        _DEFAULT_BEST_PATH,
    ]
    for candidate in candidates:
        if not candidate:
            continue
        resolved = candidate if os.path.isabs(candidate) else os.path.join(_ROOT_DIR, candidate)
        if os.path.exists(resolved):
            return resolved
    return None


def _load_engine() -> None:
    global _numpy_engine, _mlx_model, _mlx_available, _mx
    global _active_backend_name, _active_weights_path

    if _numpy_engine is not None or _mlx_available:
        return

    weights_path = _resolve_weights_path()
    if not weights_path:
        log.error("No CNN-BiLSTM model weights found in model/ directory.")
        _active_backend_name = "missing_weights"
        return

    # Optional MLX acceleration when running locally on Apple Silicon macOS
    try:
        import mlx.core as mx  # type: ignore
        from ai_engine.mlx_cnn_lstm_model import MLXTruthLensModel

        m = MLXTruthLensModel()
        m.load_weights(weights_path)
        m.eval()
        _mx = mx
        _mlx_model = m
        _mlx_available = True
        _active_backend_name = "mlx_cnn_bilstm_se"
        _active_weights_path = weights_path
        log.info("Loaded MLX CNN-BiLSTM + SE Attention model from %s", weights_path)
        return
    except Exception:
        pass

    # Primary cross-platform CPU engine (exact same weights & math, <25 MB RAM)
    _numpy_engine = NumpyCNNLSTMEngine(weights_path)
    _active_backend_name = "numpy_cnn_bilstm_se"
    _active_weights_path = weights_path


def ensure_model_loaded() -> bool:
    with _engine_lock:
        if _numpy_engine is None and not _mlx_available:
            _load_engine()
        return (_numpy_engine is not None) or _mlx_available


def get_model_status() -> Dict[str, object]:
    ready = ensure_model_loaded()
    return {
        "ready": ready,
        "architecture": "CNN-BiLSTM + SE Attention + Temporal Attention",
        "backend": _active_backend_name,
        "weights_file": os.path.basename(_active_weights_path) if _active_weights_path else None,
        "classes": EMOTION_LABELS,
    }


def _init_face_cascade():
    if not hasattr(cv2, "CascadeClassifier"):
        log.warning(
            "cv2.CascadeClassifier unavailable (OpenCV %s); using center-face ROI fallback.",
            getattr(cv2, "__version__", "unknown"),
        )
        return None
    xml_candidates = []
    if hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
        xml_candidates.append(
            os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        )
    xml_candidates.append(
        os.path.join(_ROOT_DIR, "model", "haarcascade_frontalface_default.xml")
    )
    for xml_path in xml_candidates:
        if os.path.exists(xml_path):
            clf = cv2.CascadeClassifier(xml_path)
            if not clf.empty():
                return clf
    log.warning("Haar cascade XML not found; using center-face ROI fallback.")
    return None


_face_cascade = _init_face_cascade()


def _detect_and_preprocess_face(frame: np.ndarray) -> Tuple[Optional[np.ndarray], bool]:
    """
    Validates frame, detects largest face, adds 15% padding, converts to 48x48 grayscale [0,1].
    Returns (face_48x48x1, face_detected).
    """
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        raise ValueError("Invalid or empty image frame")
    if frame.ndim not in (2, 3):
        raise ValueError(f"Unsupported frame dimensions: {frame.ndim}")

    h_img, w_img = frame.shape[:2]
    if h_img < 16 or w_img < 16:
        raise ValueError(f"Frame too small: {w_img}x{h_img}")

    if frame.ndim == 2:
        gray = frame
    elif frame.shape[2] == 1:
        gray = frame[:, :, 0]
    elif frame.shape[2] == 4:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
    else:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    if _face_cascade is not None:
        faces = _face_cascade.detectMultiScale(gray, 1.3, 5)
        if len(faces) == 0:
            faces = _face_cascade.detectMultiScale(gray, 1.15, 4, minSize=(36, 36))
        if len(faces) == 0:
            return None, False

        x, y, w, h = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)[0]
        pad_w = int(w * 0.15)
        pad_h = int(h * 0.15)
        y_start = max(0, y - pad_h)
        y_end = min(gray.shape[0], y + h + pad_h)
        x_start = max(0, x - pad_w)
        x_end = min(gray.shape[1], x + w + pad_w)
        face_crop = gray[y_start:y_end, x_start:x_end]
    else:
        # Fallback when running on OpenCV builds without CascadeClassifier
        side = max(48, int(min(h_img, w_img) * 0.65))
        cx, cy = w_img // 2, int(h_img * 0.44)
        y_start = max(0, cy - side // 2)
        y_end = min(h_img, y_start + side)
        x_start = max(0, cx - side // 2)
        x_end = min(w_img, x_start + side)
        face_crop = gray[y_start:y_end, x_start:x_end]

    if face_crop.size == 0:
        return None, False

    face_resized = (cv2.resize(face_crop, (48, 48)).astype(np.float32) / 255.0).reshape(48, 48, 1)
    return face_resized, True


class _SessionTracker:
    def __init__(self):
        self.frame_buffer: deque = deque(maxlen=SEQUENCE_LENGTH)
        self.feature_buffer: deque = deque(maxlen=SEQUENCE_LENGTH)
        self.ema_probs: Optional[np.ndarray] = None
        self.last_emotion_pred: Optional[int] = None
        self.lock = threading.Lock()

    def apply_smoothing(self, raw_pred: np.ndarray) -> np.ndarray:
        raw_pred = np.asarray(raw_pred, dtype=np.float64)
        s = raw_pred.sum()
        if not np.isfinite(s) or s <= 0:
            raise ValueError("Non-finite prediction probabilities")
        raw_pred = raw_pred / s

        if self.ema_probs is None:
            self.ema_probs = raw_pred
        else:
            self.ema_probs = (ALPHA * raw_pred) + ((1.0 - ALPHA) * self.ema_probs)

        self.ema_probs /= self.ema_probs.sum()

        max_prob = float(np.max(self.ema_probs))
        current_idx = int(np.argmax(self.ema_probs))
        if max_prob < CONFIDENCE_THRESHOLD and self.last_emotion_pred is not None:
            stable_probs = np.zeros(len(EMOTION_LABELS), dtype=np.float64)
            stable_probs[self.last_emotion_pred] = 1.0
            self.ema_probs = (0.2 * self.ema_probs) + (0.8 * stable_probs)
            self.ema_probs /= self.ema_probs.sum()
        else:
            self.last_emotion_pred = current_idx

        return self.ema_probs.copy()


_trackers: "OrderedDict[str, _SessionTracker]" = OrderedDict()
_trackers_lock = threading.Lock()


def _get_tracker(session_key: str) -> _SessionTracker:
    key = (session_key or "default").upper()
    with _trackers_lock:
        if key in _trackers:
            _trackers.move_to_end(key)
            return _trackers[key]
        tracker = _SessionTracker()
        _trackers[key] = tracker
        while len(_trackers) > MAX_TRACKED_SESSIONS:
            _trackers.popitem(last=False)
        return tracker


def clear_session_tracker(session_key: str) -> None:
    key = (session_key or "").upper()
    if not key:
        return
    with _trackers_lock:
        _trackers.pop(key, None)


def _neutral_baseline() -> np.ndarray:
    probs = np.ones(len(EMOTION_LABELS), dtype=np.float64) * 0.05
    probs[4] = 0.70  # index 4 = neutral
    return probs / probs.sum()


def predict_with_metadata(frame: np.ndarray, session_key: str = "default") -> Tuple[np.ndarray, Dict[str, object]]:
    """
    Full prediction pipeline returning (7-class probs, metadata dict).
    Raises FileNotFoundError/RuntimeError if model weights failed to load,
    or ValueError if frame is malformed/invalid.
    """
    if not ensure_model_loaded():
        raise RuntimeError("CNN-BiLSTM model weights are not loaded")

    face_48, face_detected = _detect_and_preprocess_face(frame)
    tracker = _get_tracker(session_key)

    with tracker.lock:
        if not face_detected or face_48 is None:
            if tracker.ema_probs is not None:
                # Slowly decay existing EMA towards neutral baseline when face leaves frame
                decayed = 0.85 * tracker.ema_probs + 0.15 * _neutral_baseline()
                tracker.ema_probs = decayed / decayed.sum()
                probs = tracker.ema_probs.copy()
            else:
                probs = _neutral_baseline()
            return probs, {
                "face_detected": False,
                "sequence_frames": len(tracker.feature_buffer),
                "backend": _active_backend_name,
            }

        if _mlx_available and _mlx_model is not None and _mx is not None:
            tracker.frame_buffer.append(face_48)
            frames_list = list(tracker.frame_buffer)
            if len(frames_list) < SEQUENCE_LENGTH:
                frames_list = [frames_list[0]] * (SEQUENCE_LENGTH - len(frames_list)) + frames_list
            seq = _mx.array(np.array(frames_list, dtype=np.float32).reshape(1, SEQUENCE_LENGTH, 48, 48, 1))
            raw_pred = np.array(_mx.softmax(_mlx_model(seq), axis=-1)[0])
            seq_count = len(tracker.frame_buffer)
        else:
            assert _numpy_engine is not None
            frame_feat = _numpy_engine.extract_frame_features(face_48.reshape(1, 48, 48, 1))[0]
            tracker.feature_buffer.append(frame_feat)
            feats_list = list(tracker.feature_buffer)
            if len(feats_list) < SEQUENCE_LENGTH:
                feats_list = [feats_list[0]] * (SEQUENCE_LENGTH - len(feats_list)) + feats_list
            seq_feats = np.stack(feats_list, axis=0).reshape(1, SEQUENCE_LENGTH, -1)
            raw_pred = _numpy_engine.classify_sequence_features(seq_feats)[0]
            seq_count = len(tracker.feature_buffer)

        smoothed = tracker.apply_smoothing(raw_pred)
        return smoothed, {
            "face_detected": True,
            "sequence_frames": seq_count,
            "backend": _active_backend_name,
        }


def predict(frame: np.ndarray, session_key: str = "default") -> Optional[np.ndarray]:
    """
    Backwards-compatible entry point returning a 7-element probability array.
    """
    probs, _ = predict_with_metadata(frame, session_key=session_key)
    return probs
