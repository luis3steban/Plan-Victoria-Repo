#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pdf_send_drive.py
- send_email_smtp: envía un archivo adjunto por SMTP
- upload_file_to_drive: sube un PDF a Google Drive usando Service Account (drive.file scope)
"""

import os
import mimetypes
from email.message import EmailMessage
import smtplib
from typing import Optional, Dict, Any

# Google Drive
try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
except Exception:
    service_account = None
    build = None
    MediaFileUpload = None

def send_email_smtp(
    smtp_server: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    sender: str,
    recipient: str,
    subject: str,
    body_text: str,
    attachment_path: Optional[str] = None
) -> None:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body_text)

    if attachment_path:
        ctype, encoding = mimetypes.guess_type(attachment_path)
        if ctype is None:
            ctype = "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        with open(attachment_path, "rb") as f:
            data = f.read()
        msg.add_attachment(data, maintype=maintype, subtype=subtype,
                           filename=os.path.basename(attachment_path))

    # SMTP connection
    with smtplib.SMTP(smtp_server, smtp_port) as server:
        server.ehlo()
        if smtp_port == 587:
            server.starttls()
            server.ehlo()
        if smtp_user and smtp_password:
            server.login(smtp_user, smtp_password)
        server.send_message(msg)

def upload_file_to_drive(service_account_file: str, file_path: str, folder_id: str) -> Dict[str, Any]:
    if service_account is None or build is None or MediaFileUpload is None:
        raise RuntimeError("google-api-python-client y google-auth no están instalados.")
    scopes = ["https://www.googleapis.com/auth/drive.file"]
    creds = service_account.Credentials.from_service_account_file(service_account_file, scopes=scopes)
    service = build("drive", "v3", credentials=creds)
    file_metadata = {
        "name": os.path.basename(file_path),
        "parents": [folder_id] if folder_id else []
    }
    media = MediaFileUpload(file_path, mimetype="application/pdf")
    uploaded = service.files().create(body=file_metadata, media_body=media, fields="id, webViewLink").execute()
    return uploaded
