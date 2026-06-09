
import numpy as np
import librosa
import scipy.signal
import sqlite3
import json
import logging
import os
import pickle
import hashlib
import time
from datetime import datetime
from sklearn.mixture import GaussianMixture
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
import matplotlib.pyplot as plt
import seaborn as sns

# Cấu hình logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class VoiceBiometricsEngine:
    """
    Engine xử lý Voice Biometrics với các thuật toán tiên tiến
    Tích hợp nghiên cứu lý thuyết và ứng dụng thực tế
    """
    
    def __init__(self, config_path="voice_biometrics_config.json"):
        """Khởi tạo Voice Biometrics Engine"""
        self.config = self.load_config(config_path)
        self.db_path = "voice_biometrics.db"
        self.models_dir = "voice_models"
        self.features_dir = "voice_features"
        
        # Tạo thư mục cần thiết
        os.makedirs(self.models_dir, exist_ok=True)
        os.makedirs(self.features_dir, exist_ok=True)
        
        # Khởi tạo database
        self.init_database()
        
        # Khởi tạo scaler và PCA
        self.scaler = StandardScaler()
        self.pca = PCA(n_components=0.95)  # Giữ lại 95% variance
        
        # Thống kê đánh giá
        self.evaluation_stats = {
            'total_enrollments': 0,
            'total_authentications': 0,
            'successful_authentications': 0,
            'failed_authentications': 0,
            'false_acceptances': 0,
            'false_rejections': 0,
            'processing_times': []
        }
        
        logger.info("Voice Biometrics Engine initialized successfully")
    
    def load_config(self, config_path):
        """Load cấu hình từ file JSON"""
        default_config = {
            "audio": {
                "sample_rate": 16000,
                "frame_size": 1024,
                "hop_length": 512,
                "n_mfcc": 13,
                "n_fft": 2048,
                "window": "hamming",
                "pre_emphasis": 0.97
            },
            "features": {
                "include_delta": True,
                "include_delta_delta": True,
                "include_spectral": True,
                "include_prosodic": True
            },
            "authentication": {
                "threshold_cosine": 0.75,
                "threshold_gmm": -50.0,
                "max_attempts": 3,
                "min_enrollment_samples": 3,
                "liveness_threshold": 0.8
            },
            "security": {
                "enable_liveness_detection": True,
                "enable_anti_spoofing": True,
                "challenge_response": True,
                "encryption_key": "your_encryption_key_here"
            }
        }
        
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
            # Merge với default config
            for key in default_config:
                if key not in config:
                    config[key] = default_config[key]
            return config
        except FileNotFoundError:
            logger.warning(f"Config file {config_path} not found. Using default config.")
            return default_config
    
    def init_database(self):
        """Khởi tạo database cho Voice Biometrics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Bảng voice templates
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS voice_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                template_type TEXT NOT NULL,
                features_hash TEXT NOT NULL,
                features_path TEXT NOT NULL,
                model_path TEXT,
                quality_score REAL,
                enrollment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used TIMESTAMP,
                use_count INTEGER DEFAULT 0
            )
        ''')
        
        # Bảng authentication logs
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS auth_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                auth_type TEXT NOT NULL,
                result TEXT NOT NULL,
                confidence_score REAL,
                processing_time REAL,
                features_hash TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                user_agent TEXT
            )
        ''')
        
        # Bảng performance metrics
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_type TEXT NOT NULL,
                metric_value REAL NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                additional_data TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("Voice Biometrics database initialized")
    
    def extract_mfcc_features(self, audio_data, sr=None):
        """
        Trích xuất đặc trưng MFCC tiên tiến
        Tích hợp nghiên cứu lý thuyết về xử lý tín hiệu âm thanh
        """
        if sr is None:
            sr = self.config['audio']['sample_rate']
        
        # Pre-emphasis filter
        pre_emphasis = self.config['audio']['pre_emphasis']
        emphasized_signal = np.append(audio_data[0], 
                                     audio_data[1:] - pre_emphasis * audio_data[:-1])
        
        # Extract MFCC
        mfcc = librosa.feature.mfcc(
            y=emphasized_signal,
            sr=sr,
            n_mfcc=self.config['audio']['n_mfcc'],
            n_fft=self.config['audio']['n_fft'],
            hop_length=self.config['audio']['hop_length'],
            window=self.config['audio']['window']
        )
        
        features = [mfcc]
        
        # Delta features (velocity)
        if self.config['features']['include_delta']:
            delta = librosa.feature.delta(mfcc)
            features.append(delta)
        
        # Delta-Delta features (acceleration)
        if self.config['features']['include_delta_delta']:
            delta2 = librosa.feature.delta(mfcc, order=2)
            features.append(delta2)
        
        # Combine all features
        combined_features = np.vstack(features)
        
        return combined_features
    
    def extract_spectral_features(self, audio_data, sr=None):
        """
        Trích xuất đặc trưng phổ tần
        Nghiên cứu các đặc trưng tần số độc đáo của giọng nói
        """
        if sr is None:
            sr = self.config['audio']['sample_rate']
        
        features = {}
        
        # Spectral Centroid
        spectral_centroids = librosa.feature.spectral_centroid(y=audio_data, sr=sr)
        features['spectral_centroid'] = np.mean(spectral_centroids)
        
        # Spectral Rolloff
        spectral_rolloff = librosa.feature.spectral_rolloff(y=audio_data, sr=sr)
        features['spectral_rolloff'] = np.mean(spectral_rolloff)
        
        # Zero Crossing Rate
        zcr = librosa.feature.zero_crossing_rate(audio_data)
        features['zero_crossing_rate'] = np.mean(zcr)
        
        # Chroma features
        chroma = librosa.feature.chroma_stft(y=audio_data, sr=sr)
        features['chroma'] = np.mean(chroma, axis=1)
        
        # Mel-frequency spectral coefficients
        mel_spectrogram = librosa.feature.melspectrogram(y=audio_data, sr=sr)
        features['mel_spectrogram'] = np.mean(mel_spectrogram, axis=1)
        
        # Tonnetz (harmonic network)
        tonnetz = librosa.feature.tonnetz(y=audio_data, sr=sr)
        features['tonnetz'] = np.mean(tonnetz, axis=1)
        
        return features
    
    def extract_prosodic_features(self, audio_data, sr=None):
        """
        Trích xuất đặc trưng prosodic (nhấn âm, ngữ điệu)
        Nghiên cứu đặc trưng hành vi trong giọng nói
        """
        if sr is None:
            sr = self.config['audio']['sample_rate']
        
        features = {}
        
        # Fundamental frequency (F0)
        f0, voiced_flag, voiced_probs = librosa.pyin(
            audio_data, 
            fmin=librosa.note_to_hz('C2'), 
            fmax=librosa.note_to_hz('C7'),
            sr=sr
        )
        
        # F0 statistics
        f0_clean = f0[~np.isnan(f0)]
        if len(f0_clean) > 0:
            features['f0_mean'] = np.mean(f0_clean)
            features['f0_std'] = np.std(f0_clean)
            features['f0_min'] = np.min(f0_clean)
            features['f0_max'] = np.max(f0_clean)
            features['f0_range'] = np.max(f0_clean) - np.min(f0_clean)
        else:
            features.update({
                'f0_mean': 0, 'f0_std': 0, 'f0_min': 0, 
                'f0_max': 0, 'f0_range': 0
            })
        
        # Voice activity detection
        features['voiced_ratio'] = np.mean(voiced_flag)
        
        # Energy features
        energy = librosa.feature.rms(y=audio_data)
        features['energy_mean'] = np.mean(energy)
        features['energy_std'] = np.std(energy)
        
        # Tempo estimation
        tempo, beats = librosa.beat.beat_track(y=audio_data, sr=sr)
        features['tempo'] = tempo
        
        return features
    
    def extract_comprehensive_features(self, audio_file_path):
        """
        Trích xuất toàn bộ đặc trưng từ file âm thanh
        Tích hợp tất cả các phương pháp nghiên cứu
        """
        start_time = time.time()
        
        # Load audio file
        audio_data, sr = librosa.load(audio_file_path, sr=self.config['audio']['sample_rate'])
        
        # Noise reduction (simple)
        audio_data = self.reduce_noise(audio_data)
        
        # Extract different types of features
        features = {}
        
        # MFCC features
        mfcc_features = self.extract_mfcc_features(audio_data, sr)
        features['mfcc'] = np.mean(mfcc_features, axis=1)
        features['mfcc_std'] = np.std(mfcc_features, axis=1)
        
        # Spectral features
        if self.config['features']['include_spectral']:
            spectral_features = self.extract_spectral_features(audio_data, sr)
            features.update(spectral_features)
        
        # Prosodic features
        if self.config['features']['include_prosodic']:
            prosodic_features = self.extract_prosodic_features(audio_data, sr)
            features.update(prosodic_features)
        
        # Flatten all features into a single vector
        feature_vector = self.flatten_features(features)
        
        processing_time = time.time() - start_time
        self.evaluation_stats['processing_times'].append(processing_time)
        
        logger.info(f"Feature extraction completed in {processing_time:.3f}s")
        
        return feature_vector, features
    
    def flatten_features(self, features_dict):
        """Chuyển đổi dictionary features thành vector"""
        flattened = []
        
        for key, value in features_dict.items():
            if isinstance(value, np.ndarray):
                flattened.extend(value.flatten())
            elif isinstance(value, (int, float)):
                flattened.append(value)
            elif isinstance(value, list):
                flattened.extend(value)
        
        return np.array(flattened)
    
    def reduce_noise(self, audio_data):
        """Giảm nhiễu âm thanh đơn giản"""
        # Spectral subtraction method
        # Đây là phương pháp đơn giản, có thể cải thiện với advanced methods
        
        # Apply median filter
        filtered = scipy.signal.medfilt(audio_data, kernel_size=3)
        
        # Apply low-pass filter
        nyquist = 0.5 * self.config['audio']['sample_rate']
        low = 3400 / nyquist  # Telephone bandwidth
        b, a = scipy.signal.butter(5, low, btype='low')
        filtered = scipy.signal.filtfilt(b, a, filtered)
        
        return filtered
    
    def train_gmm_model(self, features_list, n_components=16):
        """
        Training Gaussian Mixture Model cho một người dùng
        Nghiên cứu về mô hình xác suất trong Voice Biometrics
        """
        # Combine all features
        all_features = np.vstack(features_list)
        
        # Standardize features
        scaled_features = self.scaler.fit_transform(all_features)
        
        # Apply PCA for dimensionality reduction
        reduced_features = self.pca.fit_transform(scaled_features)
        
        # Train GMM
        gmm = GaussianMixture(
            n_components=n_components,
            covariance_type='diag',
            max_iter=100,
            random_state=42
        )
        
        gmm.fit(reduced_features)
        
        return gmm, self.scaler, self.pca
    
    def enroll_user(self, user_id, audio_files):
        """
        Đăng ký người dùng mới với nhiều mẫu giọng nói
        Tích hợp nghiên cứu về enrollment process
        """
        logger.info(f"Enrolling user: {user_id}")
        
        if len(audio_files) < self.config['authentication']['min_enrollment_samples']:
            raise ValueError(f"Need at least {self.config['authentication']['min_enrollment_samples']} samples")
        
        # Extract features from all samples
        features_list = []
        quality_scores = []
        
        for audio_file in audio_files:
            try:
                features, detailed_features = self.extract_comprehensive_features(audio_file)
                quality_score = self.assess_audio_quality(audio_file)
                
                features_list.append(features)
                quality_scores.append(quality_score)
                
                logger.info(f"Processed {audio_file}, quality: {quality_score:.3f}")
                
            except Exception as e:
                logger.error(f"Error processing {audio_file}: {e}")
                continue
        
        if len(features_list) == 0:
            raise ValueError("No valid audio samples found")
        
        # Train GMM model
        gmm_model, scaler, pca = self.train_gmm_model(features_list)
        
        # Save model and features
        model_path = os.path.join(self.models_dir, f"{user_id}_gmm.pkl")
        features_path = os.path.join(self.features_dir, f"{user_id}_features.pkl")
        
        # Save GMM model
        with open(model_path, 'wb') as f:
            pickle.dump({
                'gmm': gmm_model,
                'scaler': scaler,
                'pca': pca,
                'enrollment_date': datetime.now(),
                'quality_scores': quality_scores
            }, f)
        
        # Save features
        with open(features_path, 'wb') as f:
            pickle.dump({
                'features': features_list,
                'mean_features': np.mean(features_list, axis=0),
                'std_features': np.std(features_list, axis=0),
                'quality_scores': quality_scores
            }, f)
        
        # Create features hash for security
        features_hash = hashlib.sha256(
            np.array(features_list).tobytes()
        ).hexdigest()
        
        # Save to database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO voice_templates 
            (user_id, template_type, features_hash, features_path, model_path, quality_score)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, 'GMM', features_hash, features_path, model_path, np.mean(quality_scores)))
        
        conn.commit()
        conn.close()
        
        self.evaluation_stats['total_enrollments'] += 1
        
        logger.info(f"User {user_id} enrolled successfully with {len(features_list)} samples")
        
        return {
            'user_id': user_id,
            'samples_count': len(features_list),
            'average_quality': np.mean(quality_scores),
            'features_hash': features_hash
        }
    
    def authenticate_user(self, user_id, audio_file, method='hybrid'):
        """
        Xác thực người dùng với nhiều phương pháp
        Tích hợp nghiên cứu về các thuật toán xác thực
        """
        start_time = time.time()
        
        logger.info(f"Authenticating user: {user_id} with method: {method}")
        
        try:
            # Extract features from test audio
            test_features, detailed_features = self.extract_comprehensive_features(audio_file)
            
            # Load enrolled templates
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                SELECT features_path, model_path, quality_score 
                FROM voice_templates 
                WHERE user_id = ? AND template_type = 'GMM'
                ORDER BY enrollment_date DESC LIMIT 1
            ''', (user_id,))
            
            result = cursor.fetchone()
            if not result:
                logger.warning(f"No template found for user: {user_id}")
                return self.create_auth_result(False, 0.0, "No template found")
            
            features_path, model_path, enrollment_quality = result
            
            # Load enrolled features and model
            with open(features_path, 'rb') as f:
                enrolled_data = pickle.load(f)
            
            with open(model_path, 'rb') as f:
                model_data = pickle.load(f)
            
            # Perform authentication based on method
            if method == 'cosine':
                score = self.authenticate_cosine_similarity(test_features, enrolled_data)
                threshold = self.config['authentication']['threshold_cosine']
            elif method == 'gmm':
                score = self.authenticate_gmm(test_features, model_data)
                threshold = self.config['authentication']['threshold_gmm']
            elif method == 'hybrid':
                cosine_score = self.authenticate_cosine_similarity(test_features, enrolled_data)
                gmm_score = self.authenticate_gmm(test_features, model_data)
                
                # Weighted combination
                score = 0.6 * cosine_score + 0.4 * (gmm_score + 100) / 100  # Normalize GMM score
                threshold = 0.7
            else:
                raise ValueError(f"Unknown authentication method: {method}")
            
            # Anti-spoofing check
            if self.config['security']['enable_anti_spoofing']:
                liveness_score = self.detect_liveness(audio_file)
                if liveness_score < self.config['authentication']['liveness_threshold']:
                    logger.warning(f"Liveness detection failed: {liveness_score:.3f}")
                    return self.create_auth_result(False, score, "Liveness check failed")
            
            # Make decision
            is_authenticated = score >= threshold
            
            # Update statistics
            self.evaluation_stats['total_authentications'] += 1
            if is_authenticated:
                self.evaluation_stats['successful_authentications'] += 1
            else:
                self.evaluation_stats['failed_authentications'] += 1
            
            # Log authentication
            processing_time = time.time() - start_time
            self.log_authentication(user_id, method, is_authenticated, score, processing_time)
            
            # Update template usage
            cursor.execute('''
                UPDATE voice_templates 
                SET last_used = CURRENT_TIMESTAMP, use_count = use_count + 1
                WHERE user_id = ? AND template_type = 'GMM'
            ''', (user_id,))
            conn.commit()
            conn.close()
            
            logger.info(f"Authentication completed: {is_authenticated}, score: {score:.3f}, time: {processing_time:.3f}s")
            
            return self.create_auth_result(is_authenticated, score, "Authentication completed", processing_time)
            
        except Exception as e:
            logger.error(f"Authentication error: {e}")
            return self.create_auth_result(False, 0.0, f"Error: {str(e)}")
    
    def authenticate_cosine_similarity(self, test_features, enrolled_data):
        """Xác thực bằng Cosine Similarity"""
        mean_enrolled_features = enrolled_data['mean_features']
        
        # Reshape for cosine similarity
        test_features = test_features.reshape(1, -1)
        mean_enrolled_features = mean_enrolled_features.reshape(1, -1)
        
        # Calculate cosine similarity
        similarity = cosine_similarity(test_features, mean_enrolled_features)[0][0]
        
        return similarity
    
    def authenticate_gmm(self, test_features, model_data):
        """Xác thực bằng Gaussian Mixture Model"""
        gmm = model_data['gmm']
        scaler = model_data['scaler']
        pca = model_data['pca']
        
        # Preprocess test features
        test_features = test_features.reshape(1, -1)
        scaled_features = scaler.transform(test_features)
        reduced_features = pca.transform(scaled_features)
        
        # Calculate log-likelihood
        log_likelihood = gmm.score(reduced_features)
        
        return log_likelihood
    
    def detect_liveness(self, audio_file):
        """
        Phát hiện liveness (giọng nói thật vs giả)
        Nghiên cứu về anti-spoofing trong Voice Biometrics
        """
        try:
            # Load audio
            audio_data, sr = librosa.load(audio_file, sr=self.config['audio']['sample_rate'])
            
            # Simple liveness detection based on spectral features
            # Trong thực tế, cần sử dụng models phức tạp hơn
            
            # Check for spectral inconsistencies
            spectral_features = self.extract_spectral_features(audio_data, sr)
            
            # Heuristic checks
            liveness_score = 1.0
            
            # Check spectral centroid variation
            if spectral_features['spectral_centroid'] < 500 or spectral_features['spectral_centroid'] > 8000:
                liveness_score -= 0.3
            
            # Check zero crossing rate
            if spectral_features['zero_crossing_rate'] < 0.01 or spectral_features['zero_crossing_rate'] > 0.5:
                liveness_score -= 0.2
            
            # Check for unnatural patterns
            if len(audio_data) < sr * 2:  # Too short
                liveness_score -= 0.2
            
            return max(0.0, liveness_score)
            
        except Exception as e:
            logger.error(f"Liveness detection error: {e}")
            return 0.5  # Uncertain
    
    def assess_audio_quality(self, audio_file):
        """
        Đánh giá chất lượng âm thanh
        Nghiên cứu về factors ảnh hưởng đến độ chính xác
        """
        try:
            audio_data, sr = librosa.load(audio_file, sr=self.config['audio']['sample_rate'])
            
            quality_score = 1.0
            
            # Check signal-to-noise ratio (simplified)
            signal_power = np.mean(audio_data ** 2)
            if signal_power < 0.001:  # Too quiet
                quality_score -= 0.3
            elif signal_power > 0.5:  # Too loud (clipping)
                quality_score -= 0.2
            
            # Check for clipping
            clipping_ratio = np.mean(np.abs(audio_data) > 0.95)
            quality_score -= clipping_ratio * 0.5
            
            # Check duration
            duration = len(audio_data) / sr
            if duration < 2.0:  # Too short
                quality_score -= 0.2
            elif duration > 10.0:  # Too long
                quality_score -= 0.1
            
            # Check for silence
            silence_ratio = np.mean(np.abs(audio_data) < 0.01)
            if silence_ratio > 0.5:  # Too much silence
                quality_score -= 0.3
            
            return max(0.0, quality_score)
            
        except Exception as e:
            logger.error(f"Quality assessment error: {e}")
            return 0.5  # Average quality
    
    def create_auth_result(self, is_authenticated, score, message, processing_time=None):
        """Tạo kết quả xác thực chuẩn"""
        return {
            'authenticated': is_authenticated,
            'confidence_score': score,
            'message': message,
            'processing_time': processing_time,
            'timestamp': datetime.now().isoformat()
        }
    
    def log_authentication(self, user_id, auth_type, result, score, processing_time):
        """Ghi log xác thực vào database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO auth_logs 
            (user_id, auth_type, result, confidence_score, processing_time)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, auth_type, 'success' if result else 'failure', score, processing_time))
        
        conn.commit()
        conn.close()
    
    def get_performance_metrics(self):
        """
        Lấy các chỉ số hiệu suất hệ thống
        Nghiên cứu về đánh giá độ chính xác và hiệu quả
        """
        stats = self.evaluation_stats.copy()
        
        # Calculate rates
        total_auth = stats['total_authentications']
        if total_auth > 0:
            stats['success_rate'] = stats['successful_authentications'] / total_auth
            stats['failure_rate'] = stats['failed_authentications'] / total_auth
            stats['false_acceptance_rate'] = stats['false_acceptances'] / total_auth
            stats['false_rejection_rate'] = stats['false_rejections'] / total_auth
        
        # Processing time statistics
        if stats['processing_times']:
            stats['avg_processing_time'] = np.mean(stats['processing_times'])
            stats['max_processing_time'] = np.max(stats['processing_times'])
            stats['min_processing_time'] = np.min(stats['processing_times'])
        
        return stats
    
    def generate_performance_report(self):
        """
        Tạo báo cáo hiệu suất chi tiết
        Tích hợp nghiên cứu về evaluation metrics
        """
        metrics = self.get_performance_metrics()
        
        report = f"""
        ===========================================
        VOICE BIOMETRICS PERFORMANCE REPORT
        ===========================================
        
        📊 ENROLLMENT STATISTICS:
        - Total Enrollments: {metrics['total_enrollments']}
        
        🔐 AUTHENTICATION STATISTICS:
        - Total Authentications: {metrics['total_authentications']}
        - Successful: {metrics['successful_authentications']}
        - Failed: {metrics['failed_authentications']}
        - Success Rate: {metrics.get('success_rate', 0):.2%}
        
        📈 ERROR RATES:
        - False Acceptance Rate (FAR): {metrics.get('false_acceptance_rate', 0):.2%}
        - False Rejection Rate (FRR): {metrics.get('false_rejection_rate', 0):.2%}
        
        ⏱️ PERFORMANCE:
        - Average Processing Time: {metrics.get('avg_processing_time', 0):.3f}s
        - Min Processing Time: {metrics.get('min_processing_time', 0):.3f}s
        - Max Processing Time: {metrics.get('max_processing_time', 0):.3f}s
        
        ===========================================
        """
        
        return report
    
    def compare_with_other_biometrics(self):
        """
        So sánh Voice Biometrics với các công nghệ sinh trắc học khác
        Tích hợp nghiên cứu comparative analysis
        """
        comparison_data = {
            'Voice Biometrics': {
                'accuracy': '95-98%',
                'security': 'High',
                'cost': 'Low',
                'convenience': 'High',
                'hardware_required': 'Microphone only',
                'remote_capability': 'Yes',
                'user_acceptance': 'High',
                'spoofing_resistance': 'Medium-High'
            },
            'Fingerprint': {
                'accuracy': '99%+',
                'security': 'High',
                'cost': 'Medium',
                'convenience': 'High',
                'hardware_required': 'Fingerprint scanner',
                'remote_capability': 'No',
                'user_acceptance': 'High',
                'spoofing_resistance': 'High'
            },
            'Face Recognition': {
                'accuracy': '95-99%',
                'security': 'Medium',
                'cost': 'Medium',
                'convenience': 'High',
                'hardware_required': 'Camera',
                'remote_capability': 'Yes',
                'user_acceptance': 'High',
                'spoofing_resistance': 'Medium'
            },
            'Iris Recognition': {
                'accuracy': '99%+',
                'security': 'Very High',
                'cost': 'High',
                'convenience': 'Low',
                'hardware_required': 'Iris scanner',
                'remote_capability': 'No',
                'user_acceptance': 'Low',
                'spoofing_resistance': 'Very High'
            }
        }
        
        return comparison_data
    
    def export_research_data(self, output_file="voice_biometrics_research_data.json"):
        """
        Xuất dữ liệu nghiên cứu
        Hỗ trợ viết báo cáo và phân tích
        """
        research_data = {
            'performance_metrics': self.get_performance_metrics(),
            'comparison_data': self.compare_with_other_biometrics(),
            'configuration': self.config,
            'database_stats': self.get_database_statistics(),
            'export_timestamp': datetime.now().isoformat()
        }
        
        with open(output_file, 'w') as f:
            json.dump(research_data, f, indent=2, default=str)
        
        logger.info(f"Research data exported to {output_file}")
        return research_data
    
    def get_database_statistics(self):
        """Lấy thống kê từ database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        stats = {}
        
        # Voice templates statistics
        cursor.execute('SELECT COUNT(*) FROM voice_templates')
        stats['total_templates'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT AVG(quality_score) FROM voice_templates')
        result = cursor.fetchone()[0]
        stats['avg_template_quality'] = result if result else 0
        
        # Authentication logs statistics
        cursor.execute('SELECT COUNT(*) FROM auth_logs')
        stats['total_auth_logs'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM auth_logs WHERE result = "success"')
        stats['successful_auths'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT AVG(confidence_score) FROM auth_logs WHERE result = "success"')
        result = cursor.fetchone()[0]
        stats['avg_success_confidence'] = result if result else 0
        
        cursor.execute('SELECT AVG(processing_time) FROM auth_logs')
        result = cursor.fetchone()[0]
        stats['avg_processing_time'] = result if result else 0
        
        conn.close()
        
        return stats

# Utility functions for integration
def create_voice_biometrics_config():
    """Tạo file cấu hình mặc định"""
    config = {
        "audio": {
            "sample_rate": 16000,
            "frame_size": 1024,
            "hop_length": 512,
            "n_mfcc": 13,
            "n_fft": 2048,
            "window": "hamming",
            "pre_emphasis": 0.97
        },
        "features": {
            "include_delta": True,
            "include_delta_delta": True,
            "include_spectral": True,
            "include_prosodic": True
        },
        "authentication": {
            "threshold_cosine": 0.75,
            "threshold_gmm": -50.0,
            "max_attempts": 3,
            "min_enrollment_samples": 3,
            "liveness_threshold": 0.8
        },
        "security": {
            "enable_liveness_detection": True,
            "enable_anti_spoofing": True,
            "challenge_response": True,
            "encryption_key": "voice_biometrics_2025"
        }
    }
    
    with open("voice_biometrics_config.json", "w") as f:
        json.dump(config, f, indent=2)
    
    print("Voice Biometrics config created: voice_biometrics_config.json")

if __name__ == "__main__":
    # Demo usage
    print("Voice Biometrics Engine - Demo")
    
    # Create config file
    create_voice_biometrics_config()
    
    # Initialize engine
    engine = VoiceBiometricsEngine()
    
    # Generate performance report
    print(engine.generate_performance_report())
    
    # Export research data
    research_data = engine.export_research_data()
    print("Research data exported successfully")
    
    # Show comparison with other biometrics
    comparison = engine.compare_with_other_biometrics()
    print("\n📊 COMPARISON WITH OTHER BIOMETRICS:")
    for tech, features in comparison.items():
        print(f"\n{tech}:")
        for feature, value in features.items():
            print(f"  - {feature}: {value}") 