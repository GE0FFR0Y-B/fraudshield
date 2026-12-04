# FraudShield — User Guide

*Decision-support platform for suspicious transaction detection — version 1.0*

> **Before you start.** FraudShield **helps prioritise** transactions to review. A high score is **never proof of fraud**: it signals a risk. Every decision is made by a person.
> The data shipped with the project is **synthetic** (made up): no real data is used.

## Contents

1. [Starting the application](#1-starting-the-application)
2. [Signing in and demo accounts](#2-signing-in)
3. [Switching language (French / English)](#3-switching-language)
4. [Roles and permissions](#4-roles-and-permissions)
5. [Screen tour](#5-screen-tour)
6. [Step-by-step workflows](#6-step-by-step-workflows)
7. [Understanding a score](#7-understanding-a-score)
8. [Exports and reports](#8-exports-and-reports)
9. [FAQ and troubleshooting](#9-faq-and-troubleshooting)
10. [Glossary](#10-glossary)

---

## 1. Starting the application

Three ways to run FraudShield. **Pick option A if you are new.**

### Option A — Simple launch, no Docker (recommended for trying it out)

**Requirements:** Python 3.11 or newer (<https://www.python.org/downloads/>). On Windows tick *“Add Python to PATH”* during installation. Node.js is **not** required: the interface is already built in `frontend/dist`.

1. Unzip the archive.
2. **Windows:** double-click `scripts\run_local.bat`. **Linux / macOS:** open a terminal in the folder and run `bash scripts/run_local.sh`.
3. Wait: on first launch, component installation (1–3 minutes) then database and demo-data creation (about 30–60 seconds) are automatic. Wait for `Uvicorn running on http://127.0.0.1:8000`.
4. Open your browser at **<http://localhost:8000>**.
5. To stop: `Ctrl + C` in the black window.

Your data lives in `backend/data/fraudshield.db`. To start from scratch, stop the app and delete that file.

### Option B — Docker (PostgreSQL included)

1. Install Docker Desktop.
2. Copy `.env.example` to `.env` and edit `SECRET_KEY` (at least 32 random characters) and `POSTGRES_PASSWORD`.
3. In the project folder: `docker compose up --build`.
4. Open **<http://localhost:8080>**.

### Option C — Developer mode (Node.js 20+ and Python)

Terminal 1: `cd backend && SEED_DEMO_DATA=true uvicorn app.main:app --reload`
Terminal 2: `cd frontend && npm install && npm run dev`, then open <http://localhost:5173>.

---

## 2. Signing in

![Sign-in screen](docs/screenshots/01_connexion.png)

Enter your **email or username** and **password**, then *Sign in*.

**Demo accounts** (password for all: `FraudShield#2026`):

| Role | Email | Username |
|---|---|---|
| Administrator | `admin@fraudshield.local` | `admin` |
| Fraud analyst | `analyste@fraudshield.local` | `analyste` |
| Fraud analyst (2) | `analyste2@fraudshield.local` | `analyste2` |
| Supervisor | `superviseur@fraudshield.local` | `superviseur` |
| Auditor | `auditeur@fraudshield.local` | `auditeur` |

> ⚠️ These accounts are for demonstration only. **Never keep them in production** (see the administrator guide).

**Sign-in security**

- After **5 consecutive failures** the account is locked for **15 minutes**.
- Your session expires after a period of **inactivity** (30 minutes by default, adjustable by the administrator). It extends automatically while you work.
- **Forgot your password?** Use the link under the form and enter your email. If no email server is configured (the demo case), the reset link is written in the server logs (the black window) — see the administrator guide.
- Passwords: at least 10 characters with upper case, lower case and a digit.

---

## 3. Switching language

The application is available in **French** and **English**.

- Click **FR** or **EN** at the top right (also on the sign-in screen). The change is **instant**, with no reload and nothing lost.
- Your choice is **remembered** on your device and, once signed in, on your account: next time the app opens in your language.
- Translated: menus, buttons, error messages, date and number formats, rule names, score explanations, audit log and the **PDF report** (it follows the language active at export time).
- A new user can be given a default language when the account is created (Administration → Users).

---

## 4. Roles and permissions

Each account has one or more roles. The app only shows permitted screens, and **the server refuses** any forbidden action anyway (even through direct API access).

| Feature | Analyst | Supervisor | Auditor | Admin |
|---|:-:|:-:|:-:|:-:|
| Dashboard | ✅ | ✅ | ✅ | ✅ |
| View transactions and alerts | ✅ | ✅ | ✅ (references masked) | ✅ (read) |
| Import a CSV file | ✅ | ✅ | — | ✅ |
| Take charge of, comment on, conclude an alert | ✅ | ✅ | — | — |
| Assign to another analyst, reopen, close a confirmed fraud | — | ✅ | — | — |
| Export reports (PDF/CSV) | — | ✅ | ✅ | ✅ |
| Audit log | — | — | ✅ | ✅ |
| Rules, thresholds, users | — | read (rules, thresholds) | — | ✅ |
| ML models: approve | — | ✅ | — | ✅ |
| ML models: activate / roll back | — | — | — | ✅ |

*Separation of duties:* the administrator configures the platform but does not handle alerts; the auditor is read-only.

---

## 5. Screen tour

The left menu (☰ button on phones) opens the screens. At the top: the **FR / EN** switch, your name and *Sign out*.

### 5.1 Dashboard

![Dashboard](docs/screenshots/02_tableau_de_bord.png)

- **Period** (7, 30 or 90 days) at the top right.
- **Indicator strip:** transactions analysed, alerts created, alert rate, open alerts, **overdue alerts** (red), treatment rate, average time to take charge and to close.
- **Daily trend:** transactions (line), alerts created and closed (bars).
- **Risk levels**, **alerts by status**, **by channel**, **analyst decisions** (fraud confirmed / not confirmed, estimated false-positive share).
- **Active model:** version, precision, recall, F1 and PR-AUC computed on the period's *labelled* transactions.
- **Priority alerts** (click to open) and **recent activity** (if your rights allow).

### 5.2 Transactions

![Transactions](docs/screenshots/05_transactions.png)

Paginated, sortable (click a column header) and filterable list: search (ID or account), channel, risk level, status, dates, amounts. Click a row for the **detail**, which clearly separates:

1. **Raw data** (what was imported),
2. **Computed features** (derived from the account's history),
3. **Model result** (score, triggered rules, model factors, versions used).

You can **recompute the score** (the new score is added to the history; the old one is kept).

### 5.3 Import data

![Import preview](docs/screenshots/06_import_apercu.png)

See the detailed workflow in §6.1.

### 5.4 Alert centre

![Alert centre](docs/screenshots/03_centre_alertes.png)

Queue of transactions whose score exceeds the alert threshold (60 by default). Tabs **To handle / Concluded / Closed / All**, filters (priority, my alerts, unassigned, overdue). Sorted by descending score by default. **Take charge** starts handling in one click.

### 5.5 Alert detail

![Alert detail](docs/screenshots/04_detail_alerte.png)

- **Score dial** (0–100) with risk-threshold marks.
- **“Why this alert?”**: triggered rules and model factors (see §7).
- **Actions** (according to your rights), **comments**, and a full time-stamped **history**.

### 5.6 Investigations

Two tabs: **In progress** (assigned cases sorted by due date) and **Conclusions** (recorded decisions with reason and validation).

### 5.7 Reports

PDF summary, alerts CSV (with filters) and audit-log CSV (if allowed).

### 5.8 Administration (according to rights)

Tabs **Users**, **Rules**, **Settings**, **ML models**, **Audit**. Details in the *administrator guide*.

![ML models in English](docs/screenshots/07_admin_models_en.png)

### 5.9 My profile

Edit your name, **change your password**, view your permissions.

### 5.10 On a phone

The interface adapts to small screens (☰ menu, scrollable tables).

![Mobile view](docs/screenshots/08_mobile.png)

---

## 6. Step-by-step workflows

### 6.1 Import and analyse a batch (analyst, supervisor, admin)

1. Menu **Import data**.
2. Click *Choose a file* (or drop it): try `ml/data/sample_import.csv` (165 rows, 6 deliberately invalid).
3. Click **Preview and check**: **nothing is saved**. You see valid/rejected counts, the first 10 rows and the error list (row, field, explanation).
4. Click **Import and analyse**. The result shows: accepted, rejected, analysed, alerts created.
5. If rows were rejected, **Download the error report (CSV)**, fix the source file and re-import **only the corrected rows** (rows already accepted would be refused as duplicates).
6. **See alerts** to handle the new alerts.

**Expected format** (UTF-8 CSV, separator `,` `;` tab or `|`, 5 MB max):

| Column | Required | Example / rule |
|---|:-:|---|
| `transaction_id` | ✅ | `TXN-000123` — unique (letters, digits, `. _ : -`) |
| `transaction_timestamp` | ✅ | `2026-11-01T14:30:00Z` (ISO 8601; no zone = UTC); not in the future |
| `amount` | ✅ | `12500.50` — strictly positive |
| `currency` | ✅ | `XOF`, `EUR`… (3-letter ISO code) |
| `channel` | ✅ | `web`, `mobile`, `pos`, `atm`, `transfer`, `api` |
| `account_ref` | recommended | `ACC-12345` — **pseudonymised identifier**, never a real number |
| `merchant_category` | no | `retail`, `services`, `food`, `travel`, `electronics`, `utilities`, `other` |
| `country_code` | no | `BJ` |
| `device_ref` | no | `DEV-9876` (pseudonymised) |
| `label_fraud` | no | `true/false/1/0/yes/no` — known label (only used for performance indicators) |

**Possible rejections:** amount ≤ 0 or unreadable, invalid or future date, unknown currency, unknown channel, ID already present (in the file or in the database), missing required column (the whole file is then refused). A file that is not CSV text (image, PDF, archive, executable…) is refused.

### 6.2 Handle an alert (analyst)

1. **Alert centre** → open an alert (or *Take charge* from the list).
2. Read **“Why this alert?”** and review the transaction (*View transaction* link).
3. Click **Take charge** then, if needed, **Put on hold** (e.g. waiting for the customer) / **Resume**. You can **Release** the alert so another analyst handles it.
4. Add **comments** for traceability.
5. **Conclude the investigation:** choose *Fraud confirmed* or *Fraud not confirmed* and enter the **closure reason (mandatory)**.
6. **Close the alert:**
   - *not confirmed* → you can close it yourself;
   - *confirmed* → **supervisor validation** required (four-eyes check).
7. A closed alert is **never deleted**. A **supervisor** can **reopen** it with a reason; reopening is logged.

**Statuses:** New → Assigned → In progress ⇄ Pending → Confirmed / Not confirmed → Closed.

**Deadlines (SLA):** each alert has a **due date** (4 h for *critical*, 24 h for *high*, adjustable). Once exceeded the alert becomes **overdue** (shown in red) and is **escalated** automatically (visible in the history and dashboard).

### 6.3 Supervise (supervisor)

- Filter *Unassigned* or *Overdue* in the Alert centre; **assign** an alert from its detail (*Assign to*).
- Validate **confirmed frauds** by closing concluded alerts.
- Use *Reports* to export the summary.
- You can **approve** a candidate model (Administration → ML models); activation stays with the administrator.

### 6.4 Audit (auditor)

- *Administration → Audit*: filter by action or actor; **Verify log integrity** checks that no past entry was altered (hash chaining).
- Account and device references are **masked** (`ACC-•••12`) for your role.

---

## 7. Understanding a score

The **risk score (0–100)** combines two sources:

1. **Explicit business rules** (e.g. “abnormal frequency within 1 hour”, “amount far above the account's habits”). Each triggered rule adds its *weight*. Rules are listed with the observed values.
2. **A Machine Learning model** (Random Forest, version shown) that estimates, from features computed on the account history, how much the operation resembles known fraud cases. The **factors** shown are the feature groups that raised the score most (value in points).

**Aggregation:** `score = min(100, max(rules, model) + 0.25 × min(rules, model))`. If the model is disabled or unavailable, **rules alone** are used (controlled degradation).

**Levels** (initial demo thresholds, adjustable): Low < 30 ≤ Moderate < 60 ≤ High < 80 ≤ Critical. An alert is created from **60**.

**Traceability:** every score keeps the **model version** (e.g. `v1.0.0`) and the **rules version** (e.g. `rv1`); recomputing a score adds one, the old one stays visible.

**Keep in mind**

- A high score = **a risk to review**, not proof. A low score is not a guarantee.
- The supplied model was trained on **synthetic data**; the displayed performance does not predict real-world results.
- The factors explain *the calculation*, not *the real cause* of a fraud.
- No sensitive personal criteria (origin, gender, religion…) are used.

---

## 8. Exports and reports

*(Supervisor, auditor, admin)* **Reports** menu:

- **Summary report (PDF)** — in the **active language** (FR or EN), with period, author, generation date, indicators and a warning about score usage.
- **Alerts (CSV)** — by chosen period, status and priority.
- **Audit log (CSV)** — auditor/admin.

In CSV files, any cell starting with `=`, `+`, `-` or `@` is prefixed with an apostrophe to stop formulas from running in Excel (*CSV injection*). Every export is recorded in the audit log.

---

## 9. FAQ and troubleshooting

**The page does not open at localhost:8000.** Check that the black window shows `Uvicorn running…`. On first launch wait for demo-data creation to finish. If port 8000 is busy, close the other program.

**“python is not recognised” (Windows).** Reinstall Python ticking *Add Python to PATH*, or use `py -3` instead of `python`.

**I forgot my password.** Use *Forgot your password?*; without an email server, ask the administrator to reset it (Administration → Users → *Reset*). In the demo, the link is visible in the black window.

**“Account temporarily locked”.** Wait 15 minutes or ask the administrator to re-enable it.

**My import is refused: “Required columns missing”.** Check the file's first line: `transaction_id,transaction_timestamp,amount,currency,channel` must exist (no typos). Save as **UTF-8 CSV** from Excel (*CSV UTF-8 (comma delimited)*).

**All my rows say “Transaction already recorded”.** This file (or these IDs) was already imported: each `transaction_id` must be unique.

**Why no alert after my import?** No score reached the alert threshold (60). Check *Transactions* to see scores, or ask the administrator to adjust the threshold.

**The app is in English but I want French.** Click **FR** at the top right; the choice is remembered.

**I do not see the “Administration” / “Reports” menu.** Your role does not allow it — this is expected. Contact the administrator if you think you need these rights.

**My screen says “Your session has expired”.** Inactivity period exceeded: sign in again.

---

## 10. Glossary

| Term | Meaning |
|---|---|
| **Risk score** | A 0–100 rating of how suspicious a transaction is. |
| **Alert** | A transaction whose score exceeds the threshold: it must be reviewed. |
| **False positive** | An alert for an operation that turns out to be legitimate. |
| **False negative** | A fraud that was not detected. |
| **Precision** | Among alerts, the share that are real frauds. |
| **Recall** | Among real frauds, the share detected. |
| **PR-AUC** | Quality measure suited to highly imbalanced data (1 = perfect). |
| **Pseudonymisation** | Replacing real identifiers with codes (e.g. `ACC-12345`). |
| **SLA / due date** | Target handling time for an alert. |
| **Escalation** | Automatic flag on an alert whose due date has passed. |
| **Candidate / active model** | ML model version awaiting approval / used in production. |
| **Drift** | Data change that degrades a model's performance. |
