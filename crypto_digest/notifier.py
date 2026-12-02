import ssl
from email.message import EmailMessage
from email.utils import formataddr

from smtplib import SMTP

HOST = 'smtp.gmail.com'


class NotificationManager:
    def __init__(self, app_email: str, app_pass: str, personal_email: str):
        self.app_email = app_email
        self.app_pass = app_pass
        self.personal_email = personal_email

    def send_email(self, subject, text_body, html_body):
        message = EmailMessage()
        message['Subject'] = subject
        message['From'] = formataddr(('CryptoDigest', self.app_email))
        message['To'] = self.personal_email
        message.set_content(text_body)
        message.add_alternative(html_body, subtype='html')

        tls_context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)
        tls_context.minimum_version = ssl.TLSVersion.TLSv1_2

        with SMTP(host=HOST) as conn:
            conn.starttls(context=tls_context)
            conn.login(user=self.app_email, password=self.app_pass)
            conn.send_message(message)

        return True
