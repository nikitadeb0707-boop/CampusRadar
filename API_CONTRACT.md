# CampusRadar v1.0 — Frontend API Contract

This document defines the HTTP API contract and integration details for the **CampusRadar v1.0** backend (`FastAPI` + `Supabase`).

---

## 1. Base URL & Interactive Docs

| Environment | Base URL |
|---|---|
| Local Development | `http://127.0.0.1:8000` (or `http://localhost:8000`) |

- **Swagger UI**: `GET /docs`
- **ReDoc**: `GET /redoc`
- **OpenAPI Schema**: `GET /openapi.json`

All request and response bodies use `application/json` (UTF-8).

---

## 2. CORS & Headers

Configured in [`backend/app/main.py`](backend/app/main.py):

- **Allowed Methods**: `GET`, `POST`, `OPTIONS`
- **Allowed Headers**: `Content-Type`, `Accept`, `Authorization`
- **Allowed Origins**: Controlled by `CORS_ORIGINS` env var (defaults to `*`).
- **Credentials**: `allow_credentials` is `false` when `CORS_ORIGINS` contains `*`, and `true` when explicit origins are configured.
  > **Frontend Note:** Do not set `credentials: "include"` (or `withCredentials: true`) in `fetch`/`axios` unless `CORS_ORIGINS` is explicitly set to your frontend origin (e.g., `http://localhost:5173`).

---

## 3. Error Response Format

The backend uses standard FastAPI error shapes:

1. **Application / HTTP Errors (`401`, `403`, `409`, `429`, `500`, `503`)**:
   ```json
   {
     "detail": "Human-readable error message"
   }
   ```

2. **Request Validation Errors (`422 Unprocessable Entity`)**:
   - Note: Some `422` errors from Supabase Auth (e.g. weak password) return `{ "detail": "..." }` as a string, while Pydantic/FastAPI validation errors return an array:
   ```json
   {
     "detail": [
       {
         "type": "string_too_short",
         "loc": ["body", "password"],
         "msg": "String should have at least 8 characters",
         "input": "123"
       }
     ]
   }
   ```
   > **Frontend Note:** Always check whether `error.detail` is a `string` or an `Array` when displaying error messages.

---

## 4. TypeScript Types

```ts
export type EventCategory = "hackathon" | "internship" | "quiz";

export interface EventItem {
  id: string; // UUID
  title: string;
  category: EventCategory | string;
  description: string | null;
  organizer: string | null;
  deadline: string | null; // ISO 8601 UTC datetime, null = no deadline
  event_date: string | null; // ISO 8601 UTC datetime
  registration_url: string | null;
  source_platform: string | null;
}

export interface UserProfile {
  id: string; // UUID
  email: string;
  full_name: string | null;
  college: string | null;
  grad_year: number | null;
  role: string | null; // e.g. "student"
}

export interface LoginRequest {
  email: string;
  password: string; // min 8 chars
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: UserProfile;
}

export interface SignupRequest {
  email: string;
  password: string; // min 8 chars
  full_name: string; // non-empty after trim
  college?: string | null;
  grad_year?: number | null;
}

/** Returned with HTTP 201 when email confirmation is disabled */
export interface SignupSuccessResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  user: UserProfile;
}

/** Returned with HTTP 202 when email confirmation is enabled */
export interface SignupPendingResponse {
  message: string;
}

export interface ApiErrorDetailItem {
  type: string;
  loc: (string | number)[];
  msg: string;
  input?: unknown;
}

export interface ApiErrorResponse {
  detail: string | ApiErrorDetailItem[];
}
```

---

## 5. Endpoints

### 5.1 `GET /events` — List Active Events

Fetches active, non-expired campus events with optional category and search filtering.

- **Auth**: Public (no `Authorization` header needed)

#### Query Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `category` | `string` | No | Case-insensitive exact match (trimmed). Allowed values: `hackathon`, `internship`, `quiz`. |
| `search` | `string` | No | Minimum length `1`, cannot be whitespace-only. Case-insensitive substring match against `title` and `description`. |

#### Backend Filtering & Sorting Rules
- Always returns only events where `is_active = true` AND `(deadline IS NULL OR deadline >= NOW() UTC)`.
- Sorted by `deadline ASC NULLS LAST`, then `id ASC`.
- SQL `ILIKE` wildcards (`%`, `_`, `\`) in `search` are escaped server-side and matched literally.

#### Example Request
```http
GET /events?category=hackathon&search=AI HTTP/1.1
```

#### Responses

- **`200 OK`** — `EventItem[]`
  ```json
  [
    {
      "id": "11111111-1111-1111-1111-111111111111",
      "title": "AI Hackathon",
      "category": "hackathon",
      "description": "Build an AI-powered application",
      "organizer": "Example Organization",
      "deadline": "2026-12-28T18:14:08+00:00",
      "event_date": null,
      "registration_url": "https://example.com/register",
      "source_platform": "devfolio"
    }
  ]
  ```
  Returns `[]` if no events match.

- **`422 Unprocessable Entity`** — Invalid `category` (not one of `hackathon`, `internship`, `quiz`) or blank `search` (e.g., `?search=%20%20`).
- **`500 Internal Server Error`** — `{ "detail": "Failed to fetch events." }`

---

### 5.2 `POST /login` — Student Login

Authenticates a student via Supabase Auth and verifies that their `profiles` row exists and is active.

- **Auth**: Public

#### Request Body (`application/json`)

| Field | Type | Required | Validation / Normalization |
|---|---|---|---|
| `email` | `string` | Yes | Trimmed and lowercased; must be a valid email format. |
| `password` | `string` | Yes | Minimum 8 characters; passed unmodified to Supabase Auth. |

```json
{
  "email": "student@srmist.edu.in",
  "password": "yourpassword123"
}
```

#### Responses

- **`200 OK`** — `LoginResponse`
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer",
    "user": {
      "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "email": "student@srmist.edu.in",
      "full_name": "Student Name",
      "college": "SRM KTR",
      "grad_year": 2028,
      "role": "student"
    }
  }
  ```

- **`401 Unauthorized`** — Invalid credentials or missing session:
  ```json
  { "detail": "Invalid email or password" }
  ```
- **`403 Forbidden`** — Authenticated in Supabase Auth, but profile is missing or deactivated:
  - `{ "detail": "Account profile not found." }`
  - `{ "detail": "Account is inactive." }`
- **`422 Unprocessable Entity`** — Invalid email format or password shorter than 8 characters.
- **`503 Service Unavailable`** — `{ "detail": "Authentication service unavailable." }`

---

### 5.3 `POST /signup` — Student Registration

Registers a new student account in Supabase Auth. A PostgreSQL trigger (`on_auth_user_created`) automatically creates the corresponding row in `public.profiles` with `role = 'student'` and `is_active = true`.

- **Auth**: Public

#### Request Body (`application/json`)

| Field | Type | Required | Validation / Normalization |
|---|---|---|---|
| `email` | `string` | Yes | Trimmed and lowercased; must be a valid email format. |
| `password` | `string` | Yes | Minimum 8 characters; passed unmodified to Supabase Auth. |
| `full_name` | `string` | Yes | Trimmed; must be non-empty. |
| `college` | `string \| null` | No | Trimmed; empty/whitespace string is normalized to `null`. |
| `grad_year` | `integer \| null` | No | Integer (booleans rejected). |

```json
{
  "email": "student@srmist.edu.in",
  "password": "yourpassword123",
  "full_name": "Student Name",
  "college": "SRM KTR",
  "grad_year": 2028
}
```

#### Responses

> **Important:** `POST /signup` can return **either `201` or `202`** depending on whether email confirmation is enabled in the Supabase project settings.

- **`201 Created`** — Email confirmation **disabled** (immediate session):
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "refresh_token": "v1.MR...",
    "token_type": "bearer",
    "user": {
      "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "email": "student@srmist.edu.in",
      "full_name": "Student Name",
      "college": "SRM KTR",
      "grad_year": 2028,
      "role": "student"
    }
  }
  ```

- **`202 Accepted`** — Email confirmation **enabled** (user must verify email before logging in):
  ```json
  {
    "message": "Signup successful. Please confirm your email before logging in."
  }
  ```

- **`409 Conflict`** — `{ "detail": "Email is already registered." }`
- **`422 Unprocessable Entity`** — Validation error (array `detail`) or Supabase rejection (string `detail`):
  - `{ "detail": "Password does not meet security requirements." }`
  - `{ "detail": "Email address is invalid or not allowed." }`
  - `{ "detail": "Invalid signup request." }`
- **`429 Too Many Requests`** — `{ "detail": "Too many signup attempts. Please try again later." }`
- **`500 Internal Server Error`** — `{ "detail": "Account profile not found." }` (indicates DB profile trigger is missing/misconfigured).
- **`503 Service Unavailable`** —
  - `{ "detail": "Signups are currently disabled." }`
  - `{ "detail": "Authentication service unavailable." }`

---

## 6. Frontend Integration Notes & Current Limitations (v1.0)

1. **No Session Management Endpoints Yet**:
   - There are currently no `GET /me`, `POST /refresh`, or `POST /logout` endpoints in the backend.
   - Store `access_token` and `user` in client state/storage after `POST /login` (`200`) or `POST /signup` (`201`).
   - Note that `POST /login` returns `access_token` only, while `POST /signup` (`201`) returns both `access_token` and `refresh_token`.
2. **Handling `POST /signup` Status Codes**:
   - Check `res.status === 201` to log the user in immediately and store `access_token`/`user`.
   - Check `res.status === 202` to show a "Check your email to confirm your account" screen and redirect to login.
3. **Event Dates & Nullables**:
   - `deadline`, `event_date`, `description`, `organizer`, `registration_url`, and `source_platform` can all be `null`.
   - `deadline: null` means the event has no deadline (open-ended) and will appear at the end of the list (`NULLS LAST`).
   - `registration_url` may be `null`; disable or hide the "Register" CTA when absent.
4. **Future Protected Endpoints**:
   - When authenticated endpoints are added, pass the token as:
     ```http
     Authorization: Bearer <access_token>
     ```
