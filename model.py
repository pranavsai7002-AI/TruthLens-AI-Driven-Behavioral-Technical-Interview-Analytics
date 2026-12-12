"""
TruthLens Model Router
======================

Routes live emotion inference to the preserved CNN-BiLSTM + Squeeze-Excitation +
Temporal Attention engine (`ai_engine.predictor`), with optional legacy Keras 3
support when explicitly installed locally.
"""

import logging
import os
from typing import Dict, Tuple

import numpy as np

from ai_engine.numpy_cnn_lstm import EMOTION_LABELS
from ai_engine.predictor import (
    clear_session_tracker,
    ensure_model_loaded,
    get_model_status,
    predict_with_metadata,
)

log = logging.getLogger("truthlens.model")


def warmup_model() -> bool:
    """Eagerly loads CNN-BiLSTM + SE Attention weights once at startup."""
    return ensure_model_loaded()


def predict_emotion_detailed(
    frame: np.ndarray,
    session_code: str = "default",
) -> Tuple[np.ndarray, Dict[str, object]]:
    """
    Returns (7-class probability array, inference metadata).
    Raises ValueError on invalid image frames and RuntimeError if weights are missing.
    """
    return predict_with_metadata(frame, session_key=session_code)


def predict_emotion_from_frame(
    frame: np.ndarray,
    return_probs: bool = False,
    session_code: str = "default",
):
    """
    Backwards-compatible helper preserved for existing callers.
    """
    probs, _ = predict_with_metadata(frame, session_key=session_code)
    if return_probs:
        return probs
    return EMOTION_LABELS[int(np.argmax(probs))]


def predict_emotion(img: np.ndarray, return_probs: bool = False):
    """
    Legacy sequence tensor inference helper (optional local TensorFlow/Keras 3).
    Never emits random predictions; raises RuntimeError if TensorFlow model is not loaded.
    """
    if img is None:
        raise ValueError("Input tensor cannot be None")

    # If caller passes a 5D sequence tensor (B, T, 48, 48, 1), run via our NumPy CNN-BiLSTM engine
    if isinstance(img, np.ndarray) and img.ndim == 5 and img.shape[2:] == (48, 48, 1):
        from ai_engine.predictor import _numpy_engine, ensure_model_loaded

        if ensure_model_loaded() and _numpy_engine is not None:
            probs = _numpy_engine.predict_sequence(img)[0]
            return probs if return_probs else EMOTION_LABELS[int(np.argmax(probs))]

    raise RuntimeError(
        "Legacy 4D Keras tensor path requires a 5D (B, T, 48, 48, 1) sequence or BGR frame via predict_emotion_from_frame."
    )


__all__ = [
    "EMOTION_LABELS",
    "clear_session_tracker",
    "get_model_status",
    "predict_emotion",
    "predict_emotion_detailed",
    "predict_emotion_from_frame",
    "warmup_model",
]
