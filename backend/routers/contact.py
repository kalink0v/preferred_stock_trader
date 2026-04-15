"""
Contact form public endpoint. Forwards submissions to the business email
kalinko@preferredstocktrader.com using the existing Resend-backed EmailService.
No authentication required.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field

from services.email_service import email_service, EmailMessage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/contact", tags=["contact"])


class ContactRequest(BaseModel):
    """Contact form payload with validation."""

    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    subject: str = Field(..., min_length=1, max_length=150)
    message: str = Field(..., min_length=10, max_length=3000)


@router.post("")
async def submit_contact(request: ContactRequest) -> dict[str, str]:
    """Handle contact form submission. Sends email to business inbox."""
    try:
        html_content = f"""
        <div style="font-family: system-ui, sans-serif; max-width: 600px; margin: 0 auto;">
            <h2 style="color: #1e40af;">New Contact Form Submission</h2>
            <p><strong>Name:</strong> {request.name}</p>
            <p><strong>Email:</strong> <a href="mailto:{request.email}">{request.email}</a></p>
            <p><strong>Subject:</strong> {request.subject}</p>
            <hr style="border: 1px solid #e5e7eb; margin: 20px 0;">
            <h3 style="color: #374151;">Message:</h3>
            <p style="white-space: pre-wrap; line-height: 1.6;">{request.message}</p>
            <p style="margin-top: 30px; font-size: 0.9em; color: #6b7280;">
                This message was sent via the Preferred Stock Trader contact form.
            </p>
        </div>
        """

        text_content = f"""New Contact Form Submission

Name: {request.name}
Email: {request.email}
Subject: {request.subject}

Message:
{request.message}

---
Sent via Preferred Stock Trader contact form.
"""

        msg = EmailMessage(
            to="kalinko@preferredstocktrader.com",
            subject=f"Contact Form: {request.subject}",
            html=html_content,
            text=text_content,
            headers={"Reply-To": f"{request.name} <{request.email}>"},
            tags=["contact-form"],
        )

        await email_service.send(msg)
        logger.info("Contact form submission received from %s (%s)", request.name, request.email)

        return {
            "status": "success",
            "message": "Thank you. Your message has been received.",
        }

    except Exception as exc:
        logger.exception("Failed to process contact form from %s", request.email)
        raise HTTPException(
            status_code=500,
            detail="Failed to send your message. Please try again or email us directly.",
        )
