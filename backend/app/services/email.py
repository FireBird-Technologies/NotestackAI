"""EmailService over a provider interface (Resend in prod, console locally).

Rule: no em dashes in any copy. Broadcast bodies are plain text and get HTML escaped.
"""

import base64
import hashlib
import hmac
import html
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from app.config import settings

log = logging.getLogger(__name__)


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    html: str
    text: str
    headers: dict[str, str] | None = None
    reply_to: str | None = None
    scheduled_at: datetime | None = None  # sent later by the provider (Resend holds it until then)
    inline_images: dict[str, tuple[str, bytes]] | None = None  # content id -> (filename, PNG), shown as cid:<id>


class BaseEmailProvider(ABC):
    @abstractmethod
    def send(self, email: OutgoingEmail) -> str | None: ...


RATE_LIMIT_RETRIES = 3


class ResendEmailProvider(BaseEmailProvider):
    def __init__(self, api_key: str):
        import resend

        resend.api_key = api_key
        self._resend = resend

    def send(self, email: OutgoingEmail) -> str | None:
        params = {
            "from": settings.from_email,
            "to": [email.to],
            "subject": email.subject,
            "text": email.text,
        }
        if email.html:  # a plain text email (the feedback note) sends no HTML part at all
            params["html"] = email.html
        if email.headers:
            params["headers"] = email.headers
        if email.reply_to:
            params["reply_to"] = email.reply_to
        if email.scheduled_at:
            params["scheduled_at"] = email.scheduled_at.isoformat()
        if email.inline_images:
            params["attachments"] = [{"filename": name, "content": base64.b64encode(data).decode(), "content_id": cid}
                                     for cid, (name, data) in email.inline_images.items()]
        # Resend allows a couple of requests a second; a 429 waits and tries again instead of failing the email.
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                result = self._resend.Emails.send(params)
                return result.get("id") if isinstance(result, dict) else None
            except self._resend.exceptions.RateLimitError:
                if attempt == RATE_LIMIT_RETRIES:
                    raise
                time.sleep(2**attempt)
        return None


class ConsoleEmailProvider(BaseEmailProvider):
    sent: list[OutgoingEmail] = []

    def send(self, email: OutgoingEmail) -> str | None:
        ConsoleEmailProvider.sent.append(email)
        # Warning, not info: locally this is the only place a sign up or reset code shows up.
        when = f" scheduled_at={email.scheduled_at.isoformat()}" if email.scheduled_at else ""
        log.warning("[email] to=%s subject=%s%s\n%s", email.to, email.subject, when, email.text)
        return None


def make_unsubscribe_token(user_id: str) -> str:
    sig = hmac.new(settings.unsubscribe_secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{user_id}.{sig}"


def verify_unsubscribe_token(token: str) -> str | None:
    user_id, _, _sig = token.partition(".")
    if user_id and hmac.compare_digest(make_unsubscribe_token(user_id), token):
        return user_id
    return None


def _layout(title: str, body_html: str, footer_html: str = "") -> str:
    # Inline styles only; email clients ignore <style>. Black, #217cff, white.
    return f"""<!doctype html><html><body style="margin:0;background:#000000;padding:32px 16px;
font-family:Inter,Arial,sans-serif;color:#ffffff">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;
border:1px solid rgba(33,124,255,0.35);border-radius:16px;padding:32px;background:#000000">
<tr><td style="font-size:13px;letter-spacing:0.2em;text-transform:uppercase;color:#217cff">Notestack</td></tr>
<tr><td style="padding-top:16px;font-size:22px;font-weight:600;color:#ffffff">{html.escape(title)}</td></tr>
<tr><td style="padding-top:16px;font-size:15px;line-height:1.6;color:rgba(255,255,255,0.85)">{body_html}</td></tr>
<tr><td style="padding-top:28px;font-size:12px;color:rgba(255,255,255,0.5)">{footer_html}</td></tr>
</table></td></tr></table></body></html>"""


def _button(label: str, url: str) -> str:
    return (
        f'<p style="padding-top:12px"><a href="{html.escape(url)}" style="display:inline-block;'
        f"background:#217cff;color:#ffffff;text-decoration:none;padding:12px 20px;border-radius:999px;"
        f'font-weight:600">{html.escape(label)}</a></p>'
    )


def _logo_url() -> str:
    """The logo as the site serves it (a PNG): Gmail and Outlook show a linked image, but neither shows an SVG, and an
    inline (cid:) attachment came through as a broken image."""
    return f"{settings.frontend_url.rstrip('/')}/icon-192.png"


def _video_ready_layout(first: str, title: str, url: str) -> str:
    """The "your video is ready to download" email: a header band with the wordmark, the news, one button, a footer.
    Inline styles only; Notestack's black, #217cff blue and white."""
    year = datetime.now().year
    return f"""<!doctype html><html><body style="margin:0;background:#05070d;padding:40px 16px;
font-family:Inter,Arial,sans-serif;color:#ffffff">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;
border:1px solid rgba(33,124,255,0.35);border-radius:16px;overflow:hidden;background:#000000">
<tr><td style="height:4px;background:#217cff;font-size:0;line-height:0">&nbsp;</td></tr>
<tr><td align="center" style="padding:36px 24px;background:#0a1224;border-bottom:1px solid rgba(33,124,255,0.25)">
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="padding-right:12px;vertical-align:middle"><img src="{_logo_url()}" width="40"
height="40" alt="" style="display:block;width:40px;height:40px;border-radius:10px;background:#ffffff;border:0"></td>
<td style="vertical-align:middle;font-family:'Space Grotesk',Inter,Arial,sans-serif;font-size:26px;font-weight:600;
letter-spacing:0.01em;color:#ffffff">Notestack</td>
</tr></table>
</td></tr>
<tr><td style="padding:36px 40px 8px;font-size:22px;font-weight:600;line-height:1.35;color:#ffffff">
Hi {html.escape(first)}, your video is ready to download!</td></tr>
<tr><td style="padding:12px 40px 0;font-size:16px;line-height:1.6;color:rgba(255,255,255,0.8)">
Your Notestack video <strong style="color:#ffffff">&ldquo;{html.escape(title)}&rdquo;</strong> has finished rendering and is
ready for download.</td></tr>
<tr><td style="padding:16px 40px 36px">{_button("Download video", url)}</td></tr>
<tr><td align="center" style="padding:22px 24px;border-top:1px solid rgba(255,255,255,0.08);background:#05070d;
font-size:13px;line-height:1.6;color:rgba(255,255,255,0.5)">
You received this because you rendered a video on Notestack.<br>
&copy; {year} Notestack &middot; All rights reserved.</td></tr>
</table></td></tr></table></body></html>"""


def _plain_layout(body_html: str, footer_html: str) -> str:
    """A plain note: dark text on white, no card or logo, a thin rule, then a small grey footer. Reads like a person
    wrote it, not a product email."""
    return f"""<!doctype html><html><body style="margin:0;background:#ffffff;padding:24px 16px;
font-family:Arial,Helvetica,sans-serif;color:#222222">
<div style="max-width:640px;font-size:15px;line-height:1.6;color:#222222">{body_html}</div>
<div style="max-width:640px;margin-top:40px;padding-top:24px;border-top:1px solid #e5e5e5;font-size:13px;
line-height:1.8;color:#9ca3af">{footer_html}</div>
</body></html>"""


def _plain_paragraphs(text: str) -> str:
    """Blank lines split paragraphs, single newlines become <br>, and bare links are clickable."""
    link = re.compile(r"(https?://[^\s<]+[^\s<.,;:!?)\]'\"])")
    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        escaped = html.escape(para).replace("\n", "<br>")
        escaped = link.sub(r'<a href="\1" style="color:#1d4ed8">\1</a>', escaped)
        out.append(f'<p style="margin:0 0 18px">{escaped}</p>')
    return "".join(out)


def _code_block(code: str) -> str:
    return (
        f'<p style="font-family:JetBrains Mono,monospace;font-size:32px;letter-spacing:0.3em;'
        f'color:#ffffff;padding:8px 0">{html.escape(code)}</p>'
    )


class EmailService:
    def __init__(self, provider: BaseEmailProvider):
        self.provider = provider

    def _send(self, email: OutgoingEmail) -> bool:
        try:
            self.provider.send(email)
            return True
        except Exception:  # never let email failures break the request
            log.exception("email send failed to=%s subject=%s", email.to, email.subject)
            return False

    # Transactional

    def send_verification_code(self, to: str, code: str) -> bool:
        body = f"Enter this code to finish creating your account:{_code_block(code)}It expires in 10 minutes."
        return self._send(
            OutgoingEmail(
                to=to,
                subject=f"{code} is your Notestack code",
                html=_layout("Confirm your email", body, "If you did not sign up, ignore this email."),
                text=f"Your Notestack code is {code}. It expires in 10 minutes.",
            )
        )

    def send_password_reset_code(self, to: str, code: str) -> bool:
        body = f"Use this code to reset your password:{_code_block(code)}It expires in 10 minutes."
        return self._send(
            OutgoingEmail(
                to=to,
                subject="Reset your Notestack password",
                html=_layout("Password reset", body, "If you did not ask for this, you can ignore it."),
                text=f"Your Notestack password reset code is {code}. It expires in 10 minutes.",
            )
        )

    def send_feedback_request(self, to: str, user_id: str, at: datetime) -> bool:
        """A personal note from the developer asking a new user about their experience, delivered at `at` (Resend
        schedules it). Plain text only, no HTML: it reads as a note from a person, not a product email. Replies go
        to Arslan; the List-Unsubscribe header still lets mail apps offer unsubscribe."""
        return self._send(
            OutgoingEmail(
                to=to,
                subject="Notestack AI Feedback",
                html="",
                text="Hi,\nThis is Arslan, the dev behind NoteStack AI (notestack.ai).\n"
                     "You signed up to the product, can I learn more about your experience?\n\n"
                     "Will only take 5 mins of your time.\n\n"
                     "Thank you in advance",
                headers=self._list_unsubscribe(user_id),
                reply_to=settings.alerts_email,
                scheduled_at=at,
            )
        )

    def send_job_ready(self, to: str, what: str, url: str) -> bool:
        body = f"Your {html.escape(what)} is ready." + _button("View it", url)
        return self._send(
            OutgoingEmail(
                to=to,
                subject=f"Your {what} is ready",
                html=_layout("Launch complete", body),
                text=f"Your {what} is ready: {url}",
            )
        )

    def send_video_rendered(self, to: str, name: str | None, title: str, url: str) -> bool:
        """A render finished: the MP4's own R2 link, which downloads it (for when the browser blocked the download)."""
        first = (name or "").strip().split(" ")[0] or "there"
        return self._send(
            OutgoingEmail(
                to=to,
                subject=f'Your video "{title}" is ready to download',
                html=_video_ready_layout(first, title, url),
                text=(f"Hi {first}, your video is ready to download!\n\n"
                      f'Your Notestack video "{title}" has finished rendering. Download it here:\n{url}'),
            )
        )

    def send_post_reminder(self, to: str, platform: str, content: str, url: str) -> bool:
        body = (
            f"Your {html.escape(platform)} post is scheduled for now. Copy it below and post it."
            f"<pre style='white-space:pre-wrap;background:rgba(255,255,255,0.06);padding:16px;border-radius:8px'>"
            f"{html.escape(content)}</pre>" + _button("Open Launchpad", url)
        )
        return self._send(
            OutgoingEmail(
                to=to,
                subject=f"Time to post on {platform}",
                html=_layout("Launch window open", body),
                text=f"Time to post on {platform}:\n\n{content}\n\nLaunchpad: {url}",
            )
        )

    # Billing

    def send_payment_action(self, to: str, kind: str, url: str) -> bool:
        """kind: 'confirm' (the bank wants 3D Secure for a renewal) or 'failed' (card declined; Stripe retries)."""
        if kind == "confirm":
            title, subject = "Confirm your payment", "Your bank needs you to confirm your Notestack payment"
            body = ("Your bank asked for a quick confirmation (3D Secure) before your Notestack renewal can go "
                    "through. It takes a few seconds, and your plan stays active meanwhile.")
            cta = "Confirm payment"
        else:
            title, subject = "Your payment did not go through", "Your Notestack payment failed"
            body = ("We could not charge your card for Notestack. We will retry automatically over the next few "
                    "days; update your card to keep your plan without interruption.")
            cta = "Update payment"
        return self._send(
            OutgoingEmail(
                to=to,
                subject=subject,
                html=_layout(title, html.escape(body) + _button(cta, url)),
                text=f"{body}\n\n{cta}: {url}",
            )
        )

    # Internal alerts

    def send_alert(self, subject: str, text: str) -> bool:
        return self._send(
            OutgoingEmail(
                to=settings.alerts_email,
                subject=f"[Notestack alert] {subject}",
                html=_layout(subject, f"<pre style='white-space:pre-wrap'>{html.escape(text)}</pre>"),
                text=text,
            )
        )

    def send_error_alert(self, subject: str, text: str) -> bool:
        """A server error (see services/error_alerts): plain text only, so the traceback reads as it was printed."""
        return self._send(
            OutgoingEmail(to=settings.alerts_email, subject=subject, html="", text=text)
        )

    def send_support_escalation(self, *, from_email: str, name: str | None, plan: str | None, reason: str,
                                concern: str, page: str | None, transcript: list[tuple[str, str]]) -> bool:
        lines = [f"From: {name or 'unknown'} <{from_email}>", f"Plan: {plan or 'unknown'}", f"Reason: {reason}",
                 f"Page: {page or 'unknown'}", "", "Concern:", concern]
        if transcript:
            lines += ["", "Recent chat:"] + [f"{role}: {text}" for role, text in transcript]
        text = "\n".join(lines)
        return self._send(
            OutgoingEmail(
                to=settings.alerts_email,
                subject=f"[Notestack help] {reason}: {concern[:60]}",
                html=_layout("Help request", f"<pre style='white-space:pre-wrap'>{html.escape(text)}</pre>"),
                text=text,
                headers={"Reply-To": from_email},
            )
        )

    # Broadcast

    def send_blast_email(self, user_id: str, user_email: str | None, user_name: str | None, subject: str,
                         body: str) -> bool:
        """An update to everyone: a plain note (no card or logo), then a footer with the site and an unsubscribe link."""
        if not (user_email or "").strip():
            log.warning("update email skipped: user %s has no email", user_id)
            return False
        first = (user_name or "").strip().split(" ")[0] or "there"
        site = settings.frontend_url.rstrip("/")
        site_label = site.split("://", 1)[-1]
        unsubscribe = self._unsubscribe_url(user_id)
        footer = (
            f'Visit us at <a href="{html.escape(site)}" style="color:#9ca3af">{html.escape(site_label)}</a><br>'
            f'To unsubscribe from these emails, <a href="{html.escape(unsubscribe)}" style="color:#9ca3af">click here</a>.'
        )
        return self._send(
            OutgoingEmail(
                to=user_email,
                subject=subject,
                html=_plain_layout(_plain_paragraphs(f"Hi {first},\n\n{body}"), footer),
                text=f"Hi {first},\n\n{body}\n\nVisit us at {site_label}\nUnsubscribe: {unsubscribe}",
                headers=self._list_unsubscribe(user_id),
                reply_to=settings.alerts_email,
            )
        )

    def _unsubscribe_url(self, user_id: str) -> str:
        return f"{settings.api_url}/api/unsubscribe?token={make_unsubscribe_token(user_id)}"

    def _list_unsubscribe(self, user_id: str) -> dict[str, str]:
        return {
            "List-Unsubscribe": f"<{self._unsubscribe_url(user_id)}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }


def _build() -> EmailService:
    if settings.email_provider == "resend" and settings.resend_api_key:
        return EmailService(ResendEmailProvider(settings.resend_api_key))
    if settings.email_provider == "resend":
        log.warning("EMAIL_PROVIDER=resend but RESEND_API_KEY is empty: emails are only logged, not sent")
    elif settings.email_provider != "console":
        log.warning("Unknown EMAIL_PROVIDER=%r (use resend or console): emails are only logged, not sent",
                    settings.email_provider)
    else:
        log.warning("EMAIL_PROVIDER=console: emails are only logged, not sent")
    return EmailService(ConsoleEmailProvider())


email_service = _build()
