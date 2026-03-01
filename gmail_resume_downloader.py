import argparse
import imaplib
import os
import re
import sys
from email import message_from_bytes
from email.header import decode_header, make_header
from pathlib import Path
from typing import Iterable, Optional, Tuple


def log(msg: str) -> None:
    """Simple stderr logger."""
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Connect to Gmail via IMAP, scan all emails for resume-like "
            "attachments, and download them into a target folder."
        )
    )
    parser.add_argument(
        "--email",
        dest="email",
        default=os.getenv("GMAIL_EMAIL"),
        help="Gmail address (or set GMAIL_EMAIL env var).",
    )
    parser.add_argument(
        "--password",
        dest="password",
        default=os.getenv("GMAIL_APP_PASSWORD"),
        help="Gmail App Password (or set GMAIL_APP_PASSWORD env var).",
    )
    parser.add_argument(
        "--output-dir",
        dest="output_dir",
        default=os.getenv("RESUME_OUTPUT_DIR", "resumes"),
        help="Directory to store downloaded resumes (default: ./resumes or RESUME_OUTPUT_DIR).",
    )
    parser.add_argument(
        "--imap-host",
        dest="imap_host",
        default="imap.gmail.com",
        help="IMAP host (default: imap.gmail.com).",
    )
    parser.add_argument(
        "--folder",
        dest="folder",
        default="INBOX",
        help='IMAP folder to scan (default: "INBOX").',
    )
    return parser.parse_args()


def assert_config(email_addr: Optional[str], password: Optional[str]) -> None:
    if not email_addr:
        log("ERROR: Gmail address not provided. Use --email or set GMAIL_EMAIL.")
        sys.exit(1)
    if not password:
        log(
            "ERROR: Gmail App Password not provided. Use --password or set GMAIL_APP_PASSWORD.\n"
            "Note: Regular Gmail passwords will not work; create an App Password in your Google Account security settings."
        )
        sys.exit(1)


def safe_filename(name: str) -> str:
    """Make a filesystem-safe filename."""
    name = name.strip().replace("\n", " ").replace("\r", " ")
    # Remove characters not allowed on Windows and other OSes
    name = re.sub(r'[<>:"/\\\\|?*]+', "_", name)
    if not name:
        name = "attachment"
    return name


def decode_mime_header(raw: str) -> str:
    """Decode MIME-encoded headers (e.g. filenames, subjects)."""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def is_resume_filename(filename: str) -> bool:
    """Heuristic to decide if an attachment looks like a resume."""
    lower = filename.lower()
    if "resume" in lower or "cv" in lower or "curriculum_vitae" in lower:
        return True
    # Common resume extensions
    resume_exts = {".pdf", ".doc", ".docx", ".rtf", ".odt"}
    _, ext = os.path.splitext(lower)
    return ext in resume_exts


def find_resume_attachments(msg) -> Iterable[Tuple[str, bytes]]:
    """Yield (filename, content_bytes) for attachments that look like resumes."""
    for part in msg.walk():
        content_disposition = part.get_content_disposition()
        if content_disposition not in ("attachment", "inline"):
            continue

        raw_filename = part.get_filename()
        if not raw_filename:
            continue

        filename = decode_mime_header(raw_filename)
        if not is_resume_filename(filename):
            continue

        payload = part.get_payload(decode=True)
        if not payload:
            continue

        yield filename, payload


def connect_imap(host: str, email_addr: str, password: str) -> imaplib.IMAP4_SSL:
    log(f"Connecting to IMAP server {host} ...")
    try:
        client = imaplib.IMAP4_SSL(host)
        client.login(email_addr, password)
        log("IMAP login successful.")
        return client
    except imaplib.IMAP4.error as e:
        log(f"IMAP authentication failed: {e}")
        sys.exit(1)
    except Exception as e:
        log(f"Failed to connect to IMAP: {e}")
        sys.exit(1)


def select_folder(client: imaplib.IMAP4_SSL, folder: str) -> None:
    status, _ = client.select(folder, readonly=True)
    if status != "OK":
        log(f'ERROR: Could not select folder "{folder}".')
        sys.exit(1)


def fetch_all_message_ids(client: imaplib.IMAP4_SSL) -> Iterable[bytes]:
    status, data = client.search(None, "ALL")
    if status != "OK" or not data or not data[0]:
        log("No messages found (or search failed).")
        return []
    ids = data[0].split()
    log(f"Found {len(ids)} messages.")
    return ids


def fetch_message(client: imaplib.IMAP4_SSL, msg_id: bytes):
    status, data = client.fetch(msg_id, "(RFC822)")
    if status != "OK" or not data or not data[0]:
        raise RuntimeError(f"Failed to fetch message ID {msg_id!r}")
    raw_bytes = data[0][1]
    return message_from_bytes(raw_bytes)


def save_attachment(base_dir: Path, filename: str, content: bytes, index: int) -> Path:
    base_dir.mkdir(parents=True, exist_ok=True)
    safe_name = safe_filename(filename)

    # Ensure we don't overwrite existing files
    target = base_dir / safe_name
    if target.exists():
        stem = target.stem
        suffix = target.suffix
        target = base_dir / f"{stem}_{index}{suffix}"

    with target.open("wb") as f:
        f.write(content)
    return target


def process_mailbox(
    client: imaplib.IMAP4_SSL,
    output_dir: Path,
) -> None:
    msg_ids = list(fetch_all_message_ids(client))
    total_resumes = 0
    attachment_index = 1

    for i, msg_id in enumerate(msg_ids, start=1):
        try:
            msg = fetch_message(client, msg_id)
        except Exception as e:
            log(f"Skipping message {msg_id!r} due to fetch error: {e}")
            continue

        subject_raw = msg.get("Subject", "")
        subject = decode_mime_header(subject_raw) if subject_raw else ""
        log(f"Processing message {i}/{len(msg_ids)}: Subject='{subject}'")

        for filename, content in find_resume_attachments(msg):
            saved_path = save_attachment(output_dir, filename, content, attachment_index)
            attachment_index += 1
            total_resumes += 1
            log(f"  Saved resume attachment: {saved_path}")

    log(f"Done. Total resume attachments saved: {total_resumes}")


def main() -> None:
    args = parse_args()
    assert_config(args.email, args.password)

    output_dir = Path(args.output_dir).expanduser()
    client = connect_imap(args.imap_host, args.email, args.password)

    try:
        select_folder(client, args.folder)
        process_mailbox(client, output_dir)
    finally:
        try:
            client.close()
        except Exception:
            pass
        client.logout()


if __name__ == "__main__":
    main()

