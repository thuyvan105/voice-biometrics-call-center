# 🎙️ Voice Biometrics Call Center System

## Overview

Voice Biometrics Call Center System is a smart call center solution that integrates voice recognition and speaker verification technologies to authenticate customers automatically through their voice.

The system combines:

- Voice Biometrics Authentication
- Twilio Cloud Telephony
- Interactive Voice Response (IVR)
- Speaker Embedding Extraction
- MFCC Feature Engineering
- WeSpeaker Deep Learning Model
- SMS Notification Services

The project was developed as part of a specialized software engineering project focused on applying biometric voice authentication in enterprise call center environments.

---

## Project Objectives

Traditional call centers usually authenticate customers using:

- Passwords
- PIN codes
- Security questions
- OTP verification

These methods often:

- Increase call handling time
- Create poor customer experience
- Introduce security risks

This project aims to replace traditional authentication methods with voice biometrics, allowing customers to verify their identity simply by speaking.

---

## Key Features

### Customer Voice Enrollment

Customers register a voiceprint by speaking a predefined phrase.

The system:

- Records voice samples
- Extracts voice features
- Generates speaker embeddings
- Stores biometric profiles

---

### Speaker Verification

When customers call again:

1. Voice is recorded.
2. Features are extracted.
3. Speaker embeddings are generated.
4. Similarity is calculated.
5. Authentication decision is returned.

---

### Interactive Voice Response (IVR)

Users can:

- Register voice profile
- Verify identity
- Access services
- Connect to agents

---

### Twilio Integration

The system integrates with:

- Twilio Voice API
- Twilio SMS API

Capabilities:

- Automated phone calls
- IVR navigation
- SMS notifications
- Call management

---

### Voice Biometrics Engine

Supports multiple approaches:

#### MFCC-Based Verification

Feature extraction using:

- Mel-Frequency Cepstral Coefficients (MFCC)

Advantages:

- Lightweight
- Fast processing
- Easy deployment

#### WeSpeaker Deep Learning Verification

Based on:

- ResNet34 architecture
- Speaker embeddings
- Cosine similarity scoring

Advantages:

- Higher accuracy
- Better noise robustness
- Better speaker discrimination

---

## System Architecture

```text
Customer Phone
        │
        ▼
 Twilio Voice API
        │
        ▼
   IVR System
        │
        ▼
 Voice Recording
        │
        ▼
 Voice Biometrics Engine
        │
 ┌──────┴────────┐
 ▼               ▼
MFCC         WeSpeaker
 │               │
 └──────┬────────┘
        ▼
 Similarity Score
        ▼
 Authentication Decision
        ▼
 Internal Services
```

---

## Technology Stack

### Programming Language

- Python 3.10+

### Voice Processing

- Librosa
- NumPy
- SciPy

### Speaker Recognition

- MFCC
- WeSpeaker
- Cosine Similarity

### Telephony

- Twilio Voice API
- Twilio SMS API

### Database

- JSON Storage
- PostgreSQL (Production Design)

### User Interface

- Tkinter

---

## Project Structure

```text
voice-biometrics-call-center/
│
├── biometrics_analysis_results/
├── excel_reports/
│
├── real_voice_call_center.py
├── voice_biometrics_engine.py
├── biometrics_comparison_analysis.py
├── phone_keypad_gui.py
├── twilio_sms.py
│
├── voice_biometrics_config.json
├── voice_biometrics_research_data.json
│
├── requirements_real.txt
└── README.md
```

---

## Authentication Workflow

### Enrollment Phase

1. Customer calls hotline.
2. Selects enrollment option.
3. Records voice phrase.
4. System extracts features.
5. Speaker profile is saved.

---

### Verification Phase

1. Customer calls hotline.
2. Selects authentication option.
3. Speaks verification phrase.
4. System generates embedding.
5. Similarity score is calculated.
6. Authentication result is returned.

---

## Evaluation Results

### MFCC Model

| Metric | Result |
|----------|----------|
| Accuracy | 85% |
| FAR | 10% |
| FRR | 20% |
| EER | 15% |

### WeSpeaker Model

The WeSpeaker model achieved significantly better speaker separation and verification performance compared with traditional MFCC-based methods.

Advantages:

- Better speaker representation
- More robust against noise
- Higher authentication reliability

---

## Security Features

- Voice biometric authentication
- Similarity threshold verification
- Anti-spoofing architecture support
- Secure voice profile storage
- Authentication logging
- Call history tracking

---

## Business Applications

Suitable for:

- Insurance companies
- Banks
- Financial services
- Telecommunications providers
- Customer support centers
- Enterprise call centers

---

## Future Improvements

- ECAPA-TDNN integration
- Real-time anti-spoofing detection
- Deepfake voice detection
- Multi-language support
- Cloud deployment
- PostgreSQL production database
- CRM integration
- AI voice assistant integration

---

## Research Topics

- Voice Biometrics
- Speaker Verification
- Speaker Recognition
- Deep Learning for Speech Processing
- Twilio Telephony Systems
- Intelligent Call Centers
- Biometric Authentication

---

## Authors

**Nguyễn Thảo Minh Quý**

**Nguyễn Thị Thúy Vân**

University of Information and Communication Technology (VKU)

Faculty of Computer Science

2025
