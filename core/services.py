# core/services.py
import logging
from sms_ir import SmsIr
from django.conf import settings

logger = logging.getLogger(__name__)


class SmsVoiceService:
    """سرویس ارسال پیامک و تماس صوتی"""
    
    def __init__(self):
        self.api_key = settings.SMS_IR_API_KEY
        self.line_number = settings.SMS_IR_LINE_NUMBER
        self.client = SmsIr(self.api_key, self.line_number)

    def send_voice_call(self, phone_number, code):
        """ارسال کد تایید از طریق تماس صوتی"""
        try:
            result = self.client.send_verify_code(
                phone_number, None, [{"name": "code", "value": code}], method="voice"
            )
            logger.info(f"Voice call sent to {phone_number} with code {code}")
            return result
        except Exception as e:
            logger.error(f"Voice call failed for {phone_number}: {str(e)}", exc_info=True)
            return None

    def send_sms(self, phone_number, code):
        """ارسال کد تایید از طریق پیامک (با متن آزاد)"""
        try:
            message = f"کد تأیید شما: {code}\n\nحساب کاربری سالن زیبایی"
            result = self.client.send_sms(phone_number, message)
            logger.info(f"SMS sent to {phone_number}")
            return result
        except Exception as e:
            logger.error(f"SMS failed: {e}")
            return None