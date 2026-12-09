# Smart Placement Cell Portal with AI

Phase 1: architecture, configuration, database models and initialization.
Phase 2: authentication, registration, roles and password management.
Phase 3: student dashboard, profile, skills, projects, certifications, internships and resumes.
Phase 4: companies, job postings, eligibility engine, applications, interviews and officer approvals.
Phase 5: administrator and placement officer dashboards, drives, results, analytics, reports, users, audit log and backups.
Phase 6: real AI integration (Anthropic Claude and Google Gemini): resume analyzer and score, skill gap, job recommendations, career assistant, interview preparation, mock interviews, technical questions and placement readiness.

## One-time setup (Windows, PowerShell)

1. Install Python 3.11 or 3.12 from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** in the installer.
2. Install VS Code from https://code.visualstudio.com/ . In VS Code: File > Open Folder > `smart_placement_portal`. Open a terminal with Ctrl+` (PowerShell).
3. Create and activate a virtual environment:

       python -m venv venv
       venv\Scripts\Activate.ps1

   If PowerShell blocks the script, run once:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and activate again. You should see `(venv)` at the start of the prompt.
4. Install the libraries:

       python -m pip install --upgrade pip
       pip install -r requirements.txt

5. Create your `.env` (generates a secure SECRET_KEY):

       python manage.py init-env

6. Create the database tables and starting reference data:

       python manage.py init-db

7. Create the first administrator (the password is typed hidden, never stored in plain text):

       python manage.py create-admin

8. Run the site and open http://127.0.0.1:5000 :

       python run.py

9. Run the tests:

       python -m pytest -q

   Expected: `189 passed`.

## Accounts and email (Phase 2)

- Students and recruiters register on the website. Verification and password-reset emails need SMTP settings in `.env`.
- No SMTP yet? Either set `REQUIRE_EMAIL_VERIFICATION=false` in `.env` (local testing only) or verify an account by hand:

      python manage.py verify-user --email student@example.com

- Staff accounts are created from the terminal (each asks for a hidden password):

      python manage.py create-admin
      python manage.py create-officer

- Deactivate or reactivate an account: `python manage.py set-active --email someone@example.com --state off` (or `on`).
- Logins: `/login/student`, `/login/recruiter`, `/login/admin` (administrators and placement officers).

## Recruitment module (Phase 4)

How a job reaches students: a recruiter registers a company, the placement cell **verifies** it, the recruiter **publishes** a job, the placement cell **approves** it. Only then do students see it.

- Create a placement officer to do the verifying: `python manage.py create-officer`, then sign in at `/login/admin`.
- Set `SITE_URL` in `.env` to the address people use to open the portal (it is used for links in notification emails).
- Deadline reminders are created by a command you run once a day: `python manage.py send-deadline-reminders`
  To automate it on Windows, create a Task Scheduler task that runs `venv\Scripts\python.exe manage.py send-deadline-reminders` in the project folder every morning.
- Email copies of notifications are sent only when SMTP is configured, and the portal only says "email sent" when the mail server accepted the message.

## Administration and placement management (Phase 5)

- **Roles:** the administrator created with `python manage.py create-admin` is the **super administrator**. A super administrator can create other administrators, change roles and restore backups; a college administrator manages almost everything else; a placement officer handles verification, approvals, drives, results, reports and announcements. The permission table is on the *Role and Permissions* page and lives in `app/utils/permissions.py`.
- **Temporary passwords:** accounts created or reset by an administrator must choose a new password at first login. Passwords are never shown to anyone.
- **Results:** a selection is *provisional* until a placement officer or administrator confirms it. Only confirmed results count in the statistics. By default a student can hold one active placement (change this in System Settings).
- **Daily command:** `python manage.py send-deadline-reminders` also releases scheduled announcements. Schedule it with Windows Task Scheduler (see Phase 4 notes).
- **Backups:** *Database Backup* creates, verifies and downloads backups. Restoring replaces all data and signs everyone out, so stop other work first. `python manage.py backup-db` does the same from the command line.
- **Charts** use Chart.js from the internet; the tables below each chart work offline.

## AI provider setup (Gemini-first)

The default provider is Google Gemini. Set `AI_PROVIDER=gemini` and add your key to `GEMINI_API_KEY` in `.env`. The default model is `gemini-2.5-flash`. Leave `ANTHROPIC_API_KEY` blank; Anthropic is optional and is not needed for the portal's AI features when Gemini is selected. Free-tier availability and quotas depend on the Google AI Studio account and can change. Never commit `.env` or share API keys.

## AI features (Phase 6)

1. In `.env` set `AI_PROVIDER` (`anthropic` or `gemini`) and the matching key. The key stays on the server: it is never put in a page, a response, a log or the database.

       ANTHROPIC_API_KEY=...        ANTHROPIC_MODEL=claude-sonnet-5-5
       GEMINI_API_KEY=...           GEMINI_MODEL=gemini-2.5-flash

   Model names change over time. If the provider says a model is not found, check the provider's official model list and edit the `*_MODEL` line (no code change), then restart.
2. Sign in as administrator > **AI Management**. Press **Test Anthropic / Test Gemini**: it asks the provider whether the key and model are valid without generating text or spending tokens.
3. There you can also switch provider (only to one whose key is present), set the per-student daily limit, switch AI off, and change the resume scoring points (must total 100).
4. Students see an AI notice and must press *I understand and agree* once. It explains that profile and resume text (with contact details removed) is sent to the provider and that requests may use API credits.
5. If AI is off or no key is set, pages say so. Nothing is faked. The skill-match and eligibility figures on *AI Job Recommendations* and the readiness breakdown are calculated by the portal itself and stay available.

How the AI is kept honest: replies must be JSON and are validated; scores are clamped and the totals are added up by the server; resume score evidence must really appear in the resume; resume, job and chat text is sent as untrusted data; mandatory eligibility rules run before and independently of the AI; an unchanged resume or profile reuses the saved result instead of calling the API again.
After copying the Phase 6 files run `python manage.py upgrade-db` once (adds the new tables and one column).

## Upgrading an existing database (Phases 3, 4, 5 and 6)

Phases 3 to 6 add columns and tables, and Phases 4 and 5 rebuild the `jobs`, `applications`, `companies` and `placement_results` tables (SQLite cannot widen a CHECK rule in place; every row is copied across). After copying the new files, run once:

    python manage.py upgrade-db

It makes a backup in `backups/` first, then adds only what is missing. Your students, accounts and settings are not changed. Running it again is safe.
On Windows, if `python` is not recognised, use `py` instead (for example `py manage.py upgrade-db`).

## Student area (Phase 3)

Uploaded files (resumes, photos, certificates, project files) are stored in `instance/uploads/`, outside the public `static` folder, under random names, and are served only to the student who owns them.
Resume text is read with PyPDF2 (PDF) and python-docx (DOCX), so no new libraries are needed. Scanned PDFs have no text layer, so they are stored but cannot be read.

## Useful commands

    python manage.py status      # configuration and table count
    python manage.py backup-db   # timestamped SQLite backup in backups/

## Common errors

| Message | Fix |
|---|---|
| `python is not recognized` | Reinstall Python with "Add to PATH" ticked, then reopen the terminal. |
| `running scripts is disabled` | Run the `Set-ExecutionPolicy` command in step 3. |
| `SECRET_KEY is not set` | Run `python manage.py init-env`. |
| `No module named flask` | The venv is not active. Run `venv\Scripts\Activate.ps1`, then `pip install -r requirements.txt`. |
| `Address already in use` | Another program uses port 5000. Close it or change the port in `run.py`. |
| `.env` changes ignored | Stop the server (Ctrl+C) and start it again. |

## Security notes

- Never commit or share `.env`; it is listed in `.gitignore`.
- Local development is not a production deployment. Real college-wide use needs institutional approval, HTTPS hosting, a managed database and a backup policy (covered in Phase 9).
