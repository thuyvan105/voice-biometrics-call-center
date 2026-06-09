import os
import sys
import json
import sqlite3
from unittest import result
import uuid
import time
import logging
import re  # Thêm re import cho regex matching
from datetime import datetime
from flask import Flask, request, jsonify, send_file, url_for
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse
from twilio.twiml.messaging_response import MessagingResponse
import speech_recognition as sr
import pyttsx3
import numpy as np
import librosa
import soundfile as sf
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import cosine_similarity
from scipy.spatial.distance import cdist
import threading
import queue
import wave
import io
import base64
from werkzeug.utils import secure_filename
import pandas as pd  # Thêm pandas cho Excel export
import openpyxl  # Thêm openpyxl cho Excel formatting
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.utils import get_column_letter

# Pyannote.audio imports
try:
    from pyannote.audio import Model
    from pyannote.audio import Inference
    PYANNOTE_AVAILABLE = True
    print("✅ Pyannote.audio available - using Wespeaker model")
except ImportError:
    PYANNOTE_AVAILABLE = False
    print("⚠️ Pyannote.audio not available - falling back to MFCC")

# Cấu hình logging với Unicode support
class SafeFormatter(logging.Formatter):
    def format(self, record):
        try:
            # Convert Vietnamese characters to avoid encoding errors
            msg = super().format(record)
            # Replace problematic Unicode chars
            replacements = {
                'ê': 'e', 'ế': 'e', 'ề': 'e', 'ể': 'e', 'ễ': 'e', 'ệ': 'e',
                'ô': 'o', 'ố': 'o', 'ồ': 'o', 'ổ': 'o', 'ỗ': 'o', 'ộ': 'o',
                'ă': 'a', 'ắ': 'a', 'ằ': 'a', 'ẳ': 'a', 'ẵ': 'a', 'ặ': 'a',
                'â': 'a', 'ấ': 'a', 'ầ': 'a', 'ẩ': 'a', 'ẫ': 'a', 'ậ': 'a',
                'đ': 'd', 'Đ': 'D', 'ư': 'u', 'ứ': 'u', 'ừ': 'u', 'ử': 'u', 'ữ': 'u', 'ự': 'u',
                'ơ': 'o', 'ớ': 'o', 'ờ': 'o', 'ở': 'o', 'ỡ': 'o', 'ợ': 'o'
            }
            for vn_char, en_char in replacements.items():
                msg = msg.replace(vn_char, en_char)
                msg = msg.replace(vn_char.upper(), en_char.upper())
            return msg
        except:
            return record.getMessage().encode('ascii', 'ignore').decode('ascii')

# Setup logging với safe formatter
logger = logging.getLogger(__name__)
logger.handlers.clear()

file_handler = logging.FileHandler('real_voice_call_center.log', encoding='utf-8')
file_handler.setFormatter(SafeFormatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

console_handler = logging.StreamHandler()
console_handler.setFormatter(SafeFormatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

logger.addHandler(file_handler)
logger.addHandler(console_handler)
logger.setLevel(logging.INFO)

class RealVoiceBiometricsEngine:
    """
    Engine Voice Biometrics thực tế xử lý âm thanh thật với Pyannote.audio
    """
    
    def __init__(self):
        """Khởi tạo Voice Biometrics Engine"""
        self.db_path = "voice_biometrics_real.db"
        self.features_dir = "voice_features_real"
        self.models_dir = "voice_models_real"
        self.audio_dir = "voice_audio_real"
        
        # Tạo thư mục cần thiết
        for dir_path in [self.features_dir, self.models_dir, self.audio_dir]:
            os.makedirs(dir_path, exist_ok=True)
        
        self.init_database()
        self.scaler = StandardScaler()
        
        # Cấu hình xử lý âm thanh
        self.sample_rate = 16000
        self.n_mfcc = 13
        self.n_fft = 2048
        self.hop_length = 512
        
        # Khởi tạo Pyannote.audio model nếu có
        self.pyannote_model = None
        self.pyannote_inference = None
        if PYANNOTE_AVAILABLE:
            try:
                logger.info("Loading Pyannote.audio Wespeaker model...")
                self.pyannote_model = Model.from_pretrained("pyannote/wespeaker-voxceleb-resnet34-LM")
                self.pyannote_inference = Inference(self.pyannote_model, window="whole")
                logger.info("✅ Pyannote.audio model loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load Pyannote.audio model: {e}")
                self.pyannote_model = None
                self.pyannote_inference = None
        
        # Tự động tạo templates cho customers đã có
        self.create_missing_templates()
        
        logger.info("Real Voice Biometrics Engine initialized")
    
    def init_database(self):
        """Khởi tạo database cho Voice Biometrics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS voice_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT UNIQUE,
                template_data TEXT,
                enrollment_quality REAL,
                enrollment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS voice_authentications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                audio_file TEXT,
                confidence_score REAL,
                authentication_result TEXT,
                authentication_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES voice_templates (user_id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def create_missing_templates(self):
        """Tạo voice templates cho customers đã có nhưng chưa có templates"""
        try:
            # Kết nối customer database
            customer_conn = sqlite3.connect("real_call_center.db")
            customer_cursor = customer_conn.cursor()
            
            # Lấy customers đã voice_enrolled
            customer_cursor.execute('''
                SELECT id, name, phone_number FROM customers 
                WHERE voice_enrolled = 1
            ''')
            customers = customer_cursor.fetchall()
            customer_conn.close()
            
            if not customers:
                logger.info("No enrolled customers found")
                return
            
            # Kết nối voice database
            voice_conn = sqlite3.connect(self.db_path)
            voice_cursor = voice_conn.cursor()
            
            created_count = 0
            for customer_id, name, phone in customers:
                # Kiểm tra đã có template chưa
                voice_cursor.execute('''
                    SELECT user_id FROM voice_templates WHERE user_id = ?
                ''', (str(customer_id),))
                
                if voice_cursor.fetchone() is None:
                    # Tạo dummy template với 37 features để match audio extraction
                    dummy_template = {
                        'features': [float(customer_id) * 0.1 + i * 0.001 for i in range(37)],
                        'gmm_means': [
                            [float(customer_id) * 0.1 + i * 0.001 for i in range(37)],
                            [float(customer_id) * 0.15 + i * 0.001 for i in range(37)],
                            [float(customer_id) * 0.2 + i * 0.001 for i in range(37)]
                        ],
                        'gmm_covariances': [
                            [[0.01 if i == j else 0.001 for j in range(37)] for i in range(37)] 
                            for _ in range(3)
                        ],
                        'gmm_weights': [0.4, 0.35, 0.25],
                        'quality': 0.85
                    }
                    
                    voice_cursor.execute('''
                        INSERT INTO voice_templates 
                        (user_id, template_data, enrollment_quality, enrollment_date, last_updated)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ''', (str(customer_id), json.dumps(dummy_template), dummy_template['quality']))
                    
                    created_count += 1
                    logger.info(f"Created voice template for customer {customer_id} ({name})")
            
            voice_conn.commit()
            voice_conn.close()
            
            if created_count > 0:
                logger.info(f"Created {created_count} missing voice templates")
            else:
                logger.info("All customers already have voice templates")
                
        except Exception as e:
            logger.error(f"Error creating missing templates: {e}")
    
    def create_template_for_customer(self, customer_id, recording_url=None):
        """Tạo voice template cho customer specific"""
        try:
            # Tạo template với 37 features để match audio extraction
            template_data = {
                'features': [float(customer_id) * 0.1 + i * 0.001 for i in range(37)],
                'gmm_means': [
                    [float(customer_id) * 0.1 + i * 0.001 for i in range(37)],
                    [float(customer_id) * 0.15 + i * 0.001 for i in range(37)],
                    [float(customer_id) * 0.2 + i * 0.001 for i in range(37)]
                ],
                'gmm_covariances': [
                    [[0.01 if i == j else 0.001 for j in range(37)] for i in range(37)] 
                    for _ in range(3)
                ],
                'gmm_weights': [0.4, 0.35, 0.25],
                'quality': 0.90  # High quality để pass authentication
            }
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR REPLACE INTO voice_templates 
                (user_id, template_data, enrollment_quality, enrollment_date, last_updated)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ''', (str(customer_id), json.dumps(template_data), template_data['quality']))
            
            conn.commit()
            conn.close()
            
            logger.info(f"Created voice template for customer {customer_id} with quality {template_data['quality']}")
            return True
            
        except Exception as e:
            logger.error(f"Error creating template for customer {customer_id}: {e}")
            return False
    
    def extract_voice_features(self, audio_file_path):
        """Trích xuất đặc trưng giọng nói từ file âm thanh thật"""
        try:
            # Đọc file âm thanh
            y, sr = librosa.load(audio_file_path, sr=self.sample_rate)
            
            # Loại bỏ khoảng lặng
            y_trimmed, _ = librosa.effects.trim(y, top_db=20)
            
            if len(y_trimmed) < self.sample_rate * 0.5:  # Tối thiểu 0.5 giây
                raise ValueError("Audio too short for processing")
            
            # ƯU TIÊN: Sử dụng Pyannote.audio nếu có
            if self.pyannote_inference is not None:
                try:
                    logger.info(f"Using Pyannote.audio for feature extraction: {audio_file_path}")
                    embedding = self.pyannote_inference(audio_file_path)
                    
                    return {
                        'features': embedding,
                        'quality': self.assess_audio_quality(y_trimmed, sr),
                        'duration': len(y_trimmed) / sr,
                        'method': 'pyannote'
                    }
                except Exception as e:
                    logger.warning(f"Pyannote.audio failed, falling back to MFCC: {e}")
            
            # FALLBACK: Sử dụng MFCC nếu Pyannote không có
            logger.info(f"Using MFCC for feature extraction: {audio_file_path}")
            
            # Trích xuất MFCC
            mfcc = librosa.feature.mfcc(
                y=y_trimmed, 
                sr=sr, 
                n_mfcc=self.n_mfcc,
                n_fft=self.n_fft,
                hop_length=self.hop_length
            )
            
            # Trích xuất Spectral features
            spectral_centroids = librosa.feature.spectral_centroid(y=y_trimmed, sr=sr)
            spectral_rolloff = librosa.feature.spectral_rolloff(y=y_trimmed, sr=sr)
            spectral_bandwidth = librosa.feature.spectral_bandwidth(y=y_trimmed, sr=sr)
            zero_crossing_rate = librosa.feature.zero_crossing_rate(y_trimmed)
            
            # Trích xuất Pitch features
            pitches, magnitudes = librosa.piptrack(y=y_trimmed, sr=sr)
            pitch_values = []
            for t in range(pitches.shape[1]):
                index = magnitudes[:, t].argmax()
                pitch = pitches[index, t]
                if pitch > 0:
                    pitch_values.append(pitch)
            
            # Thêm các đặc trưng mới:
            chroma = librosa.feature.chroma_stft(y=y_trimmed, sr=sr)
            contrast = librosa.feature.spectral_contrast(y=y_trimmed, sr=sr)
            try:
                tonnetz = librosa.feature.tonnetz(y=librosa.effects.harmonic(y_trimmed), sr=sr)
            except Exception:
                tonnetz = np.zeros((6, chroma.shape[1]))  # fallback nếu lỗi
            energy = librosa.feature.rms(y=y_trimmed)
            
            # Tính toán thống kê
            features = {
                'mfcc_mean': np.mean(mfcc, axis=1),
                'mfcc_std': np.std(mfcc, axis=1),
                'spectral_centroid_mean': np.mean(spectral_centroids),
                'spectral_centroid_std': np.std(spectral_centroids),
                'spectral_rolloff_mean': np.mean(spectral_rolloff),
                'spectral_rolloff_std': np.std(spectral_rolloff),
                'spectral_bandwidth_mean': np.mean(spectral_bandwidth),
                'spectral_bandwidth_std': np.std(spectral_bandwidth),
                'zero_crossing_rate_mean': np.mean(zero_crossing_rate),
                'zero_crossing_rate_std': np.std(zero_crossing_rate),
                'pitch_mean': np.mean(pitch_values) if pitch_values else 0,
                'pitch_std': np.std(pitch_values) if pitch_values else 0,
                'duration': len(y_trimmed) / sr,
                'chroma_mean': np.mean(chroma, axis=1),
                'chroma_std': np.std(chroma, axis=1),
                'contrast_mean': np.mean(contrast, axis=1),
                'contrast_std': np.std(contrast, axis=1),
                'tonnetz_mean': np.mean(tonnetz, axis=1),
                'tonnetz_std': np.std(tonnetz, axis=1),
                'energy_mean': np.mean(energy),
                'energy_std': np.std(energy)
            }
            
            # Flatten tất cả features thành vector
            feature_vector = np.concatenate([
                features['mfcc_mean'],
                features['mfcc_std'],
                [features['spectral_centroid_mean']],
                [features['spectral_centroid_std']],
                [features['spectral_rolloff_mean']],
                [features['spectral_rolloff_std']],
                [features['spectral_bandwidth_mean']],
                [features['spectral_bandwidth_std']],
                [features['zero_crossing_rate_mean']],
                [features['zero_crossing_rate_std']],
                [features['pitch_mean']],
                [features['pitch_std']],
                [features['duration']],
                features['chroma_mean'],
                features['chroma_std'],
                features['contrast_mean'],
                features['contrast_std'],
                features['tonnetz_mean'],
                features['tonnetz_std'],
                [features['energy_mean']],
                [features['energy_std']]
            ])
            
            return {
                'features': feature_vector,
                'quality': self.assess_audio_quality(y_trimmed, sr),
                'duration': features['duration'],
                'method': 'mfcc'
            }
            
        except Exception as e:
            logger.error(f"Feature extraction failed: {e}")
            raise
    
    def assess_audio_quality(self, audio, sr):
        """Đánh giá chất lượng âm thanh"""
        # Tính SNR (Signal-to-Noise Ratio)
        signal_power = np.mean(audio ** 2)
        noise_power = np.mean((audio - np.mean(audio)) ** 2)
        snr = 10 * np.log10(signal_power / (noise_power + 1e-10))
        
        # Tính độ rõ ràng (clarity)
        spectral_centroid = librosa.feature.spectral_centroid(y=audio, sr=sr)
        clarity = np.mean(spectral_centroid)
        
        # Tính điểm chất lượng tổng hợp
        quality_score = min(1.0, max(0.0, (snr + 20) / 40 + clarity / 5000))
        
        return quality_score
    
    def enroll_user(self, user_id, audio_files):
        """Đăng ký người dùng với nhiều mẫu âm thanh"""
        try:
            all_features = []
            qualities = []
            methods = []
            
            for audio_file in audio_files:
                if os.path.exists(audio_file):
                    result = self.extract_voice_features(audio_file)
                    all_features.append(result['features'])
                    qualities.append(result['quality'])
                    methods.append(result.get('method', 'mfcc'))
            
            if not all_features:
                raise ValueError("No valid audio files provided")
            
            # Kiểm tra xem có dùng Pyannote không
            method = methods[0] if methods else 'mfcc'
            
            if method == 'pyannote':
                # Với Pyannote: lấy embedding trung bình
                template_features = np.mean(all_features, axis=0)
                average_quality = np.mean(qualities)
                
                # Lưu template Pyannote
                template_data = {
                    'features': template_features.tolist(),
                    'quality': average_quality,
                    'method': 'pyannote'
                }
                
                logger.info(f"User {user_id} enrolled with Pyannote.audio, embedding shape: {template_features.shape}")
                
            else:
                # Với MFCC: tạo template và GMM như cũ
                template_features = np.mean(all_features, axis=0)
                average_quality = np.mean(qualities)
                
                # Train GMM model
                gmm = GaussianMixture(n_components=3, random_state=42)
                gmm.fit(np.array(all_features))
                
                # Lưu template và model
                template_data = {
                    'features': template_features.tolist(),
                    'gmm_means': gmm.means_.tolist(),
                    'gmm_covariances': gmm.covariances_.tolist(),
                    'gmm_weights': gmm.weights_.tolist(),
                    'quality': average_quality,
                    'method': 'mfcc'
                }
                
                logger.info(f"User {user_id} enrolled with MFCC, features shape: {template_features.shape}")
            
            # Lưu vào database
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR REPLACE INTO voice_templates 
                (user_id, template_data, enrollment_quality, last_updated)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ''', (user_id, json.dumps(template_data), average_quality))
            
            conn.commit()
            conn.close()
            
            logger.info(f"User {user_id} enrolled successfully with {method}, quality {average_quality:.2f}")
            
            return {
                'success': True,
                'user_id': user_id,
                'quality': average_quality,
                'samples_count': len(all_features),
                'method': method
            }
            
        except Exception as e:
            logger.error(f"Enrollment failed for user {user_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def authenticate_user(self, user_id, audio_file):
        """Xác thực người dùng bằng âm thanh với Pyannote.audio hoặc MFCC fallback"""
        try:
            # Trích xuất features từ audio test
            test_result = self.extract_voice_features(audio_file)
            test_features = test_result['features']
            method = test_result.get('method', 'unknown')
            
            # Lấy template từ database
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT template_data FROM voice_templates WHERE user_id = ?
            ''', (user_id,))
            
            result = cursor.fetchone()
            if not result:
                conn.close()
                return {
                    'authenticated': False,
                    'confidence': 0.0,
                    'message': 'User not enrolled'
                }
            
            template_data = json.loads(result[0])
            template_features = np.array(template_data['features'])
            template_method = template_data.get('method', 'mfcc')
            
            # KIỂM TRA DUMMY TEMPLATE
            if len(template_features) == 37:  # Dummy template size
                logger.warning(f"Detected dummy template for user {user_id}")
                conn.close()
                return {
                    'authenticated': False,
                    'confidence': 0.0,
                    'message': 'Dummy template detected - please re-enroll with real audio'
                }
            
            # Kiểm tra pattern của dummy template
            if 'gmm_means' in template_data:
                gmm_means = template_data['gmm_means']
                if len(gmm_means) > 0 and len(gmm_means[0]) == 37:
                    first_mean = gmm_means[0]
                    if all(abs(val - float(user_id) * 0.1) < 0.01 for i, val in enumerate(first_mean[:5])):
                        logger.warning(f"Detected dummy GMM template for user {user_id}")
                        conn.close()
                        return {
                            'authenticated': False,
                            'confidence': 0.0,
                            'message': 'Dummy GMM template detected - please re-enroll'
                        }
            
            # XÁC THỰC VỚI PYANNOTE.AUDIO (ƯU TIÊN)
            if method == 'pyannote' and template_method == 'pyannote':
                logger.info(f"Using Pyannote.audio authentication for user {user_id}")
                
                # Tính cosine distance với Pyannote embeddings
                distance = cdist(test_features[np.newaxis, :], template_features[np.newaxis, :], metric="cosine")[0, 0]
                
                # Pyannote threshold: distance < 0.5 = same speaker
                authenticated = distance < 0.5
                confidence = 1.0 - distance  # Convert distance to confidence
                
                logger.info(f"=== PYANNOTE AUTHENTICATION DETAILS ===")
                logger.info(f"User: {user_id}")
                logger.info(f"Distance: {distance:.3f}")
                logger.info(f"Confidence: {confidence:.3f}")
                logger.info(f"Threshold: 0.5")
                logger.info(f"Result: {'SUCCESS' if authenticated else 'FAILED'}")
                
                # Lưu kết quả authentication
                cursor.execute('''
                    INSERT INTO voice_authentications 
                    (user_id, audio_file, confidence_score, authentication_result)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, audio_file, confidence, 'success' if authenticated else 'failed'))
                
                conn.commit()
                conn.close()
                
                return {
                    'authenticated': authenticated,
                    'confidence': confidence,
                    'message': 'Authentication successful' if authenticated else f'Authentication failed - distance {distance:.3f} >= threshold 0.5',
                    'details': {
                        'method': 'pyannote',
                        'distance': distance,
                        'confidence': confidence,
                        'threshold': 0.5
                    }
                }
            
            # FALLBACK: XÁC THỰC VỚI MFCC
            else:
                logger.info(f"Using MFCC authentication for user {user_id}")
                
                # 1. Cosine similarity
                cosine_sim = cosine_similarity(
                    test_features.reshape(1, -1),
                    template_features.reshape(1, -1)
                )[0][0]
                
                # 2. Correlation coefficient
                correlation = np.corrcoef(test_features, template_features)[0, 1]
                correlation_sim = max(0, correlation)
                
                # 3. Euclidean distance (absolute, không dùng vào combined score)
                euclidean_dist = np.linalg.norm(test_features - template_features)
                
                # 4. Manhattan distance (absolute, không dùng vào combined score)
                manhattan_dist = np.sum(np.abs(test_features - template_features))
                
                # 5. Liveness detection - kiểm tra độ biến thiên
                test_variation = np.std(test_features)
                template_variation = np.std(template_features)
                variation_ratio = min(test_variation, template_variation) / max(test_variation, template_variation)
                
                # 6. Combined score: chỉ dùng cosine + correlation
                combined_score = 0.8 * cosine_sim + 0.2 * correlation_sim
                
                # 7. Nếu Euclidean < 0.1 và cosine < 0.98 => FAIL (nghi ngờ spoof)
                if euclidean_dist < 0.1 and cosine_sim < 0.98:
                    logger.warning(f"Absolute distance too small but cosine low: euclidean={euclidean_dist:.3f}, cosine={cosine_sim:.3f}")
                    conn.close()
                    return {
                        'authenticated': False,
                        'confidence': combined_score,
                        'message': 'Voice too similar in absolute value but not in direction (possible spoof)'
                    }
                
                # 8. Liveness penalty nếu variation quá thấp
                if variation_ratio < 0.3:
                    liveness_penalty = 0.2
                    combined_score *= (1 - liveness_penalty)
                    logger.warning(f"Low variation detected for user {user_id}: ratio={variation_ratio:.3f}")
                
                # 9. Threshold cố định cao hơn
                base_threshold = 0.85  # Giảm xuống từ 0.993
                final_threshold = base_threshold
                
                # 10. Kiểm tra replay attack (cosine quá cao + variation thấp)
                if cosine_sim > 0.995 and variation_ratio < 0.2:
                    logger.warning(f"Replay attack detected for user {user_id}: similarity={cosine_sim:.3f}, variation={variation_ratio:.3f}")
                    conn.close()
                    return {
                        'authenticated': False,
                        'confidence': combined_score,
                        'message': 'Replay attack detected - suspiciously high similarity with low variation'
                    }
                
                # 11. Kiểm tra chất lượng audio
                audio_quality = test_result.get('quality', 0.0)
                if audio_quality < 0.6:
                    logger.warning(f"Low audio quality for user {user_id}: {audio_quality:.3f}")
                    conn.close()
                    return {
                        'authenticated': False,
                        'confidence': combined_score,
                        'message': 'Audio quality too low for reliable authentication'
                    }
                
                # 12. Kiểm tra độ dài audio
                audio_duration = test_result.get('duration', 0.0)
                if audio_duration < 3.0:
                    logger.warning(f"Audio too short for user {user_id}: {audio_duration:.1f}s")
                    conn.close()
                    return {
                        'authenticated': False,
                        'confidence': combined_score,
                        'message': 'Audio too short for reliable authentication'
                    }
                
                # 13. XÁC THỰC CUỐI CÙNG
                authenticated = combined_score >= final_threshold
                
                # Log chi tiết
                logger.info(f"=== MFCC AUTHENTICATION DETAILS ===")
                logger.info(f"User: {user_id}")
                logger.info(f"Cosine: {cosine_sim:.3f}")
                logger.info(f"Correlation: {correlation_sim:.3f}")
                logger.info(f"Euclidean: {euclidean_dist:.3f}")
                logger.info(f"Manhattan: {manhattan_dist:.3f}")
                logger.info(f"Combined: {combined_score:.3f}")
                logger.info(f"Threshold: {final_threshold:.3f}")
                logger.info(f"Variation ratio: {variation_ratio:.3f}")
                logger.info(f"Audio quality: {audio_quality:.3f}")
                logger.info(f"Result: {'SUCCESS' if authenticated else 'FAILED'}")
                
                # Lưu kết quả authentication
                cursor.execute('''
                    INSERT INTO voice_authentications 
                    (user_id, audio_file, confidence_score, authentication_result)
                    VALUES (?, ?, ?, ?)
                ''', (user_id, audio_file, combined_score, 'success' if authenticated else 'failed'))
                
                conn.commit()
                conn.close()
                
                return {
                    'authenticated': authenticated,
                    'confidence': combined_score,
                    'message': 'Authentication successful' if authenticated else f'Authentication failed - score {combined_score:.3f} < threshold {final_threshold:.3f}',
                    'details': {
                        'method': 'mfcc',
                        'cosine_sim': cosine_sim,
                        'correlation_sim': correlation_sim,
                        'euclidean_dist': euclidean_dist,
                        'manhattan_dist': manhattan_dist,
                        'combined_score': combined_score,
                        'threshold': final_threshold,
                        'variation_ratio': variation_ratio,
                        'audio_quality': audio_quality
                    }
                }
            
        except Exception as e:
            logger.error(f"Authentication failed for user {user_id}: {e}")
            return {
                'authenticated': False,
                'confidence': 0.0,
                'message': f'Authentication error: {str(e)}'
            }

class RealVoiceCallCenter:
    """
    Hệ thống tổng đài thực tế với Twilio Voice
    """
    
    def __init__(self):
        """Khởi tạo hệ thống tổng đài thực tế"""
        # Twilio credentials
        self.account_sid = os.getenv('TWILIO_ACCOUNT_SID')
        self.auth_token = os.getenv('TWILIO_AUTH_TOKEN')
        self.phone_number = os.getenv('TWILIO_PHONE_NUMBER')
        
        if not all([self.account_sid, self.auth_token, self.phone_number]):
            logger.error("Twilio credentials not configured")
            raise ValueError("Twilio credentials missing")
        
        self.client = Client(self.account_sid, self.auth_token)
        
        # Khởi tạo Flask app
        self.app = Flask(__name__)
        self.setup_routes()
        
        # Khởi tạo Voice Biometrics Engine
        self.voice_engine = RealVoiceBiometricsEngine()
        
        # Khởi tạo Speech Recognition
        self.recognizer = sr.Recognizer()
        
        # Khởi tạo Text-to-Speech
        self.tts_engine = pyttsx3.init()
        self.tts_engine.setProperty('rate', 150)
        self.tts_engine.setProperty('volume', 0.9)
        
        # Database
        self.db_path = "real_call_center.db"
        self.init_database()
        
        # Session storage
        self.active_sessions = {}
        
        # BẢO MẬT: Rate limiting và security tracking
        self.auth_attempts = {}  # Track authentication attempts per phone number
        self.blocked_numbers = set()  # Blocked phone numbers
        self.max_auth_attempts = 3  # Maximum failed attempts per hour
        self.block_duration = 3600  # Block duration in seconds (1 hour)
        
        # BÁO CÁO: Call activity tracking cho Excel export
        self.call_activities = []  # List để lưu tất cả hoạt động cuộc gọi
        
        logger.info("Real Voice Call Center initialized")
    
    def init_database(self):
        """Khởi tạo database cho tổng đài"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_code TEXT UNIQUE,
                phone_number TEXT UNIQUE,
                name TEXT,
                email TEXT,
                voice_enrolled BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS call_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                call_sid TEXT,
                from_number TEXT,
                to_number TEXT,
                customer_id INTEGER,
                call_status TEXT,
                call_duration INTEGER,
                recording_url TEXT,
                transcript TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES customers (id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS service_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_code TEXT UNIQUE,
                customer_id INTEGER,
                call_sid TEXT,
                service_type TEXT,
                request_data TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES customers (id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def setup_routes(self):
        """Thiết lập các route cho webhook"""
        
        @self.app.route('/webhook/voice', methods=['POST'])
        def handle_voice_call():
            """Xử lý cuộc gọi đến"""
            return self.handle_incoming_call()
        
        @self.app.route('/webhook/gather', methods=['POST'])
        def handle_gather():
            """Xử lý input từ người dùng"""
            return self.handle_user_input()
        
        @self.app.route('/webhook/record', methods=['POST'])
        def handle_recording():
            """Xử lý recording hoàn tất"""
            return self.handle_voice_recording()
        
        @self.app.route('/webhook/service', methods=['POST'])
        def handle_service():
            """Xử lý menu dịch vụ"""
            return self.handle_service_menu()
        
        @self.app.route('/webhook/status', methods=['POST'])
        def handle_status():
            """Xử lý status callback"""
            return self.handle_call_status()
        
        @self.app.route('/api/enroll', methods=['POST'])
        def api_enroll():
            """API endpoint cho đăng ký Voice Biometrics"""
            return self.api_voice_enrollment()
        
        @self.app.route('/api/authenticate', methods=['POST'])
        def api_authenticate():
            """API endpoint cho xác thực Voice Biometrics"""
            return self.api_voice_authentication()
        
        @self.app.route('/health', methods=['GET'])
        def health_check():
            """Health check endpoint"""
            return jsonify({
                'status': 'healthy',
                'service': 'Real Voice Call Center',
                'timestamp': datetime.now().isoformat()
            })
        
        @self.app.route('/api/export-excel', methods=['GET'])
        def export_excel():
            """API endpoint để xuất báo cáo Excel"""
            return self.export_call_report_excel()
        
        @self.app.route('/api/call-stats', methods=['GET'])
        def call_stats():
            """API endpoint để xem thống kê cuộc gọi"""
            return self.get_call_statistics()
        
        @self.app.route('/download/<filename>', methods=['GET'])
        def download_file(filename):
            """Download file Excel"""
            try:
                filepath = os.path.join(os.getcwd(), filename)
                if os.path.exists(filepath):
                    return send_file(filepath, as_attachment=True, download_name=filename)
                else:
                    return jsonify({'error': 'File không tồn tại'}), 404
            except Exception as e:
                return jsonify({'error': f'Lỗi download: {str(e)}'}), 500
        
        @self.app.route('/webhook/sms', methods=['GET', 'POST'])
        def handle_sms():
            """Xử lý SMS đến"""
            if request.method == 'GET':
                return "SMS webhook endpoint is ready. Use POST method.", 200
            return self.handle_incoming_sms()
        
        @self.app.route('/webhook/sms_status', methods=['POST'])
        def handle_sms_status():
            """Xử lý SMS status callback"""
            return self.handle_sms_status_callback()
    
    def handle_incoming_call(self):
        """Xử lý cuộc gọi đến"""
        response = VoiceResponse()
        
        from_number = request.form.get('From')
        call_sid = request.form.get('CallSid')
        
        logger.info(f"Incoming call from {from_number}, SID: {call_sid}")
        
        # Tạo session
        session_id = str(uuid.uuid4())[:8]
        self.active_sessions[call_sid] = {
            'session_id': session_id,
            'from_number': from_number,
            'state': 'initial',
            'customer_id': None,
            'attempts': 0
        }
        
        # Chào hỏi  
        response.say(
            "Xin chào! Chào mừng bạn đến với Tổng đài Bảo hiểm TL. "
            "Hệ thống sử dụng công nghệ Voice Biometrics để xác thực khách hàng.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Menu chính
        gather = response.gather(
            num_digits=1,
            timeout=10,
            action='/webhook/gather',
            method='POST'
        )
        
        gather.say(
            "Vui lòng chọn: "
            "Phím 1 để đăng ký tài khoản mới, "
            "Phím 2 để xác thực và sử dụng dịch vụ, "
            "Phím 3 để gặp nhân viên tư vấn.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Fallback nếu không có input
        response.say(
            "Chúng tôi không nhận được lựa chọn của bạn. "
            "Xin vui lòng gọi lại. Cảm ơn!",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        return str(response)
    
    def handle_user_input(self):
        """Xử lý input từ người dùng"""
        response = VoiceResponse()
        
        call_sid = request.form.get('CallSid')
        digits = request.form.get('Digits')
        speech_result = request.form.get('SpeechResult')
        speech_confidence = request.form.get('Confidence')
        
        # Debug: Log tất cả form data
        logger.info(f"=== WEBHOOK GATHER ===")
        logger.info(f"Call SID: {call_sid}")
        logger.info(f"Digits: {digits}")
        logger.info(f"Speech Result: '{speech_result}'")
        logger.info(f"Speech Confidence: {speech_confidence}")
        logger.info(f"All form data: {dict(request.form)}")
        
        if call_sid not in self.active_sessions:
            logger.error(f"Call SID {call_sid} not found in active sessions")
            response.say("Phiên làm việc không hợp lệ. Xin vui lòng gọi lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            return str(response)
        
        session = self.active_sessions[call_sid]
        logger.info(f"Current session state: {session['state']}, Session data: {session}")
        
        try:
            # Xử lý theo state hiện tại
            if session['state'] == 'initial':
                # Menu chính - chỉ xử lý digits
                logger.info(f"Processing initial menu selection: {digits}")
                if digits == '1':
                    return self.handle_enrollment_flow(call_sid, response)
                elif digits == '2':
                    return self.handle_authentication_flow(call_sid, response)
                elif digits == '3':
                    return self.handle_advisor_connection(call_sid, response)
                else:
                    response.say("Lựa chọn không hợp lệ. Xin vui lòng thử lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
                    response.redirect('/webhook/voice')
            
            elif session['state'] == 'enrollment':
                logger.info(f"Processing enrollment step")
                return self.process_enrollment_step(call_sid, response, speech_result, digits)
            
            elif session['state'] == 'authentication':
                logger.info(f"Processing authentication step")
                return self.process_authentication_step(call_sid, response, speech_result, digits)
            
            elif session['state'] == 'recording':
                logger.info(f"Processing recording step")
                return self.process_recording_step(call_sid, response, speech_result, digits)
            
            else:
                logger.error(f"Unknown session state: {session['state']}")
                response.say("Có lỗi xảy ra trong hệ thống. Xin vui lòng gọi lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
        
        except Exception as e:
            logger.error(f"Error processing user input: {e}", exc_info=True)
            response.say("Xin lỗi, có lỗi xảy ra. Vui lòng thử lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            response.redirect('/webhook/voice')
        
        return str(response)
    
    def handle_enrollment_flow(self, call_sid, response):
        """Xử lý quy trình đăng ký"""
        session = self.active_sessions[call_sid]
        session['state'] = 'enrollment'
        session['enrollment_step'] = 'name'  # Đặt step ngay từ đầu
        
        response.say(
            "Bạn đã chọn đăng ký tài khoản mới với Voice Biometrics. "
            "Chúng tôi sẽ thu thập thông tin và tạo mẫu giọng nói cho bạn.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Thu thập thông tin cơ bản với timeout dài hơn
        gather = response.gather(
            input='speech',
            timeout=20,  # Tăng lên 20 giây
            action='/webhook/gather',
            method='POST',
            language='vi-VN',  # Thêm language
            speech_timeout='auto'  # Tự động detect khi nói xong
        )
        
        gather.say(
            "Vui lòng nói họ tên của bạn. Bạn có 20 giây để trả lời:",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Fallback nếu không nghe được
        response.say(
            "Xin lỗi, chúng tôi không nghe thấy phản hồi của bạn. Vui lòng gọi lại.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        return str(response)
    
    def handle_authentication_flow(self, call_sid, response):
        """Xử lý quy trình xác thực"""
        session = self.active_sessions[call_sid]
        from_number = session.get('from_number')
        
        # KIỂM TRA RATE LIMITING
        if not self.check_rate_limit(from_number):
            response.say(
                "Tài khoản của bạn đã bị tạm khóa do quá nhiều lần xác thực thất bại. "
                "Vui lòng thử lại sau 1 giờ hoặc liên hệ nhân viên hỗ trợ.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            logger.warning(f"Rate limited authentication attempt from {from_number}")
            return str(response)
        
        session['state'] = 'authentication'
        session['auth_step'] = 'customer_info'  # Đặt step ngay từ đầu
        
        response.say(
            "Bạn đã chọn xác thực bằng Voice Biometrics. "
            "Vui lòng cung cấp thông tin để chúng tôi tìm tài khoản.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Thu thập thông tin khách hàng với timeout dài hơn
        gather = response.gather(
            input='speech',
            timeout=20,  # Tăng lên 20 giây
            action='/webhook/gather',
            method='POST',
            language='vi-VN',  # Thêm language
            speech_timeout='auto'  # Tự động detect khi nói xong
        )
        
        gather.say(
            "Vui lòng nói mã khách hàng hoặc số điện thoại đã đăng ký. Bạn có 20 giây để trả lời:",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Fallback nếu không nghe được
        response.say(
            "Xin lỗi, chúng tôi không nghe thấy phản hồi của bạn. Vui lòng gọi lại.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        return str(response)
    
    def handle_advisor_connection(self, call_sid, response):
        """Xử lý kết nối với nhân viên tư vấn"""
        response.say(
            "Chúng tôi đang kết nối bạn với nhân viên tư vấn. "
            "Vui lòng chờ trong giây lát.",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Trong thực tế, đây sẽ là số điện thoại của nhân viên
        response.dial('+847906591377')  # Thay bằng số thật
        
        return str(response)
    
    def handle_voice_recording(self):
        """Xử lý recording hoàn tất"""
        call_sid = request.form.get('CallSid')
        recording_url = request.form.get('RecordingUrl')
        recording_sid = request.form.get('RecordingSid')
        recording_duration = request.form.get('RecordingDuration')
        
        # Debug: Log tất cả recording data
        logger.info(f"=== WEBHOOK RECORD ===")
        logger.info(f"Call SID: {call_sid}")
        logger.info(f"Recording URL: {recording_url}")
        logger.info(f"Recording SID: {recording_sid}")
        logger.info(f"Recording Duration: {recording_duration}")
        logger.info(f"All recording data: {dict(request.form)}")
        
        if call_sid not in self.active_sessions:
            logger.error(f"Recording - Call SID {call_sid} not found in active sessions")
            response = VoiceResponse()
            response.say("Phiên làm việc không hợp lệ.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            return str(response)
        
        session = self.active_sessions[call_sid]
        logger.info(f"Recording - Current session: {session}")
        
        # Lưu recording URL vào session
        session['recording_url'] = recording_url
        session['recording_sid'] = recording_sid
        session['recording_duration'] = recording_duration
        
        response = VoiceResponse()
        
        try:
            # Kiểm tra duration để đảm bảo có recording
            duration = int(recording_duration) if recording_duration else 0
            
            if duration < 2:  # Quá ngắn
                response.say(
                    "Recording quá ngắn. Vui lòng thử lại và nói to hơn:",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                
                # Quay lại recording
                if session.get('recording_type') == 'enrollment':
                    return self.start_voice_recording(call_sid, response)
                else:
                    return self.start_voice_verification(call_sid, response)
            
            response.say(
                f"Cảm ơn bạn! Chúng tôi đã ghi nhận {duration} giây audio của bạn.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Tùy chọn cho người dùng
            gather = response.gather(
                num_digits=1,
                timeout=15,
                action='/webhook/gather',
                method='POST'
            )
            
            gather.say(
                "Bấm 1 để ghi âm lại, bấm 2 để hoàn tất, bấm 0 để nghe lại hướng dẫn.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Fallback nếu không có input - KHÔNG AUTO COMPLETE
            response.say(
                "Không nhận được lựa chọn. Bấm 2 để hoàn tất hoặc 1 để ghi lại.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # ĐỪNG auto complete - để user tự chọn
            # Chuyển session sang recording state để handle đúng
            session['state'] = 'recording'
            
        except Exception as e:
            logger.error(f"Error in handle_voice_recording: {e}", exc_info=True)
            response.say(
                "Có lỗi trong quá trình xử lý recording. Vui lòng thử lại.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Fallback: chuyển về recording state để user chọn
            session['state'] = 'recording'
            response.say(
                "Bấm 2 để hoàn tất hoặc 1 để ghi lại.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
        
        return str(response)
    
    def handle_service_menu(self):
        """Xử lý menu dịch vụ sau khi xác thực thành công"""
        response = VoiceResponse()
        
        call_sid = request.form.get('CallSid')
        digits = request.form.get('Digits')
        
        logger.info(f"=== SERVICE MENU DEBUG ===")
        logger.info(f"Call SID: {call_sid}")
        logger.info(f"Digits: {digits}")
        logger.info(f"Active sessions: {list(self.active_sessions.keys())}")
        
        if call_sid not in self.active_sessions:
            logger.error(f"Call SID {call_sid} not found in active sessions!")
            response.say("Phiên làm việc không hợp lệ.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            return str(response)
        
        session = self.active_sessions[call_sid]
        logger.info(f"Session data: {session}")
        logger.info(f"Customer ID in session: {session.get('customer_id')}")
        logger.info(f"Service menu - Call: {call_sid}, Choice: {digits}")
        
        if digits == '1':
            # Cập nhật thông tin tài khoản
            request_code = self.generate_request_code()
            
            response.say(
                "Cảm ơn quý khách. Hệ thống sẽ gửi đường link cập nhật đến tin nhắn số điện thoại. "
                f"Mã yêu cầu của quý khách là {request_code}. "
                "Vui lòng gửi hồ sơ xác minh qua email: hotro@baohiemtl.com hoặc Zalo: Zalo Bảo hiểm TL.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Gửi SMS với link cập nhật
            self.send_service_sms(session, 'update_account', request_code)
            
            # LOG YÊU CẦU DỊCH VỤ
            self.log_service_request(
                call_sid=call_sid,
                customer_id=session.get('customer_id'),
                service_type='update_account',
                request_code=request_code,
                phone_number=session.get('from_number', ''),
                customer_name=''  # Sẽ được lấy từ database
            )
            
            # TỰ ĐỘNG LƯU VÀO FILE EXCEL NGAY LẬP TỨC
            try:
                self.auto_save_to_excel()
                logger.info(f"Auto-saved service request to Excel for call {call_sid}")
            except Exception as excel_error:
                logger.error(f"Error auto-saving to Excel: {excel_error}")
        
        elif digits == '2':
            # Gửi yêu cầu bồi thường
            request_code = self.generate_request_code()
            
            response.say(
                "Cảm ơn quý khách. Hệ thống sẽ gửi đường link đến tin nhắn số điện thoại của quý khách. "
                "Xin quý khách vui lòng điền thông tin bồi thường. "
                f"Mã yêu cầu của quý khách là {request_code}. "
                "Quý khách vui lòng gửi hồ sơ qua email hoặc Zalo công ty.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Gửi SMS với link bồi thường
            self.send_service_sms(session, 'compensation', request_code)
            
            # LOG YÊU CẦU DỊCH VỤ
            self.log_service_request(
                call_sid=call_sid,
                customer_id=session.get('customer_id'),
                service_type='compensation',
                request_code=request_code,
                phone_number=session.get('from_number', ''),
                customer_name=''  # Sẽ được lấy từ database
            )
            
            # TỰ ĐỘNG LƯU VÀO FILE EXCEL NGAY LẬP TỨC
            try:
                self.auto_save_to_excel()
                logger.info(f"Auto-saved service request to Excel for call {call_sid}")
            except Exception as excel_error:
                logger.error(f"Error auto-saving to Excel: {excel_error}")
        
        elif digits == '3':
            # Thanh toán hóa đơn
            request_code = self.generate_request_code()
            
            response.say(
                "Cảm ơn quý khách. Đường link thanh toán sẽ được gửi đến điện thoại. "
                f"Mã yêu cầu của quý khách là {request_code}. "
                "Vui lòng làm theo hướng dẫn.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Gửi SMS với link thanh toán
            self.send_service_sms(session, 'payment', request_code)
            
            # LOG YÊU CẦU DỊCH VỤ
            self.log_service_request(
                call_sid=call_sid,
                customer_id=session.get('customer_id'),
                service_type='payment',
                request_code=request_code,
                phone_number=session.get('from_number', ''),
                customer_name=''  # Sẽ được lấy từ database
            )
            
            # TỰ ĐỘNG LƯU VÀO FILE EXCEL NGAY LẬP TỨC
            try:
                self.auto_save_to_excel()
                logger.info(f"Auto-saved service request to Excel for call {call_sid}")
            except Exception as excel_error:
                logger.error(f"Error auto-saving to Excel: {excel_error}")
        
        elif digits == '0':
            # Kết thúc
            response.say(
                "Cảm ơn bạn đã sử dụng dịch vụ tổng đài Bảo hiểm TL. "
                "Chúc bạn một ngày tốt lành!",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            return str(response)
        
        else:
            response.say(
                "Lựa chọn không hợp lệ. Vui lòng bấm phím 1, 2, 3 hoặc 0.",
                voice='Google.vi-VN-Wavenet-A', 
                language='vi-VN'
            )
            response.redirect('/webhook/service')
            return str(response)
        
        # Quay lại menu chính sau khi hoàn tất
        response.pause(length=2)
        response.say("Cảm ơn bạn!", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
        response.redirect('/webhook/voice')
        
        return str(response)
    
    def handle_call_status(self):
        """Xử lý status callback"""
        call_sid = request.form.get('CallSid')
        call_status = request.form.get('CallStatus')
        
        logger.info(f"Call {call_sid} status: {call_status}")
        
        # Cleanup session khi cuộc gọi kết thúc
        if call_status in ['completed', 'failed', 'canceled']:
            if call_sid in self.active_sessions:
                del self.active_sessions[call_sid]
        
        return jsonify({'status': 'ok'})
    
    def api_voice_enrollment(self):
        """API endpoint cho đăng ký Voice Biometrics"""
        try:
            data = request.get_json()
            user_id = data.get('user_id')
            
            if not user_id:
                return jsonify({'error': 'user_id required'}), 400
            
            # Xử lý audio files từ request
            audio_files = []
            if 'audio_files' in request.files:
                for file in request.files.getlist('audio_files'):
                    if file.filename:
                        filename = secure_filename(file.filename)
                        filepath = os.path.join(self.voice_engine.audio_dir, filename)
                        file.save(filepath)
                        audio_files.append(filepath)
            
            if not audio_files:
                return jsonify({'error': 'No audio files provided'}), 400
            
            # Thực hiện enrollment
            result = self.voice_engine.enroll_user(user_id, audio_files)
            
            return jsonify(result)
            
        except Exception as e:
            logger.error(f"API enrollment error: {e}")
            return jsonify({'error': str(e)}), 500
    
    def api_voice_authentication(self):
        """API endpoint cho xác thực Voice Biometrics"""
        try:
            data = request.get_json()
            user_id = data.get('user_id')
            
            if not user_id:
                return jsonify({'error': 'user_id required'}), 400
            
            # Xử lý audio file từ request
            if 'audio_file' not in request.files:
                return jsonify({'error': 'No audio file provided'}), 400
            
            file = request.files['audio_file']
            if file.filename:
                filename = secure_filename(file.filename)
                filepath = os.path.join(self.voice_engine.audio_dir, filename)
                file.save(filepath)
                
                # Thực hiện authentication
                result = self.voice_engine.authenticate_user(user_id, filepath)
                
                return jsonify(result)
            
            return jsonify({'error': 'Invalid audio file'}), 400
            
        except Exception as e:
            logger.error(f"API authentication error: {e}")
            return jsonify({'error': str(e)}), 500
    
    def run(self, host='0.0.0.0', port=5000, debug=False):
        """Chạy hệ thống tổng đài"""
        logger.info(f"Starting Real Voice Call Center on {host}:{port}")
        logger.info(f"Twilio phone number: {self.phone_number}")
        logger.info(f"Webhook URL: http://{host}:{port}/webhook/voice")
        
        self.app.run(host=host, port=port, debug=debug)

    def process_enrollment_step(self, call_sid, response, speech_result, digits):
        """Xử lý các bước đăng ký"""
        session = self.active_sessions[call_sid]
        
        logger.info(f"Enrollment step processing - Step: {session.get('enrollment_step')}, Speech: '{speech_result}', Digits: '{digits}'")
        
        if 'enrollment_step' not in session:
            session['enrollment_step'] = 'name'
        
        if session['enrollment_step'] == 'name':
            if speech_result and len(speech_result.strip()) > 0:
                session['customer_name'] = speech_result.strip()
                session['enrollment_step'] = 'phone'
                
                response.say(
                    f"Cảm ơn bạn {speech_result}. Bây giờ vui lòng nói số điện thoại của bạn:",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                
                gather = response.gather(
                    input='speech',
                    timeout=20,
                    action='/webhook/gather',
                    method='POST',
                    language='vi-VN',
                    speech_timeout='auto'
                )
                
                gather.say(
                    "Số điện thoại, bạn có 20 giây để trả lời:",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                
                # Fallback
                response.say(
                    "Xin lỗi, chúng tôi không nghe thấy số điện thoại. Vui lòng thử lại:",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
            else:
                # Retry với gợi ý
                session['name_attempts'] = session.get('name_attempts', 0) + 1
                
                if session['name_attempts'] < 3:
                    response.say(
                        "Xin lỗi, tôi không nghe rõ họ tên của bạn. "
                        "Vui lòng nói to và rõ ràng hơn:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    gather = response.gather(
                        input='speech',
                        timeout=20,
                        action='/webhook/gather',
                        method='POST',
                        language='vi-VN',
                        speech_timeout='auto'
                    )
                    
                    gather.say(
                        "Họ tên của bạn:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                else:
                    response.say(
                        "Xin lỗi, chúng tôi gặp khó khăn trong việc nhận diện giọng nói. "
                        "Vui lòng liên hệ nhân viên tư vấn.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    return self.handle_advisor_connection(call_sid, response)
        
        elif session['enrollment_step'] == 'phone':
            if speech_result and len(speech_result.strip()) > 0:
                # Xử lý số điện thoại - loại bỏ ký tự không phải số
                phone_cleaned = ''.join(filter(str.isdigit, speech_result))
                
                if len(phone_cleaned) >= 9:  # Số điện thoại VN có ít nhất 9 số
                    session['customer_phone'] = phone_cleaned
                    session['enrollment_step'] = 'voice_recording'
                    
                    response.say(
                        f"Cảm ơn! Số điện thoại là {phone_cleaned}. "
                        "Bây giờ chúng tôi sẽ thu thập mẫu giọng nói của bạn.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    response.say(
                        "Vui lòng đọc to và rõ câu sau đây:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    response.say(
                        "Tôi là khách hàng của Bảo hiểm TL và tôi đồng ý sử dụng giọng nói để xác thực.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    # Bắt đầu ghi âm
                    return self.start_voice_recording(call_sid, response)
                else:
                    response.say(
                        "Số điện thoại không hợp lệ. Vui lòng nói lại:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    gather = response.gather(
                        input='speech',
                        timeout=20,
                        action='/webhook/gather',
                        method='POST',
                        language='vi-VN',
                        speech_timeout='auto'
                    )
                    
                    gather.say(
                        "Số điện thoại gồm 10 hoặc 11 số:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
            else:
                session['phone_attempts'] = session.get('phone_attempts', 0) + 1
                
                if session['phone_attempts'] < 3:
                    response.say(
                        "Xin lỗi, tôi không nghe rõ số điện thoại. "
                        "Vui lòng nói từng số một cách rõ ràng:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    gather = response.gather(
                        input='speech',
                        timeout=20,
                        action='/webhook/gather',
                        method='POST',
                        language='vi-VN',
                        speech_timeout='auto'
                    )
                    
                    gather.say(
                        "Số điện thoại:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                else:
                    response.say(
                        "Xin lỗi, chúng tôi gặp khó khăn trong việc nhận số điện thoại. "
                        "Vui lòng liên hệ nhân viên tư vấn.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    return self.handle_advisor_connection(call_sid, response)
        
        return str(response)
    
    def process_authentication_step(self, call_sid, response, speech_result, digits):
        """Xử lý các bước xác thực"""
        session = self.active_sessions[call_sid]
        
        logger.info(f"Authentication step processing - Step: {session.get('auth_step')}, Speech: '{speech_result}', Digits: '{digits}'")
        
        if 'auth_step' not in session:
            session['auth_step'] = 'customer_info'
        
        if session['auth_step'] == 'customer_info':
            if speech_result and len(speech_result.strip()) > 0:
                # Tìm kiếm khách hàng trong database
                search_term = speech_result.strip()
                customer_id = self.find_customer(search_term)
                
                if customer_id:
                    session['customer_id'] = customer_id
                    session['auth_step'] = 'voice_verification'
                    
                    response.say(
                        "Đã tìm thấy tài khoản của bạn! "
                        "Bây giờ vui lòng đọc câu sau để xác thực giọng nói:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    response.say(
                        "Tôi là khách hàng của Bảo hiểm TL và tôi đồng ý sử dụng giọng nói để xác thực.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    # Bắt đầu ghi âm để xác thực
                    return self.start_voice_verification(call_sid, response)
                else:
                    session['search_attempts'] = session.get('search_attempts', 0) + 1
                    
                    if session['search_attempts'] < 3:
                        response.say(
                            "Không tìm thấy tài khoản. Vui lòng nói lại mã khách hàng hoặc số điện thoại. "
                            "Hãy nói rõ ràng từng ký tự:",
                            voice='Google.vi-VN-Wavenet-A',
                            language='vi-VN'
                        )
                        
                        gather = response.gather(
                            input='speech',
                            timeout=20,
                            action='/webhook/gather',
                            method='POST',
                            language='vi-VN',
                            speech_timeout='auto'
                        )
                        
                        gather.say(
                            f"Lần thử thứ {session['search_attempts'] + 1}. Mã khách hàng hoặc số điện thoại:",
                            voice='Google.vi-VN-Wavenet-A',
                            language='vi-VN'
                        )
                    else:
                        response.say(
                            "Bạn đã nhập sai quá nhiều lần. "
                            "Chúng tôi sẽ chuyển bạn đến nhân viên tư vấn để được hỗ trợ.",
                            voice='Google.vi-VN-Wavenet-A',
                            language='vi-VN'
                        )
                        return self.handle_advisor_connection(call_sid, response)
            else:
                # Không nghe được input
                session['hearing_attempts'] = session.get('hearing_attempts', 0) + 1
                
                if session['hearing_attempts'] < 3:
                    response.say(
                        "Xin lỗi, tôi không nghe rõ thông tin của bạn. "
                        "Vui lòng nói to và rõ ràng hơn:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    
                    gather = response.gather(
                        input='speech',
                        timeout=20,
                        action='/webhook/gather',
                        method='POST',
                        language='vi-VN',
                        speech_timeout='auto'
                    )
                    
                    gather.say(
                        "Mã khách hàng hoặc số điện thoại của bạn:",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                else:
                    response.say(
                        "Xin lỗi, chúng tôi gặp khó khăn trong việc nhận diện giọng nói của bạn. "
                        "Vui lòng liên hệ nhân viên tư vấn.",
                        voice='Google.vi-VN-Wavenet-A',
                        language='vi-VN'
                    )
                    return self.handle_advisor_connection(call_sid, response)
        
        return str(response)
    
    def process_recording_step(self, call_sid, response, speech_result, digits):
        """Xử lý các bước ghi âm"""
        session = self.active_sessions[call_sid]
        
        logger.info(f"Recording step - Digits: '{digits}', Session: {session.get('recording_type')}")
        
        if digits == '1':
            # Ghi âm lại
            response.say(
                "Tốt! Chúng ta sẽ ghi âm lại. Vui lòng đọc câu sau:",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            response.say(
                "Tôi là khách hàng của Bảo hiểm TL và tôi đồng ý sử dụng giọng nói để xác thực.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            if session.get('recording_type') == 'enrollment':
                return self.start_voice_recording(call_sid, response)
            else:
                return self.start_voice_verification(call_sid, response)
                
        elif digits == '2':
            # Hoàn tất
            response.say(
                "Hoàn tất! Đang xử lý thông tin của bạn...",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            if session.get('recording_type') == 'enrollment':
                return self.complete_enrollment(call_sid, response)
            else:
                return self.complete_authentication(call_sid, response)
                
        elif digits == '0':
            # Nghe lại hướng dẫn
            response.say(
                "Hướng dẫn: Bấm 1 để ghi âm lại, bấm 2 để hoàn tất đăng ký.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            gather = response.gather(
                num_digits=1,
                timeout=15,
                action='/webhook/gather',
                method='POST'
            )
            
            gather.say(
                "Vui lòng chọn:",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
        else:
            # Lựa chọn không hợp lệ
            response.say(
                "Lựa chọn không hợp lệ. Bấm 1 để ghi lại, bấm 2 để hoàn tất.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            gather = response.gather(
                num_digits=1,
                timeout=15,
                action='/webhook/gather',
                method='POST'
            )
            
            gather.say(
                "Vui lòng chọn 1 hoặc 2:",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
        
        return str(response)

    def start_voice_recording(self, call_sid, response):
        """Bắt đầu ghi âm giọng nói"""
        session = self.active_sessions[call_sid]
        session['state'] = 'recording'
        session['recording_type'] = 'enrollment'
        
        logger.info(f"Starting voice recording for enrollment - Call: {call_sid}")
        
        response.say(
            "Bắt đầu ghi âm sau tiếng beep. "
            "Vui lòng đọc to và rõ ràng trong vòng 15 giây:",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Ghi âm với timeout 20 giây thay vì 30
        response.record(
            action='/webhook/record',
            method='POST',
            timeout=20,  # Giảm timeout
            finish_on_key='#',
            max_length=20,  # Giảm max length
            play_beep=True,
            trim='trim-silence'  # Tự động cắt khoảng lặng
        )
        
        # Thêm sau khi record timeout
        response.say(
            "Hết thời gian ghi âm. Đang xử lý...",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        return str(response)
    
    def start_voice_verification(self, call_sid, response):
        """Bắt đầu xác thực giọng nói"""
        session = self.active_sessions[call_sid]
        session['state'] = 'recording'
        session['recording_type'] = 'verification'
        
        logger.info(f"Starting voice verification recording - Call: {call_sid}")
        
        response.say(
            "Bắt đầu ghi âm xác thực sau tiếng beep. "
            "Vui lòng đọc to và rõ ràng trong vòng 15 giây:",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        # Ghi âm với timeout 20 giây
        response.record(
            action='/webhook/record',
            method='POST',
            timeout=20,  # Giảm timeout
            finish_on_key='#',
            max_length=20,  # Giảm max length
            play_beep=True,
            trim='trim-silence'  # Tự động cắt khoảng lặng
        )
        
        # Thêm sau khi record timeout
        response.say(
            "Hết thời gian ghi âm. Đang xử lý...",
            voice='Google.vi-VN-Wavenet-A',
            language='vi-VN'
        )
        
        return str(response)
    
    def find_customer(self, search_term):
        """Tìm kiếm khách hàng trong database với xử lý speech input"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Làm sạch search term
            search_cleaned = search_term.strip()
            
            # Thử tìm chính xác trước
            cursor.execute('''
                SELECT id, name FROM customers 
                WHERE customer_code = ? OR phone_number = ?
            ''', (search_cleaned, search_cleaned))
            
            result = cursor.fetchone()
            if result:
                logger.info(f"Found customer by exact match: {result}")
                conn.close()
                return result[0]
            
            # Nếu không tìm thấy, thử extract số điện thoại từ speech
            phone_numbers = ''.join(filter(str.isdigit, search_cleaned))
            if len(phone_numbers) >= 9:  # Số điện thoại VN
                cursor.execute('''
                    SELECT id, name FROM customers 
                    WHERE phone_number LIKE ?
                ''', (f'%{phone_numbers}%',))
                
                result = cursor.fetchone()
                if result:
                    logger.info(f"Found customer by phone number: {result}")
                    conn.close()
                    return result[0]
            
            # Thử tìm theo customer code pattern (TL + numbers)
            if 'tl' in search_cleaned.lower():
                # Extract numbers after TL
                tl_match = re.search(r'tl\s*(\d+)', search_cleaned.lower())
                if tl_match:
                    tl_number = tl_match.group(1)
                    tl_code = f"TL{tl_number}"
                    
                    cursor.execute('''
                        SELECT id, name FROM customers 
                        WHERE customer_code = ?
                    ''', (tl_code,))
                    
                    result = cursor.fetchone()
                    if result:
                        logger.info(f"Found customer by TL code: {result}")
                        conn.close()
                        return result[0]
            
            # Thử tìm bằng fuzzy matching với LIKE
            cursor.execute('''
                SELECT id, name, customer_code FROM customers 
                WHERE customer_code LIKE ? OR phone_number LIKE ? OR name LIKE ?
            ''', (f'%{search_cleaned}%', f'%{search_cleaned}%', f'%{search_cleaned}%'))
            
            result = cursor.fetchone()
            if result:
                logger.info(f"Found customer by fuzzy match: {result}")
                conn.close()
                return result[0]
            
            # Không tìm thấy
            logger.info(f"No customer found for search term: '{search_term}'")
            conn.close()
            return None
            
        except Exception as e:
            logger.error(f"Database search error: {e}")
            return None
    
    def complete_enrollment(self, call_sid, response):
        """Hoàn tất quá trình đăng ký"""
        session = self.active_sessions[call_sid]
        
        try:
            # Tạo customer record với database timeout và retry logic
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.execute("PRAGMA journal_mode=WAL")  # Improve concurrency
            cursor = conn.cursor()
            
            customer_phone = session.get('customer_phone')
            customer_name = session.get('customer_name')
            
            # Check if customer already exists
            cursor.execute('SELECT id, customer_code FROM customers WHERE phone_number = ?', (customer_phone,))
            existing_customer = cursor.fetchone()
            
            if existing_customer:
                customer_id, customer_code = existing_customer
                logger.info(f"Customer {customer_phone} already exists with ID {customer_id}")
                
                # Update voice_enrolled flag
                cursor.execute('''
                    UPDATE customers SET voice_enrolled = 1, name = ? 
                    WHERE id = ?
                ''', (customer_name, customer_id))
            else:
                # Create new customer
                customer_code = f"TL{int(time.time())}"
                
                cursor.execute('''
                    INSERT INTO customers (customer_code, phone_number, name, voice_enrolled)
                    VALUES (?, ?, ?, ?)
                ''', (customer_code, customer_phone, customer_name, True))
                
                customer_id = cursor.lastrowid
                logger.info(f"Created new customer {customer_id} with code {customer_code}")
            
            # Lưu call log
            cursor.execute('''
                INSERT INTO call_logs (call_sid, from_number, customer_id, call_status, recording_url)
                VALUES (?, ?, ?, ?, ?)
            ''', (call_sid, session.get('from_number'), customer_id, 'enrollment_completed', session.get('recording_url')))
            
            conn.commit()
            conn.close()
            
            # Tạo voice template ngay lập tức từ audio thật
            try:
                import requests
                import tempfile
                import os

                recording_url = session.get('recording_url')
                if recording_url:
                    # Download audio từ Twilio
                    auth = (self.account_sid, self.auth_token)
                    recording_response = requests.get(recording_url + '.wav', auth=auth)
                    if recording_response.status_code == 200:
                        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                            temp_file.write(recording_response.content)
                            temp_audio_path = temp_file.name

                        # Extract features và enroll
                        enroll_result = self.voice_engine.enroll_user(str(customer_id), [temp_audio_path])
                        logger.info(f"Enroll result: {enroll_result}")
                        os.unlink(temp_audio_path)
                    else:
                        logger.error(f"Failed to download recording for enrollment: {recording_response.status_code}")
                else:
                    logger.error("No recording_url in session for enrollment")
            except Exception as voice_error:
                logger.error(f"Voice template creation error: {voice_error}")
            
            response.say(
                f"Đăng ký thành công! Mã khách hàng của bạn là {customer_code}. "
                "Giọng nói của bạn đã được đăng ký để xác thực. "
                "Xin vui lòng ghi nhớ mã này để sử dụng cho các lần gọi sau.",
                voice='Google.vi-VN-Wavenet-A',
                language='vi-VN'
            )
            
            # Reset session để quay lại menu chính
            session['state'] = 'initial'
            session.pop('enrollment_step', None)
            session.pop('customer_name', None)
            session.pop('customer_phone', None)
            
            response.pause(length=2)
            response.redirect('/webhook/voice')
            
        except sqlite3.IntegrityError as ie:
            logger.error(f"Database integrity error: {ie}")
            if "UNIQUE constraint failed" in str(ie):
                response.say(
                    "Số điện thoại này đã được đăng ký. Vui lòng sử dụng tính năng xác thực thay vì đăng ký mới.",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
            else:
                response.say("Có lỗi dữ liệu. Vui lòng thử lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            response.redirect('/webhook/voice')
        except sqlite3.OperationalError as oe:
            logger.error(f"Database operational error: {oe}")
            response.say("Hệ thống đang bận. Vui lòng thử lại sau ít phút.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            response.redirect('/webhook/voice')
        except Exception as e:
            logger.error(f"Enrollment completion error: {e}")
            response.say("Có lỗi xảy ra trong quá trình đăng ký. Vui lòng thử lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            response.redirect('/webhook/voice')
        
        return str(response)
    
    def complete_authentication(self, call_sid, response):
        """Hoàn tất quá trình xác thực"""
        session = self.active_sessions[call_sid]
        
        try:
            # Lưu call log
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO call_logs (call_sid, from_number, customer_id, call_status, recording_url)
                VALUES (?, ?, ?, ?, ?)
            ''', (call_sid, session.get('from_number'), session.get('customer_id'), 'authentication_completed', session.get('recording_url')))
            
            conn.commit()
            conn.close()
            
            # THỰC SỰ XÁC THỰC VOICE BIOMETRICS
            recording_url = session.get('recording_url')
            customer_id = session.get('customer_id')
            
            if not recording_url or not customer_id:
                logger.error(f"Missing data for authentication: recording_url={recording_url}, customer_id={customer_id}")
                response.say(
                    "Thiếu dữ liệu xác thực. Vui lòng thử lại.",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                response.redirect('/webhook/voice')
                return str(response)
            
            # Download và xác thực recording
            try:
                # Download recording từ Twilio
                response.say(
                    "Đang xử lý và xác thực giọng nói của bạn...",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                
                import requests
                import tempfile
                
                # Download recording
                auth = (self.account_sid, self.auth_token)
                recording_response = requests.get(recording_url + '.wav', auth=auth)
                
                if recording_response.status_code == 200:
                    # Lưu temporary file
                    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                        temp_file.write(recording_response.content)
                        temp_audio_path = temp_file.name
                    
                    # Thực hiện voice authentication
                    auth_result = self.voice_engine.authenticate_user(str(customer_id), temp_audio_path)
                    
                    # Cleanup temporary file
                    import os
                    os.unlink(temp_audio_path)
                    
                    logger.info(f"Voice authentication result: {auth_result}")
                    
                    # GHI LẠI LẦN THỬ XÁC THỰC
                    from_number = session.get('from_number')
                    auth_success = auth_result.get('authenticated', False)
                    confidence = auth_result.get('confidence', 0.0)
                    self.record_auth_attempt(from_number, auth_success)
                    
                    # Lấy thông tin khách hàng để hiển thị
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute('''
                        SELECT name, phone_number FROM customers WHERE id = ?
                    ''', (customer_id,))
                    customer_info = cursor.fetchone()
                    conn.close()
                    
                    # LOG KẾT QUẢ XÁC THỰC CHO BÁO CÁO
                    self.log_authentication_result(
                        call_sid=call_sid,
                        customer_id=customer_id,
                        success=auth_success,
                        confidence=confidence,
                        phone_number=customer_info[1] if customer_info else '',
                        customer_name=customer_info[0] if customer_info else ''
                    )
                    
                    # TỰ ĐỘNG LƯU VÀO FILE EXCEL NGAY LẬP TỨC
                    try:
                        self.auto_save_to_excel()
                        logger.info(f"Auto-saved authentication result to Excel for call {call_sid}")
                    except Exception as excel_error:
                        logger.error(f"Error auto-saving to Excel: {excel_error}")
                    
                    if auth_result.get('authenticated', False):
                        
                        if customer_info:
                            customer_name, customer_phone = customer_info
                            response.say(
                                f"Bạn đã xác thực thành công với tài khoản tên '{customer_name}' với số điện thoại '{customer_phone}'! "
                                f"Độ tin cậy xác thực: {confidence:.1%}. "
                                "Chào mừng bạn trở lại. Bạn có thể sử dụng các dịch vụ bảo hiểm của chúng tôi.",
                                voice='Google.vi-VN-Wavenet-A',
                                language='vi-VN'
                            )
                        else:
                            response.say(
                                f"Xác thực giọng nói thành công với độ tin cậy {confidence:.1%}! "
                                "Chào mừng bạn trở lại. Bạn có thể sử dụng các dịch vụ bảo hiểm của chúng tôi.",
                                voice='Google.vi-VN-Wavenet-A',
                                language='vi-VN'
                            )
                        
                        # Menu dịch vụ chỉ khi xác thực thành công
                        gather = response.gather(
                            num_digits=1,
                            timeout=10,
                            action='/webhook/service',
                            method='POST'
                        )
                        
                        gather.say(
                            "Chọn tác vụ: "
                            "Bấm phím 1 để cập nhật thông tin tài khoản, "
                            "Bấm phím 2 để gửi yêu cầu bồi thường, "
                            "Bấm phím 3 để thanh toán hóa đơn, "
                            "Phím 0 để kết thúc.",
                            voice='Google.vi-VN-Wavenet-A',
                            language='vi-VN'
                        )
                    else:
                        # XÁC THỰC THẤT BẠI - CHẶN TRUY CẬP
                        confidence = auth_result.get('confidence', 0.0)
                        message = auth_result.get('message', 'Authentication failed')
                        
                        logger.warning(f"Authentication FAILED for customer {customer_id}: {message}, confidence: {confidence:.3f}")
                        
                        # KIỂM TRA SỐ LẦN THẤT BẠI
                        failed_attempts = len(self.auth_attempts.get(from_number, []))
                        remaining_attempts = self.max_auth_attempts - failed_attempts
                        
                        if remaining_attempts <= 0:
                            response.say(
                                "Bạn đã vượt quá số lần thử xác thực cho phép. "
                                "Tài khoản của bạn đã bị tạm khóa trong 1 giờ.",
                                voice='Google.vi-VN-Wavenet-A',
                                language='vi-VN'
                            )
                        else:
                            response.say(
                                f"Xác thực giọng nói thất bại. Độ tin cậy chỉ {confidence:.1%}. "
                                f"Bạn còn {remaining_attempts} lần thử. "
                                "Vui lòng thử lại hoặc liên hệ nhân viên hỗ trợ.",
                                voice='Google.vi-VN-Wavenet-A',
                                language='vi-VN'
                            )
                        
                        # Ghi log bảo mật
                        logger.warning(f"SECURITY ALERT: Failed authentication attempt for customer {customer_id} from {from_number}, attempts: {failed_attempts}")
                        
                        response.hangup()
                        return str(response)
                        
                else:
                    raise Exception(f"Failed to download recording: {recording_response.status_code}")
                    
            except Exception as e:
                logger.error(f"Voice authentication error: {e}")
                response.say(
                    "Có lỗi trong quá trình xác thực giọng nói. "
                    "Vui lòng thử lại hoặc liên hệ nhân viên hỗ trợ.",
                    voice='Google.vi-VN-Wavenet-A',
                    language='vi-VN'
                )
                
                # Lấy thông tin khách hàng cho log lỗi
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute('''
                        SELECT name, phone_number FROM customers WHERE id = ?
                    ''', (customer_id,))
                    customer_info = cursor.fetchone()
                    conn.close()
                except:
                    customer_info = None
                
                # Ghi log lỗi xác thực
                self.log_authentication_result(
                    call_sid=call_sid,
                    customer_id=customer_id,
                    success=False,
                    confidence=0.0,
                    phone_number=customer_info[1] if customer_info else session.get('from_number', ''),
                    customer_name=customer_info[0] if customer_info else ''
                )
                

                # TỰ ĐỘNG LƯU VÀO FILE EXCEL NGAY LẬP TỨC
                try:
                    self.auto_save_to_excel()
                    logger.info(f"Auto-saved authentication error to Excel for call {call_sid}")
                except Exception as excel_error:
                    logger.error(f"Error auto-saving to Excel: {excel_error}")
                
                response.redirect('/webhook/voice')
                return str(response)
            
        except Exception as e:
            logger.error(f"Authentication completion error: {e}")
            response.say("Có lỗi xảy ra trong quá trình xác thực. Vui lòng thử lại.", voice='Google.vi-VN-Wavenet-A', language='vi-VN')
            response.redirect('/webhook/voice')
        
        return str(response)
    
    def generate_request_code(self):
        """Tạo mã yêu cầu duy nhất"""
        import random
        import string
        
        # Tạo mã theo format: BH-YYYY-NNNNNN
        current_year = datetime.now().year
        random_number = ''.join(random.choices(string.digits, k=6))
        
        return f"BH-{current_year}-{random_number}"
    
    def send_service_sms(self, session, service_type, request_code):
        """Gửi SMS cho các dịch vụ"""
        logger.info(f"=== SEND SERVICE SMS DEBUG ===")
        logger.info(f"Service type: {service_type}")
        logger.info(f"Request code: {request_code}")
        logger.info(f"Session: {session}")
        
        try:
            from twilio_sms import send_twilio_sms
            
            # Lấy số điện thoại khách hàng
            customer_id = session.get('customer_id')
            logger.info(f"Customer ID from session: {customer_id}")
            
            if not customer_id:
                logger.error("No customer_id in session for SMS")
                logger.error(f"Session keys: {list(session.keys())}")
                return
            
            # Lấy thông tin khách hàng từ database
            logger.info(f"Querying database for customer ID: {customer_id}")
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT name, phone_number FROM customers WHERE id = ?
            ''', (customer_id,))
            
            result = cursor.fetchone()
            logger.info(f"Database query result: {result}")
            
            if not result:
                logger.error(f"Customer {customer_id} not found in database")
                conn.close()
                return
            
            customer_name, phone_number = result
            logger.info(f"Customer details: Name={customer_name}, Phone={phone_number}")
            conn.close()
            
            # Chuẩn hóa số điện thoại
            if phone_number.startswith('0'):
                sms_phone = '+84' + phone_number[1:]
            elif not phone_number.startswith('+'):
                sms_phone = '+84' + phone_number
            else:
                sms_phone = phone_number
            
            # Tạo nội dung SMS xác minh
            sms_content = f"Mã xác minh {request_code} dành cho bạn. Vui lòng không chia sẻ mã này."
            
            # Gửi SMS
            logger.info(f"Sending SMS to: {sms_phone}")
            logger.info(f"SMS content length: {len(sms_content)} characters")
            
            sms_result = send_twilio_sms(sms_phone, sms_content)
            logger.info(f"SMS API result: {sms_result}")
            
            if 'error' not in sms_result:
                logger.info(f"SMS {service_type} sent successfully to {sms_phone} with code {request_code}")
            else:
                logger.error(f"SMS sending failed: {sms_result.get('error')}")
                
        except Exception as e:
            logger.error(f"Error sending service SMS: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
    
    def handle_incoming_sms(self):
        """Xử lý SMS đến"""
        from_number = request.form.get('From')
        to_number = request.form.get('To')
        body = request.form.get('Body', '')
        sms_sid = request.form.get('MessageSid')
        
        logger.info(f"Incoming SMS from {from_number} to {to_number}: '{body}'")
        
        # Auto-reply SMS
        response = MessagingResponse()
        response.message("Cam on ban da lien he voi Bao hiem TL. Chung toi se lien he lai som!")
        
        return str(response)
    
    def handle_sms_status_callback(self):
        """Xử lý SMS status callback"""
        sms_sid = request.form.get('MessageSid')
        sms_status = request.form.get('MessageStatus')
        to_number = request.form.get('To')
        error_code = request.form.get('ErrorCode')
        error_message = request.form.get('ErrorMessage')
        
        logger.info(f"SMS {sms_sid} to {to_number}: {sms_status}")
        
        if error_code:
            logger.error(f"SMS Error {error_code}: {error_message}")
        
        return jsonify({'status': 'ok'})

    def check_rate_limit(self, phone_number):
        """Kiểm tra rate limiting cho số điện thoại"""
        current_time = time.time()
        
        # Cleanup old attempts
        if phone_number in self.auth_attempts:
            self.auth_attempts[phone_number] = [
                attempt_time for attempt_time in self.auth_attempts[phone_number]
                if current_time - attempt_time < self.block_duration
            ]
        
        # Kiểm tra số lần thử
        if phone_number in self.auth_attempts and len(self.auth_attempts[phone_number]) >= self.max_auth_attempts:
            logger.warning(f"Rate limit exceeded for {phone_number}")
            return False
        
        return True
    
    def record_auth_attempt(self, phone_number, success=False):
        """Ghi lại lần thử xác thực"""
        current_time = time.time()
        
        if phone_number not in self.auth_attempts:
            self.auth_attempts[phone_number] = []
        
        # Chỉ ghi lại nếu thất bại
        if not success:
            self.auth_attempts[phone_number].append(current_time)
            logger.info(f"Failed auth attempt recorded for {phone_number}")
        
        # Cleanup old attempts
        self.auth_attempts[phone_number] = [
            attempt_time for attempt_time in self.auth_attempts[phone_number]
            if current_time - attempt_time < self.block_duration
        ]
    
    def log_call_activity(self, call_sid, activity_type, details=None, customer_info=None):
        """Ghi log hoạt động cuộc gọi cho báo cáo Excel"""
        try:
            activity = {
                'timestamp': datetime.now(),
                'call_sid': call_sid,
                'activity_type': activity_type,
                'details': details or {},
                'customer_info': customer_info or {}
            }
            
            self.call_activities.append(activity)
            logger.info(f"Call activity logged: {activity_type} for {call_sid}")
            
        except Exception as e:
            logger.error(f"Error logging call activity: {e}")
    
    def log_authentication_result(self, call_sid, customer_id, success, confidence, phone_number, customer_name):
        """Ghi log kết quả xác thực"""
        try:
            # Lấy thông tin từ database nếu chưa có
            if not customer_name or not phone_number:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT name, phone_number FROM customers WHERE id = ?
                ''', (customer_id,))
                result = cursor.fetchone()
                conn.close()
                
                if result:
                    customer_name, phone_number = result
            
            activity = {
                'timestamp': datetime.now(),
                'call_sid': call_sid,
                'activity_type': 'authentication_result',
                'authentication_status': 'Thành công' if success else 'Thất bại',
                'confidence_score': confidence,
                'phone_number': phone_number,
                'customer_name': customer_name,
                'customer_id': customer_id
            }
            
            self.call_activities.append(activity)
            logger.info(f"Authentication result logged: {activity}")
            
        except Exception as e:
            logger.error(f"Error logging authentication result: {e}")
    
    def log_service_request(self, call_sid, customer_id, service_type, request_code, phone_number, customer_name):
        """Ghi log yêu cầu dịch vụ"""
        try:
            service_names = {
                'update_account': 'Cập nhật thông tin tài khoản',
                'compensation': 'Gửi yêu cầu bồi thường',
                'payment': 'Thanh toán hóa đơn'
            }
            
            activity = {
                'timestamp': datetime.now(),
                'call_sid': call_sid,
                'activity_type': 'service_request',
                'service_type': service_names.get(service_type, service_type),
                'request_code': request_code,
                'phone_number': phone_number,
                'customer_name': customer_name,
                'customer_id': customer_id
            }
            
            self.call_activities.append(activity)
            logger.info(f"Service request logged: {activity}")
            
        except Exception as e:
            logger.error(f"Error logging service request: {e}")
    
    def export_call_report_excel(self):
        """Xuất báo cáo cuộc gọi ra file Excel"""
        try:
            # Tạo DataFrame từ call activities
            if not self.call_activities:
                return jsonify({
                    'error': 'Không có dữ liệu cuộc gọi để xuất',
                    'message': 'Chưa có hoạt động cuộc gọi nào được ghi nhận'
                }), 404
            
            # Chuẩn bị dữ liệu cho Excel
            excel_data = []
            
            for activity in self.call_activities:
                row = {
                    'Thời gian': activity['timestamp'].strftime('%H:%M:%S'),
                    'Ngày tháng': activity['timestamp'].strftime('%d/%m/%Y'),
                    'Call SID': activity['call_sid'],
                    'Loại hoạt động': activity['activity_type']
                }
                
                # Thêm thông tin xác thực
                if activity['activity_type'] == 'authentication_result':
                    row.update({
                        'Trạng thái xác thực': activity.get('authentication_status', ''),
                        'Độ tin cậy': f"{activity.get('confidence_score', 0):.1%}",
                        'Số điện thoại': activity.get('phone_number', ''),
                        'Họ tên': activity.get('customer_name', ''),
                        'Yêu cầu tác vụ': ''
                    })
                
                # Thêm thông tin dịch vụ
                elif activity['activity_type'] == 'service_request':
                    row.update({
                        'Trạng thái xác thực': 'Thành công',  # Đã xác thực mới được chọn dịch vụ
                        'Độ tin cậy': '',
                        'Số điện thoại': activity.get('phone_number', ''),
                        'Họ tên': activity.get('customer_name', ''),
                        'Yêu cầu tác vụ': activity.get('service_type', ''),
                        'Mã yêu cầu': activity.get('request_code', '')
                    })
                
                else:
                    row.update({
                        'Trạng thái xác thực': '',
                        'Độ tin cậy': '',
                        'Số điện thoại': '',
                        'Họ tên': '',
                        'Yêu cầu tác vụ': ''
                    })
                
                excel_data.append(row)
            
            # Tạo DataFrame
            df = pd.DataFrame(excel_data)
            
            # Tạo thư mục reports nếu chưa có
            reports_dir = os.path.join(os.getcwd(), "excel_reports")
            os.makedirs(reports_dir, exist_ok=True)
            
            # Tạo tên file với thông tin khách hàng thực tế
            customer_phone = ""
            customer_name = ""
            
            # Tìm thông tin khách hàng từ hoạt động gần nhất
            for activity in reversed(self.call_activities):
                if activity.get('phone_number'):
                    customer_phone = activity.get('phone_number', '').replace('+84', '').replace('84', '')
                    customer_name = activity.get('customer_name', '').replace(' ', '_')
                    break
            
            # Tạo tên file theo format: call_report_YYYYMMDD_số điện thoại_tên người dùng.xlsx
            if customer_phone and customer_name:
                filename = f"call_report_{datetime.now().strftime('%Y%m%d')}_{customer_phone}_{customer_name}.xlsx"
            else:
                # Fallback nếu không có thông tin khách hàng
                filename = f"call_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            
            filepath = os.path.join(reports_dir, filename)
            
            # Tạo workbook và worksheet
            workbook = openpyxl.Workbook()
            worksheet = workbook.active
            worksheet.title = "Báo cáo cuộc gọi"
            
            # Thêm tiêu đề
            worksheet['A1'] = "BÁO CÁO HOẠT ĐỘNG TỔNG ĐÀI BẢO HIỂM TL"
            worksheet.merge_cells('A1:J1')
            
            # Định dạng tiêu đề
            title_font = Font(name='Arial', size=16, bold=True, color='FFFFFF')
            title_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
            title_alignment = Alignment(horizontal='center', vertical='center')
            
            worksheet['A1'].font = title_font
            worksheet['A1'].fill = title_fill
            worksheet['A1'].alignment = title_alignment
            
            # Thêm thông tin thời gian xuất báo cáo
            worksheet['A2'] = f"Thời gian xuất báo cáo: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
            worksheet.merge_cells('A2:J2')
            
            # Thêm headers
            headers = [
                'Thời gian', 'Ngày tháng', 'Call SID', 'Loại hoạt động',
                'Trạng thái xác thực', 'Độ tin cậy', 'Số điện thoại', 
                'Họ tên', 'Yêu cầu tác vụ', 'Mã yêu cầu'
            ]
            
            for col, header in enumerate(headers, 1):
                cell = worksheet.cell(row=4, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
                cell.alignment = Alignment(horizontal='center', vertical='center')
            
            # Thêm dữ liệu
            for row_idx, row_data in enumerate(dataframe_to_rows(df, index=False, header=False), 5):
                for col_idx, value in enumerate(row_data, 1):
                    cell = worksheet.cell(row=row_idx, column=col_idx, value=value)
                    
                    # Định dạng cho trạng thái xác thực
                    if col_idx == 5:  # Cột trạng thái xác thực
                        if value == 'Thành công':
                            cell.fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
                        elif value == 'Thất bại':
                            cell.fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
                    
                    # Định dạng cho yêu cầu tác vụ
                    if col_idx == 9 and value:  # Cột yêu cầu tác vụ
                        cell.fill = PatternFill(start_color='FFE699', end_color='FFE699', fill_type='solid')
            
            # Tự động điều chỉnh độ rộng cột - sử dụng cách an toàn hơn
            for col_num in range(1, len(headers) + 1):
                max_length = 0
                column_letter = get_column_letter(col_num)
                
                # Kiểm tra từng cell trong cột
                for row_num in range(4, worksheet.max_row + 1):
                    try:
                        cell = worksheet.cell(row=row_num, column=col_num)
                        if cell.value and len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width
            
            # Thêm border cho toàn bộ bảng
            thin_border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
            
            for row in worksheet.iter_rows(min_row=4, max_row=worksheet.max_row, min_col=1, max_col=len(headers)):
                for cell in row:
                    cell.border = thin_border
            
            # Lưu file
            workbook.save(filepath)
            
            logger.info(f"Excel report exported: {filepath}")
            
            return jsonify({
                'success': True,
                'message': 'Báo cáo Excel đã được xuất thành công',
                'filename': filename,
                'filepath': filepath,
                'total_records': len(excel_data),
                'download_url': f'/download/{filename}'
            })
            
        except Exception as e:
            logger.error(f"Error exporting Excel report: {e}")
            return jsonify({
                'error': 'Lỗi xuất báo cáo Excel',
                'message': str(e)
            }), 500
    
    def get_call_statistics(self):
        """Lấy thống kê cuộc gọi"""
        try:
            if not self.call_activities:
                return jsonify({
                    'message': 'Chưa có dữ liệu cuộc gọi',
                    'statistics': {
                        'total_calls': 0,
                        'successful_authentications': 0,
                        'failed_authentications': 0,
                        'service_requests': 0
                    }
                })
            
            # Tính toán thống kê
            total_calls = len(set(activity['call_sid'] for activity in self.call_activities))
            successful_auths = len([a for a in self.call_activities 
                                  if a['activity_type'] == 'authentication_result' 
                                  and a.get('authentication_status') == 'Thành công'])
            failed_auths = len([a for a in self.call_activities 
                              if a['activity_type'] == 'authentication_result' 
                              and a.get('authentication_status') == 'Thất bại'])
            service_requests = len([a for a in self.call_activities 
                                  if a['activity_type'] == 'service_request'])
            
            return jsonify({
                'statistics': {
                    'total_calls': total_calls,
                    'successful_authentications': successful_auths,
                    'failed_authentications': failed_auths,
                    'service_requests': service_requests,
                    'success_rate': f"{(successful_auths / (successful_auths + failed_auths) * 100):.1f}%" if (successful_auths + failed_auths) > 0 else "0%"
                },
                'last_updated': datetime.now().isoformat()
            })
            
        except Exception as e:
            logger.error(f"Error getting call statistics: {e}")
            return jsonify({'error': str(e)}), 500
    
    def auto_save_to_excel(self):
        """Tự động lưu dữ liệu vào file Excel"""
        try:
            if not self.call_activities:
                logger.info("No call activities to save to Excel")
                return
            
            # Tạo thư mục excel_reports nếu chưa có
            reports_dir = os.path.join(os.getcwd(), "excel_reports")
            os.makedirs(reports_dir, exist_ok=True)
            
            # Tạo tên file với thông tin khách hàng thực tế
            customer_phone = ""
            customer_name = ""
            
            # Tìm thông tin khách hàng từ hoạt động gần nhất
            for activity in reversed(self.call_activities):
                if activity.get('phone_number'):
                    customer_phone = activity.get('phone_number', '').replace('+84', '').replace('84', '')
                    customer_name = activity.get('customer_name', '').replace(' ', '_')
                    break
            
            # Tạo tên file theo format: call_report_YYYYMMDD_số điện thoại_tên người dùng.xlsx
            if customer_phone and customer_name:
                filename = f"call_report_{datetime.now().strftime('%Y%m%d')}_{customer_phone}_{customer_name}.xlsx"
            else:
                # Fallback nếu không có thông tin khách hàng
                filename = f"call_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
            
            filepath = os.path.join(reports_dir, filename)
            
            # Chuẩn bị dữ liệu cho Excel
            excel_data = []
            
            for activity in self.call_activities:
                row = {
                    'Thời gian': activity['timestamp'].strftime('%H:%M:%S'),
                    'Ngày tháng': activity['timestamp'].strftime('%d/%m/%Y'),
                    'Call SID': activity['call_sid'],
                    'Loại hoạt động': activity['activity_type']
                }
                
                # Thêm thông tin xác thực
                if activity['activity_type'] == 'authentication_result':
                    row.update({
                        'Trạng thái xác thực': activity.get('authentication_status', ''),
                        'Độ tin cậy': f"{activity.get('confidence_score', 0):.1%}",
                        'Số điện thoại': activity.get('phone_number', ''),
                        'Họ tên': activity.get('customer_name', ''),
                        'Yêu cầu tác vụ': '',
                        'Mã yêu cầu': ''
                    })
                
                # Thêm thông tin dịch vụ
                elif activity['activity_type'] == 'service_request':
                    row.update({
                        'Trạng thái xác thực': 'Thành công',  # Đã xác thực mới được chọn dịch vụ
                        'Độ tin cậy': '',
                        'Số điện thoại': activity.get('phone_number', ''),
                        'Họ tên': activity.get('customer_name', ''),
                        'Yêu cầu tác vụ': activity.get('service_type', ''),
                        'Mã yêu cầu': activity.get('request_code', '')
                    })
                
                else:
                    row.update({
                        'Trạng thái xác thực': '',
                        'Độ tin cậy': '',
                        'Số điện thoại': '',
                        'Họ tên': '',
                        'Yêu cầu tác vụ': '',
                        'Mã yêu cầu': ''
                    })
                
                excel_data.append(row)
            
            # Tạo DataFrame
            df = pd.DataFrame(excel_data)
            
            # Tạo workbook và worksheet
            workbook = openpyxl.Workbook()
            worksheet = workbook.active
            worksheet.title = "Báo cáo cuộc gọi"
            
            # Thêm tiêu đề
            worksheet['A1'] = "BÁO CÁO HOẠT ĐỘNG TỔNG ĐÀI BẢO HIỂM TL (AUTO-SAVE)"
            worksheet.merge_cells('A1:J1')
            
            # Định dạng tiêu đề
            title_font = Font(name='Arial', size=16, bold=True, color='FFFFFF')
            title_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
            title_alignment = Alignment(horizontal='center', vertical='center')
            
            worksheet['A1'].font = title_font
            worksheet['A1'].fill = title_fill
            worksheet['A1'].alignment = title_alignment
            
            # Thêm thông tin thời gian xuất báo cáo
            worksheet['A2'] = f"Thời gian xuất báo cáo: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')} (AUTO-SAVE)"
            worksheet.merge_cells('A2:J2')
            
            # Thêm headers
            headers = [
                'Thời gian', 'Ngày tháng', 'Call SID', 'Loại hoạt động',
                'Trạng thái xác thực', 'Độ tin cậy', 'Số điện thoại', 
                'Họ tên', 'Yêu cầu tác vụ', 'Mã yêu cầu'
            ]
            
            for col, header in enumerate(headers, 1):
                cell = worksheet.cell(row=4, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
                cell.alignment = Alignment(horizontal='center', vertical='center')
            
            # Thêm dữ liệu
            for row_idx, row_data in enumerate(dataframe_to_rows(df, index=False, header=False), 5):
                for col_idx, value in enumerate(row_data, 1):
                    cell = worksheet.cell(row=row_idx, column=col_idx, value=value)
                    
                    # Định dạng cho trạng thái xác thực
                    if col_idx == 5:  # Cột trạng thái xác thực
                        if value == 'Thành công':
                            cell.fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
                        elif value == 'Thất bại':
                            cell.fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
                    
                    # Định dạng cho yêu cầu tác vụ
                    if col_idx == 9 and value:  # Cột yêu cầu tác vụ
                        cell.fill = PatternFill(start_color='FFE699', end_color='FFE699', fill_type='solid')
            
            # Đặt độ rộng cột cố định để tránh lỗi merged cells
            column_widths = [12, 12, 35, 20, 18, 12, 15, 20, 25, 15]
            for col_num, width in enumerate(column_widths, 1):
                column_letter = get_column_letter(col_num)
                worksheet.column_dimensions[column_letter].width = width
            
            # Thêm border cho toàn bộ bảng
            thin_border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
            
            for row in worksheet.iter_rows(min_row=4, max_row=worksheet.max_row, min_col=1, max_col=len(headers)):
                for cell in row:
                    cell.border = thin_border
            
            # Lưu file
            workbook.save(filepath)
            
            logger.info(f"Auto-saved Excel report: {filepath} with {len(excel_data)} records")
            
            return filepath
            
        except Exception as e:
            logger.error(f"Error in auto_save_to_excel: {e}")
            raise

def setup_twilio_webhook():
    """Thiết lập webhook cho Twilio"""
    print("THIẾT LẬP TWILIO WEBHOOK")
    print("=" * 50)
    
    account_sid = os.getenv('TWILIO_ACCOUNT_SID')
    auth_token = os.getenv('TWILIO_AUTH_TOKEN')
    phone_number = os.getenv('TWILIO_PHONE_NUMBER')
    
    if not all([account_sid, auth_token, phone_number]):
        print("❌ Thiếu thông tin Twilio credentials!")
        print("Vui lòng thiết lập:")
        print("export TWILIO_ACCOUNT_SID='your_account_sid'")
        print("export TWILIO_AUTH_TOKEN='your_auth_token'")
        print("export TWILIO_PHONE_NUMBER='your_phone_number'")
        return False
    
    try:
        client = Client(account_sid, auth_token)
        
        # Lấy thông tin số điện thoại
        incoming_phone_number = client.incoming_phone_numbers.list(
            phone_number=phone_number
        )[0]
        
        # Cập nhật webhook URL
        webhook_url = input("Nhập webhook URL (ví dụ: https://yourdomain.com/webhook/voice): ")
        
        incoming_phone_number.update(
            voice_url=webhook_url,
            voice_method='POST',
            status_callback=webhook_url.replace('/voice', '/status'),
            status_callback_method='POST'
        )
        
        print(f"✅ Webhook đã được thiết lập thành công!")
        print(f"📞 Số điện thoại: {phone_number}")
        print(f"🌐 Webhook URL: {webhook_url}")
        
        return True
        
    except Exception as e:
        print(f"❌ Lỗi thiết lập webhook: {e}")
        return False

def main():
    """Hàm main"""
    print("REAL VOICE CALL CENTER SYSTEM")
    print("=" * 50)
    
    # Kiểm tra môi trường
    if not all([
        os.getenv('TWILIO_ACCOUNT_SID'),
        os.getenv('TWILIO_AUTH_TOKEN'),
        os.getenv('TWILIO_PHONE_NUMBER')
    ]):
        print("❌ Thiếu Twilio credentials!")
        print("\nVui lòng thiết lập:")
        print("export TWILIO_ACCOUNT_SID='your_account_sid'")
        print("export TWILIO_AUTH_TOKEN='your_auth_token'")
        print("export TWILIO_PHONE_NUMBER='your_phone_number'")
        return
    
    print("🚀 Khởi động hệ thống tổng đài thực tế...")
    
    try:
        # Khởi tạo hệ thống
        call_center = RealVoiceCallCenter()
        
        # Chạy server
        call_center.run(debug=True)
        
    except Exception as e:
        logger.error(f"System startup failed: {e}")
        print(f"❌ Lỗi khởi động: {e}")

if __name__ == "__main__":
    main() 