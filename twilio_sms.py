import requests
import os

def send_twilio_sms(phone, content):
    TWILIO_ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID', '')
    TWILIO_AUTH_TOKEN = os.getenv('TWILIO_AUTH_TOKEN', '')
    TWILIO_PHONE_NUMBER = os.getenv('TWILIO_PHONE_NUMBER', '')
    if not (TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_PHONE_NUMBER):
        return {"error": "Twilio config missing"}
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    payload = {
        'To': phone,
        'From': TWILIO_PHONE_NUMBER,
        'Body': content
    }
    try:
        response = requests.post(url, data=payload, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN), timeout=10)
        if response.status_code == 201:
            return response.json()
        else:
            return {"error": f"Twilio error: {response.status_code} - {response.text}"}
    except Exception as e:
        return {"error": str(e)}

if __name__ == "__main__":
    phone = input("Nhập số điện thoại nhận (bắt đầu bằng +84...): ").strip()
    content = input("Nhập nội dung tin nhắn: ").strip()
    result = send_twilio_sms(phone, content)
    print(result) 