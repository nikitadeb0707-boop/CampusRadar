# CampusRadar v1.0 Backend

FastAPI backend for CampusRadar v1.0 providing public event discovery (`GET /events`) and student authentication (`POST /login`) backed by Supabase Auth and PostgreSQL.

## Local Setup

1. Navigate to the backend directory:
   ```bash
   cd CampusRadar/backend
   ```

2. Create/activate the virtual environment and install dependencies:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Set the following values in `.env`:
   - `SUPABASE_URL`: Your Supabase project URL.
   - `SUPABASE_ANON_KEY`: Your Supabase anon/publishable key (also falls back to `SUPABASE_KEY` if set).
   - `SUPABASE_SERVICE_ROLE_KEY`: Optional; not required for `GET /events` or `POST /login` when RLS is configured as documented below. Never expose this key in responses or logs.
   - `SUPABASE_EVENTS_TABLE`: Table name for events (defaults to `events`).
   - `CORS_ORIGINS`: Comma-separated allowed origins (defaults to `*`).

4. Run the development server:
   ```bash
   uvicorn app.main:app --reload
   ```
   Interactive API docs are available at `http://127.0.0.1:8000/docs`.

## Running Tests

```bash
cd CampusRadar/backend
venv/bin/python -m pytest -v
```

## Endpoints

### `GET /events`
- **Auth**: Public
- **Query Parameters**:
  - `category` (optional): `hackathon`, `internship`, or `quiz` (case-insensitive exact match; invalid values return `422`).
  - `search` (optional): Non-empty substring (min length 1) matched case-insensitively (`ILIKE`) against `title` and `description`.
- **Behavior**: Always filters `is_active = true` and `(deadline IS NULL OR deadline >= NOW() UTC)`, sorted by `deadline ASC NULLS LAST`.

### `POST /login`
- **Auth**: Public
- **Request Body**: `{ "email": "student@example.com", "password": "password123" }`
  - `email` is trimmed and lowercased; `password` must be at least 8 characters and is passed unmodified to Supabase Auth (`sign_in_with_password`).
- **Behavior**: Verifies credentials via Supabase Auth, then queries `profiles` using the authenticated user's UUID and JWT, requiring `is_active = true`.
- **Responses**:
  - `200`: `{ "access_token": "...", "token_type": "bearer", "user": { ... } }`
  - `401`: `Invalid email or password`
  - `403`: Missing or inactive profile
  - `422`: Validation error
  - `503`: Supabase service unavailable

### `POST /signup`
- **Auth**: Public
- **Request Body**: `{ "email": "student@srmist.edu.in", "password": "yourpassword123", "full_name": "Student Name", "college": "SRM KTR", "grad_year": 2028 }`
  - `email` is trimmed and lowercased; `full_name` (required, non-empty) and `college` (optional) are trimmed; `grad_year` (optional integer) is validated; `password` must be at least 8 characters and is passed unmodified to Supabase Auth (`sign_up`).
- **Behavior**: Calls `supabase.auth.sign_up()` with student metadata in `options.data`. A PostgreSQL `AFTER INSERT` trigger on `auth.users` (`supabase/migrations/001_create_profile_trigger.sql`) creates the corresponding row in `public.profiles` with `role = 'student'` and `is_active = true`.
- **Responses**:
  - `201`: Email confirmation disabled (session returned) — `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": { ... } }`
  - `202`: Email confirmation enabled (no session returned) — `{ "message": "Signup successful. Please confirm your email before logging in." }`
  - `409`: `Email is already registered.`
  - `422`: Validation error
  - `500`: Profile missing after successful signup (e.g., trigger not installed)
  - `503`: Supabase service unavailable

## Required Supabase Setup & RLS

1. **Profile Creation Trigger**: Run [`supabase/migrations/001_create_profile_trigger.sql`](supabase/migrations/001_create_profile_trigger.sql) manually in the Supabase SQL Editor (rollback script: [`supabase/migrations/001_create_profile_trigger_rollback.sql`](supabase/migrations/001_create_profile_trigger_rollback.sql)).
2. **Supabase Auth Settings**:
   - Ensure Email provider signup is enabled in **Authentication → Providers → Email**.
   - Configure **Confirm email** according to whether you want immediate sessions (`201`) or email verification (`202`).
3. **RLS Policies**:

- **`events` table**: Allow public `SELECT` for `anon` (and `authenticated`) roles on active events:
  ```sql
  CREATE POLICY "Public read active events"
  ON public.events FOR SELECT
  USING (is_active = true);
  ```
- **`profiles` table**: Allow authenticated users to read their own profile row using the JWT returned by `sign_in_with_password`:
  ```sql
  CREATE POLICY "Users can read own profile"
  ON public.profiles FOR SELECT
  TO authenticated
  USING (auth.uid() = id);
  ```
