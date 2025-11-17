"""
Email and Drive service for sending notifications
"""
import os
import mimetypes
from typing import Optional, Dict, Any
from email.message import EmailMessage
import smtplib

# Try to import Google Drive libraries
try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    GOOGLE_DRIVE_AVAILABLE = True
except Exception:
    GOOGLE_DRIVE_AVAILABLE = False
    service_account = None
    build = None
    MediaFileUpload = None

from config import settings
from app.utils.helpers import log_verbose


class NotificationService:
    """Service for handling email and Google Drive notifications"""
    
    def __init__(self):
        self.smtp_configured = all([
            settings.smtp_user,
            settings.smtp_password,
            settings.recipient_email
        ])
        
        self.drive_configured = all([
            settings.service_account_file,
            settings.drive_folder_id,
            GOOGLE_DRIVE_AVAILABLE
        ])
    
    def is_email_configured(self) -> bool:
        """Check if email is configured"""
        return self.smtp_configured
    
    def is_drive_configured(self) -> bool:
        """Check if Google Drive is configured"""
        return self.drive_configured
    
    def send_email_smtp(
        self,
        subject: str,
        body_text: str,
        attachment_path: Optional[str] = None,
        smtp_server: Optional[str] = None,
        smtp_port: Optional[int] = None,
        smtp_user: Optional[str] = None,
        smtp_password: Optional[str] = None,
        sender: Optional[str] = None,
        recipient: Optional[str] = None
    ) -> None:
        """Send email with optional attachment via SMTP"""
        if not self.is_email_configured():
            log_verbose("Email not configured, skipping")
            return
        
        smtp_server = smtp_server or settings.smtp_server
        smtp_port = smtp_port or settings.smtp_port
        smtp_user = smtp_user or settings.smtp_user
        smtp_password = smtp_password or settings.smtp_password
        sender = sender or settings.smtp_user
        recipient = recipient or settings.recipient_email
        
        try:
            msg = EmailMessage()
            msg["From"] = sender
            msg["To"] = recipient
            msg["Subject"] = subject
            msg.set_content(body_text)
            
            if attachment_path and os.path.exists(attachment_path):
                ctype, encoding = mimetypes.guess_type(attachment_path)
                if ctype is None:
                    ctype = "application/octet-stream"
                
                maintype, subtype = ctype.split("/", 1)
                
                with open(attachment_path, "rb") as f:
                    data = f.read()
                
                msg.add_attachment(
                    data,
                    maintype=maintype,
                    subtype=subtype,
                    filename=os.path.basename(attachment_path)
                )
            
            # Send email
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.ehlo()
                if smtp_port == 587:
                    server.starttls()
                    server.ehlo()
                
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                
                server.send_message(msg)
            
            log_verbose(f"Email sent successfully to {recipient}")
            
        except Exception as e:
            log_verbose(f"Failed to send email: {e}")
            # Don't raise exception - email failure should not break the flow
    
    def upload_file_to_drive(
        self,
        file_path: str,
        service_account_file: Optional[str] = None,
        folder_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Upload file to Google Drive using Service Account"""
        if not self.is_drive_configured():
            log_verbose("Google Drive not configured, skipping")
            return {}
        
        if not GOOGLE_DRIVE_AVAILABLE:
            log_verbose("Google Drive libraries not available")
            return {}
        
        service_account_file = service_account_file or settings.service_account_file
        folder_id = folder_id or settings.drive_folder_id
        
        try:
            scopes = ["https://www.googleapis.com/auth/drive.file"]
            creds = service_account.Credentials.from_service_account_file(
                service_account_file,
                scopes=scopes
            )
            
            service = build("drive", "v3", credentials=creds)
            
            file_metadata = {
                "name": os.path.basename(file_path),
                "parents": [folder_id] if folder_id else []
            }
            
            media = MediaFileUpload(file_path, mimetype="application/pdf")
            
            uploaded = service.files().create(
                body=file_metadata,
                media_body=media,
                fields="id, webViewLink"
            ).execute()
            
            log_verbose(f"File uploaded to Drive: {uploaded.get('webViewLink')}")
            return uploaded
            
        except Exception as e:
            log_verbose(f"Failed to upload to Drive: {e}")
            # Don't raise exception - Drive upload failure should not break the flow
            return {}
    
    def send_pdf_report(
        self,
        pdf_path: str,
        query_text: str,
        subject: Optional[str] = None,
        body_text: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send PDF report via email and upload to Drive"""
        results = {
            "email_sent": False,
            "drive_uploaded": False,
            "drive_link": None
        }
        
        # Send email
        if self.is_email_configured():
            try:
                subject = subject or f"Reporte: {query_text or 'consulta'}"
                body_text = body_text or "Adjunto encontrarás el reporte solicitado. Saludos."
                
                self.send_email_smtp(
                    subject=subject,
                    body_text=body_text,
                    attachment_path=pdf_path
                )
                results["email_sent"] = True
                
            except Exception as e:
                log_verbose(f"Email sending failed: {e}")
        
        # Upload to Drive
        if self.is_drive_configured():
            try:
                upload_info = self.upload_file_to_drive(pdf_path)
                if upload_info:
                    results["drive_uploaded"] = True
                    results["drive_link"] = upload_info.get("webViewLink")
                
            except Exception as e:
                log_verbose(f"Drive upload failed: {e}")
        
        return results


# Global notification service instance
notification_service = NotificationService()