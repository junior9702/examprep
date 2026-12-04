# Examprep Kenya

Android Jetpack Compose application with a FastAPI backend, SQLAlchemy database, JWT authentication, role-based management, quizzes, assignments, parent performance reporting, and PayHero M-Pesa subscription payments.

## Project layout

- `app/` — Android application (Kotlin, Jetpack Compose, Room)
- `backend/app/` — FastAPI application package
- `create_admin.py` — interactive first-administrator bootstrap script
- `test_management_batch.py` — existing backend management API test batch
- `.env.example` — backend configuration template; copy to `backend/.env` and fill in private values

## Backend setup on Windows

From the `backend` directory:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a long random `JWT_SECRET` in `.env`. Keep `.env` out of Git and never copy PayHero credentials into Android source code.

Start the API:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

API health: `http://127.0.0.1:8000/health`
API documentation: `http://127.0.0.1:8000/docs`

Create the first administrator in a second terminal, from `backend`:

```powershell
.\.venv\Scripts\Activate.ps1
python create_admin.py
```

## Android networking

`ApiConfig.kt` currently uses `http://10.0.2.2:8000`, which reaches the Windows host from the Android Emulator. For a physical phone, replace this with the Windows computer's LAN IPv4 address (both devices must be on the same network), and allow inbound TCP port 8000 in Windows Firewall for the private network only.

The manifest currently permits cleartext HTTP for local development. For production, deploy the API behind HTTPS and disable cleartext traffic.

## PayHero configuration

PayHero is called only by the FastAPI backend. Configure these environment variables in `backend/.env`:

- `PAYHERO_BASIC_TOKEN` — Basic Authorization token from PayHero API Keys
- `PAYHERO_CHANNEL_ID` — the M-Pesa payment channel ID from PayHero
- `PAYHERO_PUBLIC_BASE_URL` — public HTTPS base URL of this backend
- `PAYHERO_CALLBACK_TOKEN` — long random callback-path secret
- `PAYHERO_API_BASE_URL` — defaults to `https://backend.payhero.co.ke`

The callback URL sent to PayHero is assembled as:

`{PAYHERO_PUBLIC_BASE_URL}/api/payments/payhero/callback/{PAYHERO_CALLBACK_TOKEN}`

The callback URL must be publicly reachable over HTTPS. Do not use localhost for the live callback. The callback secret is a bearer secret: keep it private, do not log it, and rotate it if exposed.

The backend creates Monthly (30 days), Quarterly (90 days), and Annual (365 days) plans as disabled, zero-price records on first startup. An administrator must set each KES price and enable the plan in the Android administrator dashboard before students can purchase it.

Payment lifecycle:

1. Student selects an enabled plan and enters an M-Pesa number.
2. Backend creates a pending payment record and sends PayHero an STK Push request.
3. `QUEUED` means only that PayHero accepted/queued the prompt; it is not proof of payment.
4. Callback amount, external reference and checkout request ID are checked.
5. Backend independently checks PayHero transaction status and activates a subscription only when the provider reports `SUCCESS`.
6. Student can refresh the payment status from the app.

The subscription and payment records are created by SQLAlchemy `create_all` on startup. Existing tables are not altered by `create_all`; this addition creates new tables only. Use Alembic migrations before production schema evolution.

## Supabase database and file storage

Configure these environment variables in Vercel for Production, Preview and Development:

- `DATABASE_URL` — Supabase PostgreSQL connection string.
- `SUPABASE_URL` — Supabase Project URL (for example, `https://your-project.supabase.co`).
- `SUPABASE_SECRET_KEY` (or the existing `SUPABASE_SERVICE_ROLE_KEY` name) — server-only Supabase secret API key. Never expose it in Android code or commit it to Git.
- `SUPABASE_STORAGE_BUCKET` — private bucket name; this project uses `examprep-files`.

The private bucket must already exist. The FastAPI API uses the secret key only on the server to upload files and create 10-minute signed download URLs. The Android app never receives the secret key.

File API:

- `POST /api/files/create-upload` — authenticated request for a one-time upload URL. Use `purpose=study_material` for teacher/administrator PDFs and images, or `purpose=assignment_attachment` with `assignment_id` for assignment files.
- The Android app uploads file bytes directly to Supabase using that temporary URL, avoiding Vercel request-body limits.
- `POST /api/files/{file_id}/complete` — verifies the uploaded object and makes its metadata visible.
- `GET /api/files` — list files the signed-in user is allowed to access. Optional filters: `purpose`, `course_id`, `assignment_id`.
- `GET /api/files/{file_id}/signed-url` — create a private download URL valid for 10 minutes.

Accepted file types: PDF, JPG/JPEG, PNG and WEBP. Maximum size: 20 MB per file. PostgreSQL stores file metadata; the file bytes are stored in Supabase Storage. The app's existing JWT authentication and role checks protect these endpoints.

## Backend tests

From `backend` with the virtual environment activated:

```powershell
python test_management_batch.py
```

Do not test live STK Push against an unconfigured or production account. PayHero credentials, channel ID, public HTTPS callback and service-wallet credit are required for a real payment test. Verify the account's test-credit options with PayHero before live testing.

## Important deployment checklist

- Replace the development JWT secret with a long random secret.
- Use PostgreSQL for production and configure database backups.
- Serve the API and callback over HTTPS.
- Add Alembic migrations, rate limiting, monitoring, audit logs and password reset before public launch.
- Restrict CORS to the real web origins if a web admin is added.
- Store PayHero credentials only in backend environment variables or a secrets manager.
- Test callback delivery and transaction-status confirmation before enabling paid plans.
