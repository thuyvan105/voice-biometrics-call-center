#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TỔNG ĐÀI BẢO HIỂM TL - GUI KEYPAD VERSION (TIẾNG VIỆT)
Tác giả: AI Assistant
Phiên bản: 4.0 - GUI Keypad Interface
"""

import os
import sys
import time
import uuid
import sqlite3
import json
import logging
import threading
import queue
import wave
import pyaudio
import subprocess
import requests
from datetime import datetime
import re
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import speech_recognition as sr

# Cấu hình logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('voice_call_center.log'),
        logging.StreamHandler()
    ]
)

class PhoneKeypadGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("TỔNG ĐÀI BẢO HIỂM TL - BÀN PHÍM SỐ")
        self.root.geometry("400x600")
        self.root.configure(bg='#2c3e50')
        
        # Call center instance
        self.call_center = VietnameseVoiceCallCenter()
        self.call_center.gui_mode = True
        self.call_center.input_queue = queue.Queue()
        
        # Current input buffer
        self.current_input = ""
        self.is_listening = False
        
        self.setup_gui()
        self.start_call_center_thread()
    
    def setup_gui(self):
        """Thiết lập giao diện GUI"""
        # Main frame
        main_frame = tk.Frame(self.root, bg='#2c3e50')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Title
        title_label = tk.Label(
            main_frame, 
            text="TỔNG ĐÀI BẢO HIỂM TL", 
            font=('Arial', 16, 'bold'),
            bg='#2c3e50',
            fg='white'
        )
        title_label.pack(pady=(0, 20))
        
        # Display area
        display_frame = tk.Frame(main_frame, bg='#34495e', relief=tk.RAISED, bd=2)
        display_frame.pack(fill=tk.X, pady=(0, 20))
        
        self.display_label = tk.Label(
            display_frame,
            text="Chào mừng đến với Tổng đài Bảo hiểm TL",
            font=('Arial', 12),
            bg='#34495e',
            fg='white',
            wraplength=350,
            justify=tk.CENTER
        )
        self.display_label.pack(pady=10)
        
        # Input display
        self.input_var = tk.StringVar()
        input_entry = tk.Entry(
            display_frame,
            textvariable=self.input_var,
            font=('Arial', 14),
            bg='#ecf0f1',
            fg='#2c3e50',
            justify=tk.CENTER,
            state='readonly'
        )
        input_entry.pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # Log area
        log_frame = tk.Frame(main_frame, bg='#34495e')
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        log_label = tk.Label(log_frame, text="Nhật ký cuộc gọi:", bg='#34495e', fg='white')
        log_label.pack(anchor=tk.W)
        
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=8,
            font=('Arial', 9),
            bg='#ecf0f1',
            fg='#2c3e50'
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Keypad frame
        keypad_frame = tk.Frame(main_frame, bg='#2c3e50')
        keypad_frame.pack(fill=tk.X)
        
        # Keypad buttons
        self.create_keypad(keypad_frame)
        
        # Control buttons
        control_frame = tk.Frame(main_frame, bg='#2c3e50')
        control_frame.pack(fill=tk.X, pady=(10, 0))
        
        # Send button
        send_btn = tk.Button(
            control_frame,
            text="GỬI",
            font=('Arial', 12, 'bold'),
            bg='#27ae60',
            fg='white',
            command=self.send_input,
            width=8
        )
        send_btn.pack(side=tk.LEFT, padx=5)
        
        # Clear button
        clear_btn = tk.Button(
            control_frame,
            text="XÓA",
            font=('Arial', 12, 'bold'),
            bg='#e74c3c',
            fg='white',
            command=self.clear_input,
            width=8
        )
        clear_btn.pack(side=tk.LEFT, padx=5)
        
        # End call button
        end_btn = tk.Button(
            control_frame,
            text="KẾT THÚC",
            font=('Arial', 12, 'bold'),
            bg='#e67e22',
            fg='white',
            command=self.end_call,
            width=8
        )
        end_btn.pack(side=tk.LEFT, padx=5)
    
    def create_keypad(self, parent):
        """Tạo bàn phím số"""
        # Keypad layout
        keys = [
            ['1', '2', '3'],
            ['4', '5', '6'],
            ['7', '8', '9'],
            ['*', '0', '#']
        ]
        
        for i, row in enumerate(keys):
            row_frame = tk.Frame(parent, bg='#2c3e50')
            row_frame.pack(pady=2)
            
            for j, key in enumerate(row):
                btn = tk.Button(
                    row_frame,
                    text=key,
                    font=('Arial', 16, 'bold'),
                    bg='#3498db',
                    fg='white',
                    width=6,
                    height=2,
                    command=lambda k=key: self.press_key(k)
                )
                btn.pack(side=tk.LEFT, padx=2)
    
    def press_key(self, key):
        """Xử lý khi bấm phím"""
        if key == '*':
            # Chuyển đổi chế độ
            self.toggle_mode()
        elif key == '#':
            # Gửi input hiện tại
            self.send_input()
        else:
            # Thêm số vào input
            self.current_input += key
            self.input_var.set(self.current_input)
            self.log_message(f"Bấm phím: {key}")
    
    def toggle_mode(self):
        """Chuyển đổi chế độ voice/GUI"""
        if self.call_center.gui_mode:
            self.call_center.gui_mode = False
            self.log_message("Chuyển sang chế độ giọng nói")
            self.display_label.config(text="Chế độ giọng nói - Nói vào microphone")
        else:
            self.call_center.gui_mode = True
            self.log_message("Chuyển sang chế độ bàn phím")
            self.display_label.config(text="Chế độ bàn phím - Bấm phím để tương tác")
    
    def send_input(self):
        """Gửi input hiện tại"""
        if self.current_input:
            self.log_message(f"Gửi: {self.current_input}")
            self.call_center.input_queue.put(self.current_input)
            self.current_input = ""
            self.input_var.set("")
    
    def clear_input(self):
        """Xóa input hiện tại"""
        self.current_input = ""
        self.input_var.set("")
        self.log_message("Đã xóa input")
    
    def end_call(self):
        """Kết thúc cuộc gọi"""
        self.log_message("Kết thúc cuộc gọi")
        self.call_center.input_queue.put("thoát")
        self.root.after(2000, self.root.destroy)
    
    def log_message(self, message):
        """Ghi log message"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {message}\n"
        self.log_text.insert(tk.END, log_entry)
        self.log_text.see(tk.END)
    
    def update_display(self, message):
        """Cập nhật display message"""
        self.display_label.config(text=message)
        self.log_message(f"Tổng đài: {message}")
    
    def start_call_center_thread(self):
        """Khởi động thread cho call center"""
        def run_call_center():
            try:
                self.call_center.gui_callback = self.update_display
                self.call_center.run_gui_mode()
            except Exception as e:
                self.log_message(f"Lỗi: {e}")
        
        thread = threading.Thread(target=run_call_center, daemon=True)
        thread.start()

class VietnameseVoiceCallCenter:
    def __init__(self):
        self.db_path = "baohiem_voice.db"
        self.init_database()
        self.current_customer = None
        
        # GUI mode setup
        self.gui_mode = False
        self.input_queue = queue.Queue()
        self.gui_callback = None
        
        # Voice recognition setup
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        
        # Vietnamese Text-to-speech setup using espeak
        self.espeak_voice = "vi"  # Vietnamese voice
        self.espeak_rate = 150    # Speed
        self.espeak_volume = 100  # Volume
        
        # Audio recording setup
        self.audio = pyaudio.PyAudio()
        self.recording = False
        self.audio_frames = []
        
        # SMS API setup từ config
        try:
            from config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER, SMS_ENABLED, SMS_TEST_MODE
            self.sms_api_key = TWILIO_ACCOUNT_SID
            self.sms_api_secret = TWILIO_AUTH_TOKEN
            self.sms_from_number = TWILIO_PHONE_NUMBER
            self.sms_enabled = SMS_ENABLED
            self.sms_test_mode = SMS_TEST_MODE
        except ImportError:
            # Fallback nếu không có config
            self.sms_api_key = "your_twilio_api_key"
            self.sms_api_secret = "your_twilio_secret"
            self.sms_from_number = "+1234567890"
            self.sms_enabled = False
            self.sms_test_mode = True
        
        # Call recording directory
        self.recordings_dir = "call_recordings"
        if not os.path.exists(self.recordings_dir):
            os.makedirs(self.recordings_dir)
        
        logging.info("Vietnamese Voice Call Center initialized successfully")
    
    def init_database(self):
        """Khởi tạo cơ sở dữ liệu voice"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Bảng khách hàng với voice data
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone_number TEXT UNIQUE,
                name TEXT,
                email TEXT,
                voice_registered BOOLEAN DEFAULT FALSE,
                voice_sample_path TEXT,
                voice_verified BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Bảng cuộc gọi
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS calls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                call_type TEXT,
                duration INTEGER,
                recording_path TEXT,
                transcript TEXT,
                status TEXT DEFAULT 'completed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES customers (id)
            )
        ''')
        
        # Bảng yêu cầu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                request_type TEXT,
                request_code TEXT UNIQUE,
                status TEXT DEFAULT 'pending',
                voice_confirmed BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES customers (id)
            )
        ''')
        
        conn.commit()
        conn.close()
        logging.info("Voice database initialized")
    
    def speak(self, text):
        """Chuyển text thành giọng nói tiếng Việt"""
        try:
            print(f"🤖 Tổng đài: {text}")
            
            # Cập nhật GUI nếu có
            if self.gui_callback:
                self.gui_callback(text)
            
            # Sử dụng espeak với tiếng Việt
            cmd = [
                'espeak-ng',
                '-v', self.espeak_voice,
                '-s', str(self.espeak_rate),
                '-a', str(self.espeak_volume),
                text
            ]
            
            subprocess.run(cmd, check=True)
            
        except subprocess.CalledProcessError as e:
            logging.error(f"Espeak error: {e}")
            print(f"🤖 Tổng đài: {text}")
        except Exception as e:
            logging.error(f"TTS error: {e}")
            print(f"🤖 Tổng đài: {text}")
    
    def listen(self, timeout=5):
        """Lắng nghe input từ GUI hoặc microphone (ưu tiên GUI, fallback sang voice)"""
        if self.gui_mode:
            # Ưu tiên lấy input từ queue (GUI)
            try:
                return self.input_queue.get(timeout=timeout)
            except queue.Empty:
                # Nếu không có input từ GUI, chuyển sang nhận giọng nói
                try:
                    with self.microphone as source:
                        print("🎤 Đang lắng nghe (voice fallback)...")
                        self.recognizer.adjust_for_ambient_noise(source)
                        audio = self.recognizer.listen(source, timeout=timeout)
                        print("🔄 Đang xử lý giọng nói...")
                        text = self.recognizer.recognize_google(audio, language='vi-VN')
                        print(f"👤 Khách hàng (voice): {text}")
                        return text.lower()
                except sr.WaitTimeoutError:
                    print("⏰ Hết thời gian chờ (voice fallback)")
                    return None
                except sr.UnknownValueError:
                    print("❓ Không hiểu giọng nói (voice fallback)")
                    return None
                except sr.RequestError as e:
                    logging.error(f"Speech recognition error (voice fallback): {e}")
                    return None
        else:
            # Chế độ voice - lấy từ microphone
            try:
                with self.microphone as source:
                    print("🎤 Đang lắng nghe...")
                    self.recognizer.adjust_for_ambient_noise(source)
                    audio = self.recognizer.listen(source, timeout=timeout)
                    print("🔄 Đang xử lý giọng nói...")
                    text = self.recognizer.recognize_google(audio, language='vi-VN')
                    print(f"👤 Khách hàng: {text}")
                    return text.lower()
            except sr.WaitTimeoutError:
                print("⏰ Hết thời gian chờ")
                return None
            except sr.UnknownValueError:
                print("❓ Không hiểu giọng nói")
                return None
            except sr.RequestError as e:
                logging.error(f"Speech recognition error: {e}")
                return None
    
    def run_gui_mode(self):
        """Chạy call center ở chế độ GUI"""
        try:
            # Bắt đầu ghi âm
            call_id = str(uuid.uuid4())[:8]
            self.start_recording()
            
            # Chào mừng
            self.welcome_call()
            
            while True:
                # Lắng nghe lựa chọn
                choice = self.listen(timeout=10)
                if not choice:
                    self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
                    continue
                
                # Nếu nhập nhiều ký tự, chỉ lấy ký tự đầu tiên để so sánh menu
                menu_choice = choice.strip()[0] if len(choice.strip()) > 0 else ''
                
                # Xử lý lựa chọn
                if menu_choice == '1' or ('đăng ký' in choice):
                    self.register_voice_account()
                    self.welcome_call()
                
                elif menu_choice == '2' or ('đăng nhập' in choice):
                    customer_id = self.authenticate_voice_customer()
                    if customer_id:
                        self.current_customer = customer_id
                        self.voice_service_menu()
                    else:
                        self.welcome_call()
                
                elif menu_choice == '3' or ('tư vấn' in choice):
                    self.speak("Chào mừng đến với dịch vụ tư vấn bảo hiểm.")
                    time.sleep(1)
                    self.speak("Chúng tôi có các sản phẩm bảo hiểm sau:")
                    time.sleep(1)
                    self.speak("Bảo hiểm sức khỏe, bảo hiểm xe cơ giới, bảo hiểm nhà tư nhân.")
                    time.sleep(1)
                    self.speak("Quý khách quan tâm đến sản phẩm nào?")
                    
                    product_choice = self.listen(timeout=10)
                    if product_choice:
                        self.speak(f"Chúng tôi sẽ gửi thông tin chi tiết về {product_choice} qua SMS.")
                    else:
                        self.speak("Cảm ơn quý khách đã quan tâm.")
                    
                    self.welcome_call()
                
                elif menu_choice == '4' or ('bồi thường' in choice):
                    if self.current_customer:
                        self.compensation_voice()
                        self.voice_service_menu()
                    else:
                        self.speak("Vui lòng đăng nhập trước.")
                        self.welcome_call()
                
                elif menu_choice == '5' or ('thanh toán' in choice):
                    if self.current_customer:
                        self.payment_voice()
                        self.voice_service_menu()
                    else:
                        self.speak("Vui lòng đăng nhập trước.")
                        self.welcome_call()
                
                elif menu_choice == '6' or ('tư vấn viên' in choice):
                    self.connect_voice_advisor()
                    self.welcome_call()
                
                elif 'cập nhật' in choice:
                    if self.current_customer:
                        self.update_account_voice()
                        self.voice_service_menu()
                    else:
                        self.speak("Vui lòng đăng nhập trước.")
                        self.welcome_call()
                
                elif 'thoát' in choice or 'tạm biệt' in choice:
                    self.speak("Cảm ơn quý khách đã sử dụng dịch vụ của chúng tôi.")
                    time.sleep(1)
                    self.speak("Chúc quý khách một ngày tốt lành.")
                    break
                
                else:
                    self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            
            # Dừng ghi âm
            recording_path = self.stop_recording(f"call_{call_id}.wav")
            if recording_path:
                logging.info(f"Call completed. Recording: {recording_path}")
            
        except KeyboardInterrupt:
            self.speak("Cuộc gọi bị ngắt.")
        except Exception as e:
            logging.error(f"System error: {e}")
            print(f"❌ Lỗi hệ thống: {e}")
        finally:
            if hasattr(self, 'audio'):
                self.audio.terminate()
    
    def welcome_call(self):
        """Chào mừng khách hàng"""
        self.speak("Tổng đài Bảo hiểm TL xin chào quý khách.")
        time.sleep(1)
        self.speak("Kính chào quý khách. Quý khách đang liên hệ với Tổng đài Công ty Bảo hiểm TL.")
        time.sleep(1)
        self.speak("Để tiếp tục, xin vui lòng lựa chọn:")
        time.sleep(1)
        self.speak("Bấm 1 hoặc nói 'đăng ký' để đăng ký tài khoản mới.")
        time.sleep(1)
        self.speak("Bấm 2 hoặc nói 'đăng nhập' để đăng nhập vào tài khoản.")
        time.sleep(1)
        self.speak("Bấm 3 hoặc nói 'tư vấn' để được tư vấn về sản phẩm bảo hiểm.")
        time.sleep(1)
        self.speak("Bấm 4 hoặc nói 'bồi thường' để làm thủ tục bồi thường.")
        time.sleep(1)
        self.speak("Bấm 5 hoặc nói 'thanh toán' để thanh toán phí bảo hiểm.")
        time.sleep(1)
        self.speak("Bấm 6 hoặc nói 'tư vấn viên' để kết nối với tư vấn viên.")
    
    def start_recording(self):
        """Bắt đầu ghi âm cuộc gọi"""
        self.recording = True
        self.audio_frames = []
        
        def record_audio():
            stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=44100,
                input=True,
                frames_per_buffer=1024
            )
            
            while self.recording:
                data = stream.read(1024)
                self.audio_frames.append(data)
            
            stream.stop_stream()
            stream.close()
        
        self.record_thread = threading.Thread(target=record_audio)
        self.record_thread.start()
    
    def stop_recording(self, filename):
        """Dừng ghi âm và lưu file"""
        self.recording = False
        if self.record_thread:
            self.record_thread.join()
        
        if self.audio_frames:
            filepath = os.path.join(self.recordings_dir, filename)
            with wave.open(filepath, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(self.audio.get_sample_size(pyaudio.paInt16))
                wf.setframerate(44100)
                wf.writeframes(b''.join(self.audio_frames))
            
            logging.info(f"Call recording saved: {filepath}")
            return filepath
        return None
    
    def send_sms(self, phone_number, message):
        """Gửi SMS qua Twilio"""
        try:
            from twilio_sms import send_twilio_sms
            result = send_twilio_sms(phone_number, message)
            if 'error' not in result:
                logging.info(f"Twilio SMS sent to {phone_number}: {result}")
                return True
            else:
                logging.error(f"Twilio SMS error: {result['error']}")
                return False
        except Exception as e:
            logging.warning(f"Twilio SMS integration failed: {e}")
            return False
    
    def register_voice_account(self):
        """Đăng ký tài khoản bằng giọng nói"""
        self.speak("Chào mừng quý khách đến với dịch vụ đăng ký tài khoản.")
        time.sleep(1)
        self.speak("Xin vui lòng nhập số điện thoại của quý khách.")
        
        phone_number = self.listen(timeout=10)
        if not phone_number:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        # Xử lý số điện thoại
        phone_number = re.sub(r'[^\d]', '', phone_number)
        
        self.speak(f"Quý khách đã nhập số điện thoại: {phone_number}")
        time.sleep(1)
        self.speak("Xin vui lòng nhập họ tên của quý khách.")
        
        name = self.listen(timeout=10)
        if not name:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        self.speak(f"Quý khách đã nhập tên: {name}")
        time.sleep(1)
        self.speak("Bây giờ chúng tôi sẽ ghi âm giọng nói của quý khách để xác thực.")
        time.sleep(1)
        self.speak("Xin vui lòng nói: 'Tôi xác nhận đăng ký tài khoản bảo hiểm TL'")
        
        # Ghi âm voice sample
        voice_sample = self.listen(timeout=15)
        if not voice_sample:
            self.speak("Xin lỗi, không thể ghi âm giọng nói. Vui lòng thử lại.")
            return
        
        # Lưu vào database
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO customers (phone_number, name, voice_registered, voice_verified)
                VALUES (?, ?, TRUE, TRUE)
            ''', (phone_number, name))
            
            customer_id = cursor.lastrowid
            
            # Lưu voice sample
            voice_filename = f"voice_sample_{customer_id}_{int(time.time())}.wav"
            voice_path = os.path.join(self.recordings_dir, voice_filename)
            
            # Đơn giản hóa: chỉ lưu transcript
            with open(voice_path + '.txt', 'w', encoding='utf-8') as f:
                f.write(voice_sample)
            
            cursor.execute('''
                UPDATE customers SET voice_sample_path = ? WHERE id = ?
            ''', (voice_path, customer_id))
            
            conn.commit()
            conn.close()
            
            self.speak("Đăng ký tài khoản thành công!")
            time.sleep(1)
            self.speak("Quý khách có thể sử dụng giọng nói để đăng nhập vào lần sau.")
            time.sleep(1)
            self.speak("Mã khách hàng của quý khách là: " + str(customer_id))
            
            # Gửi SMS xác nhận
            sms_message = f"Chào {name}, tài khoản bảo hiểm TL của quý khách đã được tạo thành công. Mã KH: {customer_id}"
            self.send_sms(phone_number, sms_message)
            
        except Exception as e:
            logging.error(f"Registration error: {e}")
            self.speak("Xin lỗi, có lỗi xảy ra trong quá trình đăng ký. Vui lòng thử lại.")
    
    def authenticate_voice_customer(self):
        """Xác thực khách hàng bằng giọng nói"""
        self.speak("Chào mừng quý khách trở lại.")
        time.sleep(1)
        self.speak("Xin vui lòng nhập số điện thoại của quý khách.")
        
        phone_number = self.listen(timeout=10)
        if not phone_number:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return None
        
        phone_number = re.sub(r'[^\d]', '', phone_number)
        
        # Tìm khách hàng trong database
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('SELECT id, name, voice_registered FROM customers WHERE phone_number = ?', (phone_number,))
            customer = cursor.fetchone()
            
            if not customer:
                self.speak("Không tìm thấy tài khoản với số điện thoại này.")
                conn.close()
                return None
            
            customer_id, name, voice_registered = customer
            
            if not voice_registered:
                self.speak("Tài khoản này chưa đăng ký xác thực giọng nói.")
                conn.close()
                return None
            
            self.speak(f"Xin chào {name}.")
            time.sleep(1)
            self.speak("Để xác thực, xin vui lòng nói: 'Tôi xác nhận đăng nhập vào tài khoản bảo hiểm TL'")
            
            voice_confirmation = self.listen(timeout=15)
            if not voice_confirmation:
                self.speak("Xin lỗi, không thể xác thực giọng nói. Vui lòng thử lại.")
                conn.close()
                return None
            
            # Đơn giản hóa: chỉ kiểm tra có nói đúng câu không
            if 'xác nhận' in voice_confirmation and 'đăng nhập' in voice_confirmation:
                self.speak("Xác thực thành công! Chào mừng quý khách trở lại.")
                conn.close()
                return customer_id
            else:
                self.speak("Xác thực thất bại. Vui lòng thử lại.")
                conn.close()
                return None
                
        except Exception as e:
            logging.error(f"Authentication error: {e}")
            self.speak("Xin lỗi, có lỗi xảy ra trong quá trình xác thực.")
            return None
    
    def voice_service_menu(self):
        """Menu dịch vụ bằng giọng nói"""
        self.speak("Đây là menu dịch vụ chính.")
        time.sleep(1)
        self.speak("Nói 'cập nhật' để cập nhật thông tin tài khoản.")
        time.sleep(1)
        self.speak("Nói 'bồi thường' để làm thủ tục bồi thường.")
        time.sleep(1)
        self.speak("Nói 'thanh toán' để thanh toán phí bảo hiểm.")
        time.sleep(1)
        self.speak("Nói 'tư vấn viên' để kết nối với tư vấn viên.")
        time.sleep(1)
        self.speak("Nói 'thoát' để kết thúc cuộc gọi.")
    
    def update_account_voice(self):
        """Cập nhật thông tin tài khoản bằng giọng nói"""
        if not self.current_customer:
            self.speak("Vui lòng đăng nhập trước.")
            return
        
        self.speak("Chào mừng đến với dịch vụ cập nhật thông tin.")
        time.sleep(1)
        self.speak("Nói 'email' để cập nhật email.")
        time.sleep(1)
        self.speak("Nói 'địa chỉ' để cập nhật địa chỉ.")
        time.sleep(1)
        self.speak("Nói 'quay lại' để quay lại menu chính.")
        
        choice = self.listen(timeout=10)
        if not choice:
            return
        
        if 'email' in choice:
            self.speak("Xin vui lòng nói địa chỉ email mới.")
            email = self.listen(timeout=10)
            if email:
                # Cập nhật database
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute('UPDATE customers SET email = ? WHERE id = ?', (email, self.current_customer))
                    conn.commit()
                    conn.close()
                    self.speak("Email đã được cập nhật thành công.")
                except Exception as e:
                    logging.error(f"Update email error: {e}")
                    self.speak("Xin lỗi, có lỗi xảy ra.")
        
        elif 'địa chỉ' in choice:
            self.speak("Xin vui lòng nói địa chỉ mới.")
            address = self.listen(timeout=15)
            if address:
                self.speak("Địa chỉ đã được ghi nhận. Chúng tôi sẽ cập nhật sau.")
        
        elif 'quay lại' in choice:
            self.speak("Quay lại menu chính.")
    
    def compensation_voice(self):
        """Làm thủ tục bồi thường bằng giọng nói"""
        if not self.current_customer:
            self.speak("Vui lòng đăng nhập trước.")
            return
        
        self.speak("Chào mừng đến với dịch vụ bồi thường bảo hiểm.")
        time.sleep(1)
        self.speak("Xin vui lòng nói loại bảo hiểm cần bồi thường.")
        
        insurance_type = self.listen(timeout=10)
        if not insurance_type:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        self.speak(f"Quý khách đã chọn: {insurance_type}")
        time.sleep(1)
        self.speak("Xin vui lòng mô tả sự cố cần bồi thường.")
        
        incident_description = self.listen(timeout=20)
        if not incident_description:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        self.speak("Cảm ơn quý khách đã cung cấp thông tin.")
        time.sleep(1)
        self.speak("Chúng tôi sẽ xử lý yêu cầu bồi thường của quý khách.")
        time.sleep(1)
        
        # Tạo mã yêu cầu
        request_code = f"BT{int(time.time())}"
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO requests (customer_id, request_type, request_code, status)
                VALUES (?, 'compensation', ?, 'pending')
            ''', (self.current_customer, request_code))
            
            conn.commit()
            conn.close()
            
            self.speak(f"Mã yêu cầu bồi thường của quý khách là: {request_code}")
            time.sleep(1)
            self.speak("Chúng tôi sẽ liên hệ với quý khách trong vòng 24 giờ.")
            
        except Exception as e:
            logging.error(f"Compensation request error: {e}")
            self.speak("Xin lỗi, có lỗi xảy ra. Vui lòng thử lại.")
    
    def payment_voice(self):
        """Thanh toán phí bảo hiểm bằng giọng nói"""
        if not self.current_customer:
            self.speak("Vui lòng đăng nhập trước.")
            return
        
        self.speak("Chào mừng đến với dịch vụ thanh toán phí bảo hiểm.")
        time.sleep(1)
        self.speak("Xin vui lòng nói số tiền cần thanh toán.")
        
        amount = self.listen(timeout=10)
        if not amount:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        self.speak(f"Quý khách muốn thanh toán: {amount}")
        time.sleep(1)
        self.speak("Xin vui lòng nói phương thức thanh toán.")
        time.sleep(1)
        self.speak("Nói 'thẻ tín dụng' hoặc 'chuyển khoản'.")
        
        payment_method = self.listen(timeout=10)
        if not payment_method:
            self.speak("Xin lỗi, tôi không hiểu. Vui lòng thử lại.")
            return
        
        self.speak(f"Quý khách đã chọn: {payment_method}")
        time.sleep(1)
        self.speak("Chúng tôi sẽ xử lý thanh toán của quý khách.")
        time.sleep(1)
        
        # Tạo mã thanh toán
        payment_code = f"TT{int(time.time())}"
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO requests (customer_id, request_type, request_code, status)
                VALUES (?, 'payment', ?, 'pending')
            ''', (self.current_customer, payment_code))
            
            conn.commit()
            conn.close()
            
            self.speak(f"Mã thanh toán của quý khách là: {payment_code}")
            time.sleep(1)
            self.speak("Chúng tôi sẽ gửi thông tin thanh toán qua SMS.")
            
        except Exception as e:
            logging.error(f"Payment error: {e}")
            self.speak("Xin lỗi, có lỗi xảy ra. Vui lòng thử lại.")
    
    def connect_voice_advisor(self):
        """Kết nối với tư vấn viên"""
        self.speak("Đang kết nối với tư vấn viên.")
        time.sleep(2)
        self.speak("Xin lỗi, tất cả tư vấn viên đang bận.")
        time.sleep(1)
        self.speak("Quý khách có thể để lại tin nhắn hoặc gọi lại sau.")
        time.sleep(1)
        selfpeak("Chúng tôi sẽ liên hệ lại trong vòng 30 phút.")

def main():
    """Hàm main"""
    print("🎯 TỔNG ĐÀI BẢO HIỂM TL - GUI KEYPAD VERSION")
    print("🎯 Phiên bản: 4.0 - GUI Keypad Interface")
    print("=" * 60)
    
    root = tk.Tk()
    app = PhoneKeypadGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main() 