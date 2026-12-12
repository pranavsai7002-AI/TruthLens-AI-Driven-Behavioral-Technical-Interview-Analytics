# TruthLens AI / ML Emotion Recognition Engine

This document describes the exact facial-expression recognition architecture, preprocessing steps, pure-NumPy inference runtime, and ethical boundaries implemented in `ai_engine/`, `model.py`, and `scoring.py`.

---

## 1. Architecture Overview

TruthLens preserves a custom **CNN + Squeeze-and-Excitation (SE) + Dual-BiLSTM + Bahdanau Temporal Attention** neural network originally implemented in Apple MLX / Keras (`ai_engine/mlx_cnn_lstm_model.py`, `ai_engine/cnn_lstm_model.py`, `train_all_mlx.py`) and executed identically in production via **`NumpyCNNLSTMEngine`** (`ai_engine/numpy_cnn_lstm.py`).

### Model Structure (`MLXTruthLensModel` / `NumpyCNNLSTMEngine`)

1. **Input Sequence**: `(B, T=10, 48, 48, 1)` normalized `float32` grayscale face crops in `[0.0, 1.0]`.
2. **Spatial Feature Extractor (`CNNBackbone`)** — processes each frame independently to produce a `256`-dimensional embedding:
   - **Block 1**: `Conv2d(1 → 64, 3×3, pad=1)` → `BatchNorm` → `ReLU` → `Conv2d(64 → 64, 3×3, pad=1)` → `BatchNorm` → `ReLU` → `SEBlock(64, r=8)` → `MaxPool2d(2×2)` → `(24×24×64)`
   - **Block 2**: `Conv2d(64 → 128, 3×3, pad=1)` → `BatchNorm` → `ReLU` → `DepthwiseConv2d(128, 3×3, groups=128)` → `BatchNorm` → `ReLU` → `PointwiseConv2d(128 → 128, 1×1)` → `BatchNorm` → `ReLU` → `SEBlock(128, r=8)` → `MaxPool2d(2×2)` → `(12×12×128)`
   - **Block 3 + Pooling**: `Conv2d(128 → 256, 3×3, pad=1)` → `BatchNorm` → `ReLU` → `SEBlock(256, r=16)` → **Global Average Pooling** → `(256,)` per frame.
3. **Temporal Sequence Modeling & Attention**:
   - **BiLSTM-1**: `BiLSTM(input=256, hidden=128/dir)` → `(B, 10, 256)`
   - **Bahdanau Temporal Attention (`TemporalAttention`)**: `tanh(Linear(256 → 64))` → `Linear(64 → 1)` → `Softmax(axis=T)` → weighted sum context vector `(B, 256)` emphasizing expressive frames across the 10-frame window.
   - **BiLSTM-2**: `BiLSTM(input=256, hidden=64/dir)` → final timestep representation `lstm2_last` `(B, 128)`.
4. **Classification Head**:
   - Concatenate `[context, lstm2_last]` → `(B, 384)`
   - `Linear(384 → 256)` → `BatchNorm` → `ReLU`
   - `Linear(256 → 128)` → `BatchNorm` → `ReLU`
   - `Linear(128 → 7)` → `Softmax` over the 7 emotion classes:

```text
Index:  0        1         2       3       4        5      6
Label:  angry    disgust   fear    happy   neutral  sad    surprise
```

---

## 2. Production Inference & Memory Optimization

Loading TensorFlow or DeepFace on cloud instances adds ~700 MB–1.2 GB of RAM overhead, exceeding Render Free Tier's 512 MB RAM ceiling. TruthLens solves this without altering the trained weights or model math:

- **Trained Weights**: Loads all **78** `float32` parameter tensors directly from `model/emotion_model_omni_mlx.npz` (`4.4 MB`; fallback `model/emotion_model_best_mlx.npz`).
- **Incremental Embedding Cache (`_SessionTracker`)**: Rather than re-running the 3-stage CNN across all 10 frames on every `POST /analyze` request, `ai_engine/predictor.py` runs `extract_frame_features()` **once** on the newly captured frame, pushes the `256`-d vector into a per-session `deque(maxlen=10)` buffer (capped at `MAX_TRACKED_SESSIONS = 200` LRU entries), pads shorter sequences with the earliest feature vector, and executes `classify_sequence_features()` over `(1, 10, 256)`.
- **Thread Control**: `main.py` pins `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and `NUMEXPR_NUM_THREADS=1` before importing NumPy/OpenCV to prevent OpenBLAS thread-arena bloat inside containers.
- **Measured Footprint**: Verified during local production readiness benchmarking on Python 3.11.9 (`tests/test_production_readiness.py` and OS WorkingSet check):
  - Weight load time: `413.1 ms` (78 arrays, loaded once at startup via FastAPI `lifespan`)
  - Peak OS process memory (`WorkingSet` / `PeakWorkingSet`): `89.68 MB` / `95.17 MB`
  - CPU per-frame inference latency (Windows benchmark): ~`62–90 ms`
- **Biometric Face ID Toggle**: `ENABLE_DEEPFACE_AUTH` defaults to `false` on the free tier (`503` advisory response when toggled in UI) so email/password authentication via Supabase Auth operates comfortably inside 512 MB RAM.

---

## 3. Preprocessing & Temporal Smoothing (`ai_engine/predictor.py`)

1. **Frame Validation**: Rejects empty uploads (`400`), payloads > `5 MB` (`413`), undecodable buffers (`400`), and images smaller than `16×16` pixels (`400`). Missing weights fail explicitly with `503` (never emitting random/dummy predictions).
2. **Face Detection**: Runs OpenCV `haarcascade_frontalface_default.xml` (`scaleFactor=1.3, minNeighbors=5`, with a sensitive retry `1.15, 4, minSize=(36, 36)`), selects the largest detected face, applies `15%` bounding-box padding, and resizes to `48×48` grayscale `[0, 1]`. If an OpenCV build lacks `CascadeClassifier`, falls back deterministically to a centered facial ROI (`65%` of `min(H, W)`).
3. **No-Face Decay**: If no face is found (`face_detected=False`), predictions decay smoothly (`0.85 * ema + 0.15 * neutral_baseline`) and `/analyze` skips writing a spurious face reading to `emotion_analytics`.
4. **EMA Stabilization**: Smooths raw Softmax probabilities using `ALPHA = 0.3` and dampens noisy low-confidence flips when `max_prob < 0.4`.

---

## 4. Behavioral Indicators (`scoring.py`)

Each predicted emotion index (`0–6`) and model confidence `c ∈ [0, 1]` is mapped into three bounded advisory metrics in `[0.0, 1.0]`:

- `confidence = round((confidence_base[id] + c) / 2, 3)`
- `stress = round(stress_base[id] * (1 - c * 0.5), 3)`
- `truth = round(max(0.0, min(1.0, confidence - stress)), 3)` *(Behavioral Stability / Composure Index)*

### Training History Note
Historical academic training logs in `TruthLens_Submission/results/metrics.txt` document multi-dataset experiments on FER-2013, RAF-DB, CK+, and RAVDESS. Those archived metrics have not been re-benchmarked in this cloud deployment phase and should be treated as historical project documentation rather than live production SLA guarantees.

---

## 5. Ethical Limitations & Responsible Use

- **Not a Lie Detector**: Despite the legacy variable name `truth` in `scoring.py` and the project name **TruthLens**, facial-expression classification reflects visible muscle geometry under specific camera lighting and framing conditions. It **cannot** measure truthfulness, honesty, deception, competence, or internal psychological state.
- **Human-in-the-Loop Advisory Only**: All predictions are surfaced to interviewers strictly as advisory behavioral timelines accompanied by explicit disclaimers in `/analyze` JSON responses, `AnalyticsReport.jsx`, and generated PDFs (`pdf.py`).
