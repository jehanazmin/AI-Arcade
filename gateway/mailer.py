import smtplib
import ssl
from email.message import EmailMessage
import config
from arcade import setting

GMAIL_HOST = "smtp.gmail.com"
GMAIL_PORT = 587
SUBJECT = "Reset your AI Arcade password"


def reset_enabled():
    """The Player build turns password reset off when the player gave no email account."""
    return setting("PASSWORD_RESET", "on").strip().lower() != "off"


def mail_settings():
    address = setting("GMAIL_ADDRESS", "")
    app_password = setting("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if address and app_password:
        return {"host": GMAIL_HOST, "port": GMAIL_PORT, "tls": True,
                "user": address, "password": app_password, "sender": address}
    return {"host": setting("MAILPIT_HOST", "127.0.0.1"), "port": int(setting("MAILPIT_PORT", "1025")),
            "tls": False, "user": "", "password": "", "sender": "no-reply@arcade.localhost"}


def reset_link(token):
    return f"{config.SITE_URL}/reset#token={token}"


def send_reset_link(email, token):
    server = mail_settings()
    message = EmailMessage()
    message["Subject"] = SUBJECT
    message["From"] = server["sender"]
    message["To"] = email
    message.set_content(
        "Someone asked to reset the password for your AI Arcade account.\n\n"
        f"Open this link to choose a new password:\n{reset_link(token)}\n\n"
        f"The link works once and expires in {config.RESET_MINUTES} minutes.\n"
        "If you did not ask for this, you can ignore this email."
    )
    with smtplib.SMTP(server["host"], server["port"], timeout=15) as smtp:
        if server["tls"]:
            smtp.starttls(context=ssl.create_default_context())
        if server["user"]:
            smtp.login(server["user"], server["password"])
        smtp.send_message(message)
