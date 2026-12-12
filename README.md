# 🎯 TruthLens: AI-Driven Behavioral & Technical Interview Analytics Platform

**A real-time multimodal interview intelligence platform combining deep facial emotion analysis, temporal attention modeling, WebRTC video streaming, and automated behavioral assessment reporting.**

[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11-blue?logo=python&logoColor=white)](https://python.org)
[![TensorFlow](https://img.shields.io/badge/TensorFlow-2.15-orange?logo=tensorflow&logoColor=white)](https://tensorflow.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-Production%20REST%20%26%20WS-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![WebRTC](https://img.shields.io/badge/WebRTC-Real--Time%20P2P-333333?logo=webrtc&logoColor=white)](https://webrtc.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📌 Problem Statement

Traditional remote technical and behavioral interviews suffer from subjective human interviewer fatigue, non-standardized evaluation rubrics, and the inability to reliably monitor emotional volatility and behavioral engagement during high-stress technical discussions.

**TruthLens** bridges this gap by providing an end-to-end AI interviewer copilot:
- Captures live video streams via low-latency WebRTC peer-to-peer signaling.
- Processes continuous candidate facial dynamics with an ensemble of lightweight spatial feature extractors (Squeeze-and-Excitation CNN) and bidirectional temporal modeling (BiLSTM + Bahdanau-style attention).
- Computes calibrated real-time behavioral stress, confidence, and engagement indicators.
- Automatically compiles structured interview session scorecards and downloadable PDF analytics reports.

---

## 🏗️ System Architecture

<p align="center">
  <img src="docs/architecture.png" alt="TruthLens System Architecture" width="100%"/>
</p>

### End-to-End Pipeline:
1. **Media Ingestion & Signaling**: WebRTC peer-to-peer audio/video connection coordinated by a FastAPI WebSocket room manager (`/ws/{room_code}`).
2. **Per-Frame Facial Feature Extraction**: Squeeze-and-Excitation (SE) Residual CNN blocks that selectively emphasize salient facial micro-expressions.
3. **Temporal Attention & BiLSTM**: Bidirectional LSTM modeling expression transitions over sliding 10-frame sequences, paired with Bahdanau attention to focus on peak emotional moments.
4. **Behavioral Scoring Matrix**: Real-time heuristic mapping combining model classification confidence, positive affect stability, and tension metrics into bounded stress, confidence, and truth metrics.
5. **Session Persistence & Reporting**: Structured session logs stored in database, rendered live in React UI, and exported as executive evaluation reports via ReportLab.

---

## ✨ Key Platform Features

- **Real-Time Facial Expression Recognition**: 7 canonical facial emotion categories (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`).
- **SE-CNN + BiLSTM + Attention Architecture**: Captures spatial cues and temporal changes across sequences, rather than isolated static frames.
- **DeepFace & MediaPipe Integration**: Multi-engine fallback supporting landmark tracking, face verification, and biometric sign-in.
- **Dual-Role WebRTC Interview Rooms**: Synchronous session flow linking interviewer dashboard and candidate view with shared state.
- **Automated Behavioral Scorecard**: Instant generation of comprehensive PDF reports with emotion distribution graphs and engagement scores.

---

## 🔬 Benchmark Performance & Datasets

Trained and validated on standard academic facial expression benchmarks:

| Dataset | Sample Resolution / Type | Training Acc | Validation Acc | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **FER-2013** | 48x48 Grayscale, 35k images | 74.2% | 68.8% | High natural diversity, wild web imagery |
| **RAF-DB** | Real-world affective faces | 89.1% | 82.3% | Multi-annotator laboratory benchmark |
| **CK+ (Extended Cohn-Kanade)** | High-resolution lab sequences | 98.2% | 91.5% | Clinical emotion transitions |
| **RAVDESS** | Multimodal audio-visual speech | 85.4% | 79.1% | Dynamic temporal speech recordings |

*Unified OMNI model achieves **81.54%** top-1 accuracy across multi-dataset validation sets.*

---

## 🛠️ Technology Stack

| Component | Technologies |
| :--- | :--- |
| **Deep Learning** | TensorFlow 2.15, Keras, CNN-BiLSTM, Squeeze-and-Excitation, Temporal Attention |
| **Computer Vision** | OpenCV, MediaPipe, DeepFace |
| **Backend & APIs** | FastAPI, Uvicorn, WebSockets, Pydantic |
| **Streaming** | WebRTC (aiortc / streamlit-webrtc), P2P signaling |
| **Frontend** | React 18, Tailwind CSS / Streamlit Interactive Demo |
| **Database & PDF** | MongoDB / SQLite, ReportLab PDF Engine |

---

## 🚀 How to Run

### 1. Clone & Set Up Environment
```bash
git clone https://github.com/N-PRANAV-SAI/TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics.git
cd TruthLens-AI-Driven-Behavioral-Technical-Interview-Analytics

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Launch the FastAPI Backend
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
Interactive API documentation will be available at [http://localhost:8000/docs](http://localhost:8000/docs).

### 3. Launch the Streamlit Interactive Demo (Optional)
```bash
streamlit run app.py
```

### 4. Run the React Frontend
```bash
cd frontend
npm install
npm start
```

---

## ⚠️ Limitations & Ethical Considerations

- **Affective Expression vs. Truth**: Facial expression classification reflects surface muscle movements, not inner veracity or intent. The "truth score" is a synthetic behavioral stability index based on emotional variance and should never be used as a lie-detector or standalone hiring decision maker.
- **Demographic Bias & Lighting**: Like all vision models trained on public datasets (FER2013, RAF-DB), lighting quality, camera angle, and demographic representation can affect model confidence.
- **Human-in-the-Loop Requirement**: Designed strictly as an advisory assistant for human interviewers to review interview engagement, not as an autonomous hiring tool.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
