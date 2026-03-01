## Gmail Resume Downloader (Command-Line Agent)

This is a simple command-line Python agent that connects to Gmail via IMAP, scans all messages in a mailbox, and downloads resume-like attachments into a target folder.

### Usage

1. **Create a Gmail App Password**

- **Important**: Regular Gmail passwords will not work with IMAP for most accounts.
- In your Google Account security settings, enable 2-Step Verification and then create an **App Password** for "Mail".
- Copy that 16-character app password.

2. **Set environment variables (recommended)**

In PowerShell:

```powershell
$env:GMAIL_EMAIL = "your_address@gmail.com"
$env:GMAIL_APP_PASSWORD = "your_app_password_here"
$env:RESUME_OUTPUT_DIR = "F:\Resumes"
```

3. **Run the script**

From the `MailProject` directory:

```powershell
python gmail_resume_downloader.py
```

Or override options explicitly:

```powershell
python gmail_resume_downloader.py `
  --email "your_address@gmail.com" `
  --password "your_app_password_here" `
  --output-dir "F:\Resumes" `
  --folder "INBOX"
```

### How it identifies resumes

An attachment is treated as a resume if:

- **The filename contains**: `resume`, `cv`, or `curriculum_vitae` (case-insensitive), **or**
- **The file extension is one of**: `.pdf`, `.doc`, `.docx`, `.rtf`, `.odt`

Matching attachments are saved into the output directory; the script avoids overwriting existing files by appending a numeric suffix when necessary.

