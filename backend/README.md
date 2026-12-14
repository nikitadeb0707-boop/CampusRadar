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

## Required Supabase Permissions / RLS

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
