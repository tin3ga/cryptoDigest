import ssl
from email.message import EmailMessage
from email.utils import formataddr
from smtplib import SMTP, SMTPException

from .config import SMTP_HOST, SMTP_PORT, SMTP_TIMEOUT


class DeliveryError(RuntimeError):
    """Raised when an email cannot be delivered through SMTP."""


class NotificationManager:
    def __init__(
        self,
        app_email: str,
        app_pass: str,
        personal_email: str,
        smtp_host: str = SMTP_HOST,
        smtp_port: int = SMTP_PORT,
        smtp_timeout: float = SMTP_TIMEOUT,
    ):
        self.app_email = app_email
        self.app_pass = app_pass
        self.personal_email = personal_email
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_timeout = smtp_timeout

    def send_email(self, subject, text_body, html_body):
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = formataddr(("CryptoDigest", self.app_email))
        message["To"] = self.personal_email
        message.set_content(text_body)
        message.add_alternative(html_body, subtype="html")

        tls_context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)
        tls_context.minimum_version = ssl.TLSVersion.TLSv1_2

        try:
            with SMTP(
                host=self.smtp_host,
                port=self.smtp_port,
                timeout=self.smtp_timeout,
            ) as conn:
                conn.ehlo()
                conn.starttls(context=tls_context)
                conn.ehlo()
                conn.login(user=self.app_email, password=self.app_pass)
                conn.send_message(message)
        except (OSError, SMTPException) as exc:
            raise DeliveryError(f"Email delivery failed: {exc}") from exc

        return True
