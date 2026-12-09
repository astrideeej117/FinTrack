"""Local development outbox, Brevo HTTPS API, or authenticated SMTP over TLS. No tokens in logs."""
import json
import urllib.request
import logging
import os
import smtplib
import ssl
import tempfile
from email.message import EmailMessage
from pathlib import Path

OUTBOX = Path(__file__).resolve().parent / 'private' / 'outbox'
logger = logging.getLogger(__name__)


def dev_mail_enabled():
    return os.environ.get('FINTRACK_DEV_MAIL') == '1'


def check_mail_config():
    if dev_mail_enabled():
        return
    if os.environ.get('BREVO_API_KEY'):
        if not os.environ.get('FINTRACK_MAIL_FROM'):
            raise RuntimeError('Set FINTRACK_MAIL_FROM to your verified Brevo sender.')
        return
    required = ('FINTRACK_SMTP_HOST', 'FINTRACK_SMTP_USER', 'FINTRACK_SMTP_PASSWORD', 'FINTRACK_MAIL_FROM')
    if any(not os.environ.get(key) for key in required):
        raise RuntimeError('Configure SMTP or set FINTRACK_DEV_MAIL=1 for LOCAL testing only.')
    if os.environ.get('FINTRACK_SMTP_PORT', '587') not in ('465', '587'):
        raise RuntimeError('SMTP port must be 465 (TLS) or 587 (STARTTLS).')


def send_token(address, purpose, token, minutes):
    action = 'Verify your email' if purpose == 'verify' else 'Reset your password'
    body = (f'{action}\n\nYour FinTrack token:\n{token}\n\n'
            f'Expires in {minutes} minutes. Use it only in FinTrack. '
            'If you did not request this, ignore this message. Never share your token.')
    try:
        if dev_mail_enabled():
            OUTBOX.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix=f'{purpose}-',
                    suffix='.txt', dir=OUTBOX, delete=False) as file:
                file.write(f'To: {address}\n\n{body}\n')
            return
        check_mail_config()
        if os.environ.get('BREVO_API_KEY'):
            payload = {
                'sender': {'name': 'FinTrack', 'email': os.environ['FINTRACK_MAIL_FROM']},
                'to': [{'email': address}],
                'subject': 'FinTrack: ' + action,
                'textContent': body,
            }
            request = urllib.request.Request(
                'https://api.brevo.com/v3/smtp/email',
                data=json.dumps(payload).encode('utf-8'),
                headers={'api-key': os.environ['BREVO_API_KEY'],
                         'Content-Type': 'application/json', 'Accept': 'application/json'},
                method='POST',
            )
            with urllib.request.urlopen(request, timeout=15) as response:
                if response.status != 201:
                    raise RuntimeError('Brevo did not accept the email.')
            return
        message = EmailMessage()
        message['Subject'] = 'FinTrack: ' + action
        message['From'] = os.environ['FINTRACK_MAIL_FROM']
        message['To'] = address
        message.set_content(body)
        host = os.environ['FINTRACK_SMTP_HOST']
        port = int(os.environ.get('FINTRACK_SMTP_PORT', '587'))
        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as client:
                client.login(os.environ['FINTRACK_SMTP_USER'], os.environ['FINTRACK_SMTP_PASSWORD'])
                client.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=15) as client:
                client.starttls(context=context)
                client.login(os.environ['FINTRACK_SMTP_USER'], os.environ['FINTRACK_SMTP_PASSWORD'])
                client.send_message(message)
    except Exception:
        # No addresses, credentials or tokens in logs. User can retry after cooldown.
        logger.error('FinTrack email delivery failed; check mail configuration.')
