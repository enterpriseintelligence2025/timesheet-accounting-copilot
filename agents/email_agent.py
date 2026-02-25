import os
import base64
import io
import ssl
import time
import http.client
from typing import List, Tuple

import pandas as pd
import docx
from PyPDF2 import PdfReader
from dotenv import load_dotenv
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.mime.text import MIMEText
from email import encoders
from datetime import datetime
from datetime import timedelta

# from langchain_openai import AzureChatOpenAI
from langchain_community.agent_toolkits import GmailToolkit
from langchain_community.tools.gmail.utils import build_resource_service, get_gmail_credentials

from utils.llm import get_aws_llm, get_google_llm

load_dotenv()

if os.getenv("GMAIL_DISABLE_PROXY", "").lower() in ("1", "true", "yes"):
    for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ.pop(proxy_var, None)
    os.environ.setdefault("NO_PROXY", "*")

# Gmail setup
credentials = get_gmail_credentials(
    token_file=os.getenv("GMAIL_TOKEN_FILE", "token.json"),
    scopes=["https://mail.google.com/"],
    client_secrets_file=os.getenv("GMAIL_CLIENT_SECRETS", "credentials.json")
)
service = build_resource_service(credentials=credentials)
toolkit = GmailToolkit(api_resource=service)

# Azure OpenAI
# llm = AzureChatOpenAI(
#     api_key=os.getenv("AZURE_OPENAI_API_KEY"),
#     api_version=os.getenv("AZURE_OPENAI_DEPLOYMENT_VERSION"),
#     azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
#     deployment_name=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME"),
#     temperature=0.2
# )

load_dotenv()

# llm = get_aws_llm(temperature=0.2)
llm = get_google_llm(temperature=0.2)

def _execute_with_retry(request, *, retries: int = 3, initial_backoff: float = 1.0):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            return request.execute()
        except (http.client.IncompleteRead, ssl.SSLError, OSError) as exc:
            last_error = exc
            if attempt >= retries:
                break
            time.sleep(initial_backoff * (2 ** (attempt - 1)))
    raise last_error

def get_agent_emails(service, query='subject:"To Agent"'):

    past_date = datetime.now() - timedelta(days=15)
    date_filter = past_date.strftime("%Y/%m/%d")
    full_query = f'{query} after:{date_filter}'
    request = service.users().messages().list(userId="me", q=full_query, labelIds=["INBOX"])
    res = _execute_with_retry(request)
    return res.get("messages", []) or []

def get_email_content(service, msg_id):
    request = service.users().messages().get(userId="me", id=msg_id, format="full")
    msg = _execute_with_retry(request)
    headers = msg["payload"]["headers"]

    subject = next((h["value"] for h in headers if h["name"] == "Subject"), "")
    sender = next((h["value"] for h in headers if h["name"] == "From"), "")
    cc = [h["value"] for h in headers if h["name"] == "Cc"]

    body = ""
    attachments = []
    parts = msg["payload"].get("parts", []) or []

    def walk(part):
        nonlocal body, attachments
        if part.get("filename"):
            att_id = part["body"].get("attachmentId")
            if att_id:
                request = service.users().messages().attachments().get(
                    userId="me", messageId=msg_id, id=att_id
                )
                att = _execute_with_retry(request)
                file_data = base64.urlsafe_b64decode(att["data"])
                attachments.append((part["filename"], file_data, part.get("mimeType", "application/octet-stream")))
        elif part.get("mimeType") in ("text/plain", "text/html") and "data" in part.get("body", {}):
            try:
                body = base64.urlsafe_b64decode(part["body"]["data"]).decode(errors="ignore")
            except Exception:
                pass
        for sub in part.get("parts", []) or []:
            walk(sub)

    for p in parts:
        walk(p)

    # print("Email processed:")
    # print(f"Subject: {subject}")
    # print(f"Sender: {sender}")
    # print(f"CC: {cc}")
    # print(f"Body: {body}")
    # print(f"Attachments: {len(attachments)}")
    return subject, sender, cc, body, attachments

def extract_attachment_text(filename: str, file_data: bytes) -> str:
    ext = filename.lower().split(".")[-1]
    try:
        if ext == "txt":
            return file_data.decode(errors="ignore")
        elif ext == "csv":
            df = pd.read_csv(io.BytesIO(file_data))
            return df.to_string(index=False)
        elif ext == "pdf":
            reader = PdfReader(io.BytesIO(file_data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        elif ext == "docx":
            d = docx.Document(io.BytesIO(file_data))
            return "\n".join(p.text for p in d.paragraphs)
        elif ext == "xlsx":
            df = pd.read_excel(io.BytesIO(file_data))
            return df.to_string(index=False)
        else:
            return f"(Unsupported file type: {ext})"
    except Exception as e:
        return f"(Error reading attachment: {e})"

def create_reply_draft_with_attachments(to_email, cc_list, subject, reply_text, attachments_to_send: List[Tuple[str, bytes, str]]):
    message = MIMEMultipart()
    message["to"] = to_email
    if cc_list:
        message["cc"] = ", ".join(cc_list)
    message["subject"] = "Re: " + subject

    message.attach(MIMEText(reply_text, "plain"))

    for filename, file_data, mimetype in attachments_to_send:
        maintype, subtype = mimetype.split("/")
        part = MIMEBase(maintype, subtype)
        part.set_payload(file_data)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
        message.attach(part)

    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
    create_message = {"message": {"raw": raw_message}}
    draft = service.users().drafts().create(userId="me", body=create_message).execute()
    return draft["id"]

def fetch_timesheet_blobs(subject_query='subject:"To Agent"'):
    results = []
    messages = get_agent_emails(service, subject_query)
    for m in messages:
        subject, sender, cc, body, attachments = get_email_content(service, m["id"])
        attachment_texts = []
        for filename, file_bytes, _mt in attachments:
            text = extract_attachment_text(filename, file_bytes)
            # print("attachment text: ",text)
            attachment_texts.append({"filename": filename, "content": text})
        results.append({
            "email_id": m["id"],
            "subject": subject,
            "sender": sender,
            "cc": cc,
            "body": body,
            "attachments_text": attachment_texts,
            "attachments_raw": attachments,  # (filename, bytes, mimetype)
        })
    # print("timesheets: ",results)
    return results

def draft_polite_reply(original_sender, subject, combined_text, attachment_bytes_list=None):
    prompt = f"Reply politely and concisely to this email whose sender is {original_sender} based on the content below:\n\n{combined_text}"
    reply_text = llm.invoke(prompt).content
    attachments_to_send = attachment_bytes_list or []
    draft_id = create_reply_draft_with_attachments(
        service=service,
        to_email=original_sender,
        cc_list=[],
        subject=subject,
        reply_text=reply_text,
        attachments_to_send=attachments_to_send
    )
    return draft_id, reply_text

def send_mail_with_attachments(
    to_email: str,
    subject: str,
    body_text: str,
    attachments_to_send: List[Tuple[str, bytes, str]],
    service=service   # 👈 default Gmail service
):
    message = MIMEMultipart()
    message["to"] = to_email
    message["subject"] = subject

    message.attach(MIMEText(body_text, "plain"))

    for filename, file_data, mimetype in attachments_to_send:
        maintype, subtype = mimetype.split("/")
        part = MIMEBase(maintype, subtype)
        part.set_payload(file_data)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
        message.attach(part)

    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
    send_message = {"raw": raw_message}

    sent = service.users().messages().send(userId="me", body=send_message).execute()
    return sent.get("id")

