# ExamPrep Kenya web app

This is the browser client for the existing FastAPI backend. Android and web use the same API, PostgreSQL database, JWT accounts and private Supabase Storage bucket.

## Run locally

From this directory:

    npm install
    npm run dev

Set VITE_API_BASE_URL to the HTTPS URL of the deployed FastAPI service (or http://localhost:8000 for local development).

## Deploy on Vercel

Create a separate Vercel project linked to this same GitHub repository and set its Root Directory to web. Set the build command to npm run build, output directory to dist, and add:

- VITE_API_BASE_URL = the public HTTPS URL of the ExamPrep FastAPI deployment

On the API Vercel project, set CORS_ORIGINS to include the web app's production domain and any preview domains that need access. Keep SUPABASE_SECRET_KEY, DATABASE_URL, and JWT_SECRET only in the backend project; never add them to the web app.

The web app supports student assignment submissions with file attachments, teacher assignment creation and grading, study-material upload/download, and administrator user-role/course visibility. Backend permissions remain authoritative.
