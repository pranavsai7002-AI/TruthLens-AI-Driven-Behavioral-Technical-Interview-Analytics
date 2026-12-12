"""
TruthLens CPU Inference Engine — CNN-BiLSTM + Squeeze-Excitation + Temporal Attention
====================================================================================

Executes the exact trained TruthLens OMNI / Best CNN-BiLSTM + SE Attention
architecture using pure NumPy + OpenBLAS, loading the trained weights directly
from `model/emotion_model_omni_mlx.npz` (or `model/emotion_model_best_mlx.npz`).

Why pure NumPy?
- Preserves the exact 78-tensor trained CNN-BiLSTM + SE + Temporal Attention
  architecture, weights, 48x48 grayscale preprocessing, 10-frame temporal
  window, and 7-class emotion probabilities.
- Eliminates TensorFlow/DeepFace runtime memory bloat (~700 MB-1.2 GB) so the
  backend runs comfortably inside Render Free Tier's 512 MB RAM ceiling with
  sub-second cold start and low CPU latency (~20-40 ms/frame).
"""

import logging
import os
from typing import Dict, Optional

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

log = logging.getLogger("truthlens.ai")

EMOTION_LABELS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]


def _sigmoid(x: np.ndarray) -> np.ndarray:
    x_clip = np.clip(x, -60.0, 60.0)
    return 1.0 / (1.0 + np.exp(-x_clip))


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0)


def _softmax(x: np.ndarray, axis: int = -1) -> np.ndarray:
    x_max = np.max(x, axis=axis, keepdims=True)
    e = np.exp(x - x_max)
    return e / np.sum(e, axis=axis, keepdims=True)


def _batch_norm(
    x: np.ndarray,
    weight: np.ndarray,
    bias: np.ndarray,
    running_mean: np.ndarray,
    running_var: np.ndarray,
    eps: float = 1e-5,
) -> np.ndarray:
    inv_std = 1.0 / np.sqrt(running_var + eps)
    scale = weight * inv_std
    shift = bias - running_mean * scale
    return x * scale + shift


def _conv2d_nhwc(
    x: np.ndarray,
    weight: np.ndarray,
    bias: np.ndarray,
    padding: int = 1,
) -> np.ndarray:
    """
    Standard 2D convolution matching MLX Conv2d NHWC layout.
    x:      (B, H, W, C_in)
    weight: (C_out, kH, kW, C_in)
    bias:   (C_out,)
    """
    c_out, kh, kw, c_in = weight.shape
    if kh == 1 and kw == 1 and padding == 0:
        b, h, w, _ = x.shape
        out = x.reshape(-1, c_in) @ weight.reshape(c_out, c_in).T + bias
        return out.reshape(b, h, w, c_out)

    if padding > 0:
        x_pad = np.pad(
            x,
            ((0, 0), (padding, padding), (padding, padding), (0, 0)),
            mode="constant",
            constant_values=0.0,
        )
    else:
        x_pad = x

    # sliding_window_view over (H, W) gives shape: (B, H_out, W_out, C_in, kH, kW)
    windows = sliding_window_view(x_pad, (kh, kw), axis=(1, 2))
    # Reorder to (B, H_out, W_out, kH, kW, C_in) to match weight (C_out, kH, kW, C_in)
    windows = np.transpose(windows, (0, 1, 2, 4, 5, 3))
    b, h_out, w_out, _, _, _ = windows.shape
    col = windows.reshape(b * h_out * w_out, kh * kw * c_in)
    w_mat = weight.reshape(c_out, kh * kw * c_in).T
    out = col @ w_mat + bias
    return out.reshape(b, h_out, w_out, c_out)


def _depthwise_conv2d_nhwc(
    x: np.ndarray,
    weight: np.ndarray,
    bias: np.ndarray,
    padding: int = 1,
) -> np.ndarray:
    """
    Depthwise 2D convolution matching MLX Conv2d(C, C, kernel_size=3, groups=C).
    x:      (B, H, W, C)
    weight: (C, kH, kW, 1)
    bias:   (C,)
    """
    c, kh, kw, _ = weight.shape
    x_pad = np.pad(
        x,
        ((0, 0), (padding, padding), (padding, padding), (0, 0)),
        mode="constant",
        constant_values=0.0,
    )
    # windows shape: (B, H_out, W_out, C, kH, kW)
    windows = sliding_window_view(x_pad, (kh, kw), axis=(1, 2))
    w_k = weight[:, :, :, 0]  # (C, kH, kW)
    out = np.einsum("bhwcxy,cxy->bhwc", windows, w_k) + bias
    return out


def _max_pool2d_2x2(x: np.ndarray) -> np.ndarray:
    b, h, w, c = x.shape
    h2 = (h // 2) * 2
    w2 = (w // 2) * 2
    x_crop = x[:, :h2, :w2, :]
    return x_crop.reshape(b, h2 // 2, 2, w2 // 2, 2, c).max(axis=(2, 4))


def _linear(x: np.ndarray, weight: np.ndarray, bias: np.ndarray) -> np.ndarray:
    return x @ weight.T + bias


def _lstm_forward(
    x: np.ndarray,
    wx: np.ndarray,
    wh: np.ndarray,
    bias: np.ndarray,
) -> np.ndarray:
    """
    Unidirectional LSTM matching MLX nn.LSTM (ifgo gate order).
    x:    (B, T, D)
    wx:   (4H, D)
    wh:   (4H, H)
    bias: (4H,)
    """
    b, t_steps, _ = x.shape
    hidden_size = wh.shape[1]
    x_proj = x @ wx.T + bias  # (B, T, 4H)

    h = np.zeros((b, hidden_size), dtype=np.float32)
    c = np.zeros((b, hidden_size), dtype=np.float32)
    outputs = np.empty((b, t_steps, hidden_size), dtype=np.float32)

    wh_t = wh.T
    for t in range(t_steps):
        ifgo = x_proj[:, t, :] + h @ wh_t
        i, f, g, o = np.split(ifgo, 4, axis=-1)
        i = _sigmoid(i)
        f = _sigmoid(f)
        g = np.tanh(g)
        o = _sigmoid(o)
        c = f * c + i * g
        h = o * np.tanh(c)
        outputs[:, t, :] = h

    return outputs


class NumpyCNNLSTMEngine:
    """
    Exact inference implementation of `MLXTruthLensModel` (CNN-BiLSTM + SE + Attention).
    Separates per-frame CNN feature extraction (`extract_frame_features`) from
    temporal BiLSTM+Attention classification (`classify_sequence_features`) so
    sliding-window real-time inference only runs the CNN on 1 new frame per request.
    """

    def __init__(self, weights_path: str):
        if not os.path.exists(weights_path):
            raise FileNotFoundError(f"Model weights not found at: {weights_path}")
        self.weights_path = weights_path
        with np.load(weights_path) as data:
            self.w: Dict[str, np.ndarray] = {
                k: np.ascontiguousarray(data[k], dtype=np.float32) for k in data.files
            }
        self._validate_weights()
        log.info(
            "Loaded CNN-BiLSTM + SE Attention weights from %s (%d arrays)",
            os.path.basename(weights_path),
            len(self.w),
        )

    def _validate_weights(self) -> None:
        required_keys = [
            "cnn.conv1_1.weight",
            "cnn.se1.fc1.weight",
            "cnn.conv2_dw.weight",
            "cnn.se2.fc1.weight",
            "cnn.conv3_1.weight",
            "cnn.se3.fc1.weight",
            "bilstm1.fwd_lstm.Wx",
            "bilstm1.bwd_lstm.Wx",
            "attention.fc.weight",
            "attention.fc_score.weight",
            "bilstm2.fwd_lstm.Wx",
            "bilstm2.bwd_lstm.Wx",
            "dense1.weight",
            "dense2.weight",
            "out.weight",
        ]
        missing = [k for k in required_keys if k not in self.w]
        if missing:
            raise ValueError(f"Missing expected model weight arrays: {missing}")

    def _bn(self, x: np.ndarray, prefix: str) -> np.ndarray:
        w = self.w
        return _batch_norm(
            x,
            w[f"{prefix}.weight"],
            w[f"{prefix}.bias"],
            w[f"{prefix}.running_mean"],
            w[f"{prefix}.running_var"],
        )

    def _se_block(self, x: np.ndarray, prefix: str) -> np.ndarray:
        w = self.w
        b, _, _, c = x.shape
        se = x.mean(axis=(1, 2))
        se = _relu(_linear(se, w[f"{prefix}.fc1.weight"], w[f"{prefix}.fc1.bias"]))
        se = _sigmoid(_linear(se, w[f"{prefix}.fc2.weight"], w[f"{prefix}.fc2.bias"]))
        return x * se.reshape(b, 1, 1, c)

    def extract_frame_features(self, frames: np.ndarray) -> np.ndarray:
        """
        Runs CNNBackbone on batch of frames.
        frames: (N, 48, 48, 1) float32 in [0, 1]
        returns: (N, 256) float32
        """
        w = self.w
        x = np.ascontiguousarray(frames, dtype=np.float32)

        # Block 1
        x = _conv2d_nhwc(x, w["cnn.conv1_1.weight"], w["cnn.conv1_1.bias"], padding=1)
        x = _relu(self._bn(x, "cnn.bn1_1"))
        x = _conv2d_nhwc(x, w["cnn.conv1_2.weight"], w["cnn.conv1_2.bias"], padding=1)
        x = _relu(self._bn(x, "cnn.bn1_2"))
        x = self._se_block(x, "cnn.se1")
        x = _max_pool2d_2x2(x)

        # Block 2 (standard conv + depthwise separable conv)
        x = _conv2d_nhwc(x, w["cnn.conv2_1.weight"], w["cnn.conv2_1.bias"], padding=1)
        x = _relu(self._bn(x, "cnn.bn2_1"))
        x = _depthwise_conv2d_nhwc(x, w["cnn.conv2_dw.weight"], w["cnn.conv2_dw.bias"], padding=1)
        x = _relu(self._bn(x, "cnn.bn2_dw"))
        x = _conv2d_nhwc(x, w["cnn.conv2_pw.weight"], w["cnn.conv2_pw.bias"], padding=0)
        x = _relu(self._bn(x, "cnn.bn2_pw"))
        x = self._se_block(x, "cnn.se2")
        x = _max_pool2d_2x2(x)

        # Block 3 + Global Average Pooling
        x = _conv2d_nhwc(x, w["cnn.conv3_1.weight"], w["cnn.conv3_1.bias"], padding=1)
        x = _relu(self._bn(x, "cnn.bn3_1"))
        x = self._se_block(x, "cnn.se3")
        return x.mean(axis=(1, 2))  # (N, 256)

    def _bilstm(self, x: np.ndarray, prefix: str) -> np.ndarray:
        w = self.w
        fwd = _lstm_forward(
            x,
            w[f"{prefix}.fwd_lstm.Wx"],
            w[f"{prefix}.fwd_lstm.Wh"],
            w[f"{prefix}.fwd_lstm.bias"],
        )
        bwd_in = np.ascontiguousarray(x[:, ::-1, :])
        bwd = _lstm_forward(
            bwd_in,
            w[f"{prefix}.bwd_lstm.Wx"],
            w[f"{prefix}.bwd_lstm.Wh"],
            w[f"{prefix}.bwd_lstm.bias"],
        )[:, ::-1, :]
        return np.concatenate([fwd, bwd], axis=-1)

    def classify_sequence_features(self, seq_features: np.ndarray) -> np.ndarray:
        """
        Runs BiLSTM1 + Temporal Attention + BiLSTM2 + Classification Head.
        seq_features: (B, T, 256)
        returns: (B, 7) softmax probabilities aligned with EMOTION_LABELS
        """
        w = self.w
        lstm1_out = self._bilstm(seq_features, "bilstm1")  # (B, T, 256)

        # Temporal Attention (Bahdanau-style)
        att_hidden = np.tanh(_linear(lstm1_out, w["attention.fc.weight"], w["attention.fc.bias"]))
        att_logits = _linear(att_hidden, w["attention.fc_score.weight"], w["attention.fc_score.bias"])
        att_weights = _softmax(att_logits, axis=1)
        context = np.sum(lstm1_out * att_weights, axis=1)  # (B, 256)

        # Second BiLSTM + last state
        lstm2_out = self._bilstm(lstm1_out, "bilstm2")  # (B, T, 128)
        lstm2_last = lstm2_out[:, -1, :]  # (B, 128)

        # Classification head
        fused = np.concatenate([context, lstm2_last], axis=-1)  # (B, 384)
        d = _linear(fused, w["dense1.weight"], w["dense1.bias"])
        d = _relu(self._bn(d, "bn_d1"))
        d = _linear(d, w["dense2.weight"], w["dense2.bias"])
        d = _relu(self._bn(d, "bn_d2"))
        logits = _linear(d, w["out.weight"], w["out.bias"])
        return _softmax(logits, axis=-1)

    def predict_sequence(self, seq: np.ndarray) -> np.ndarray:
        """
        Full end-to-end forward pass for a sequence tensor.
        seq: (B, T, 48, 48, 1) float32 in [0, 1]
        returns: (B, 7) softmax probabilities
        """
        b, t, h, w_dim, c = seq.shape
        flat = seq.reshape(b * t, h, w_dim, c)
        feats = self.extract_frame_features(flat).reshape(b, t, -1)
        return self.classify_sequence_features(feats)
