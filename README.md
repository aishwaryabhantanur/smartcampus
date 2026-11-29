# Smart Campus and AI assisted Academic Resource & Student Support Platform

Smart Campus is a Flask and MySQL academic resource and student support project.
Students can share and find learning materials, request missing resources, and
help fill topic-level resource gaps. Administrators manage subjects and topics,
review uploads, and support the resource library.

## Project tree

```text
.
|-- .env
|-- .env.example
|-- .gitignore
|-- README.md
|-- app.py
|-- auth.py
|-- auth_routes.py
|-- admin_routes.py
|-- academic_routes.py
|-- engagement_routes.py
|-- engagement_utils.py
|-- gap_routes.py
|-- request_routes.py
|-- phase5_routes.py
|-- smart_features.py
|-- migrations/
|   |-- academic_updates.sql
|   |-- analysis_and_planner.sql
|   `-- fifth_semester_subjects.sql
|-- config.py
|-- db.py
|-- main.py
|-- requirements.txt
|-- routes.py
|-- run.py
|-- resource_routes.py
|-- tests/
|   |-- test_academic_updates.py
|   |-- test_auth_and_gaps.py
|   `-- test_smart_features.py
|-- schema.sql
|-- seed.sql
|-- static/
|   |-- app.js
|   `-- style.css
`-- templates/
    |-- base.html
    |-- home.html
    |-- notifications.html
    |-- admin/
    |   |-- academic_updates.html
    |   |-- analytics.html
    |   |-- requests.html
    |   |-- pending_resources.html
    |   `-- subjects.html
    |-- auth/
    |   |-- admin_dashboard.html
    |   |-- admin_login.html
    |   |-- dashboard.html
    |   |-- login.html
    |   |-- register.html
    |   |-- student_dashboard.html
    |   `-- student_login.html
    |-- academic_updates.html
    |-- errors/
    |   |-- 400.html
    |   |-- 403.html
    |   |-- 404.html
    |   |-- 413.html
    |   `-- 500.html
    |-- gaps/
    |   |-- index.html
    |   `-- topic.html
    |-- requests/
    |   `-- board.html
    |-- resources/
    |   |-- detail.html
    |   |-- list.html
    |   `-- upload.html
    `-- smart/
        `-- recommendations.html
```

## Windows setup (PowerShell)

1. Install Python 3.10+ and MySQL Server 8.0+. Open PowerShell in this project
   folder.
2. Activate the existing virtual environment, or create one if needed:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   To create it if it does not exist, run `py -3 -m venv .venv` first. If
   script activation is blocked, run
   `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
3. Install dependencies (only required on a fresh setup):

   ```powershell
   pip install -r requirements.txt
   ```
4. Configure `.env` with your local MySQL password and secret key. Keep it
   private and out of Git.
5. Start MySQL Server. The service is commonly named `MySQL80`; check the
   installed service name and start it from an elevated PowerShell if needed:

   ```powershell
   Get-Service *MySQL*
   Start-Service MySQL80
   ```

6. This project uses the separate `smartcampus_phase1` database to avoid
   overwriting an older `smartcampus` database. `schema.sql` and `seed.sql`
   select `smartcampus_phase1`. Import from the project folder. If `mysql` is
   not in PATH, use the full client path below:

   ```powershell
   cmd.exe /c '"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root -p < schema.sql'
   cmd.exe /c '"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root -p < seed.sql'
   ```

   Enter the MySQL root password when prompted. If schema import previously
   failed partway, rerunning it creates missing tables, but it does not replace
   existing tables. The current schema expects its own `users` table structure;
   use the fresh `smartcampus_phase1` database specified above.
   For an existing database created before fifth-semester catalog support, run
   `migrations\fifth_semester_subjects.sql` once before starting the app. It
   preserves existing records and leaves non-fifth-semester subjects hidden
   from the active catalog.
   To add assignments and announcements to an existing database, run
   `migrations\academic_updates.sql` once after the subject migration. This
   creates the new tables without modifying existing records:

   ```powershell
   cmd.exe /c '"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root -p < migrations\academic_updates.sql'
   ```
7. Run the Flask app:

   ```powershell
   python run.py
   ```

   Visit `http://127.0.0.1:5000/` for the home page and
   `http://127.0.0.1:5000/health` to verify the MySQL connection. Keep the
   terminal open while using the app.

## Demo accounts

The seed inserts these demo accounts:

| Role | Email | Password |
|---|---|---|
| Admin | `admin@smartcampus.local` | `CampusAdmin!2026` |
| Student | `student@smartcampus.local` | `CampusStudent!2026` |

Change demo passwords before using the app beyond a local demonstration.

## Phase 2: authentication and roles

- Student registration with server-side validation and Werkzeug password hashes.
- Login, logout, and eight-hour signed Flask sessions.
- Separate `/student/login` and `/admin/login` pages. `/login` offers both
  choices.
- Each login page accepts only its own role. Existing sessions are sent directly
  to their role dashboard rather than being asked to log in again.
- Admin and student route decorators; the role is assigned by the server, not
  by a registration form.
- Responsive shared layout, navigation, and categorized flash messages.
- `/admin` requires an admin account; `/student` requires a student account.
- Logout is a POST action protected by the app's CSRF token.

## Phase 3: resource hub and admin review

- Admins can add, edit, and delete subjects and topics at `/admin/subjects`.
- Students can upload PDF, TXT, DOC, DOCX, PPT, and PPTX resources up to 16 MB.
  Filenames are sanitized, files are stored under random server-generated names,
  and the database keeps the sanitized display name.
- New uploads remain pending until an administrator reviews them at
  `/admin/resources/pending`.
- Only approved resources appear in search results or are downloadable by
  regular visitors. Admins can inspect pending submissions during review.
- The resource hub at `/resources` supports keyword, subject, semester, and
  category filters.
- The active catalog is limited to the seven fifth-semester subjects: PE
  (Prompt Engineering), FAFL (Finite Automata and Formal Languages), SE
  (Software Engineering), WT (Web Technologies), SS (Soft Skill), EVS
  (Environmental Studies), and DBMS (Database Management Systems). Existing
  subjects and their records are preserved but hidden from the active catalog.

## Phase 4: resource gaps and requests

- `/gaps` shows a subject's topic coverage. A category is missing with zero
  approved resources, partial with one, and available with two or more.
- Gap score weights missing as 1, partial as 0.5, and available as 0, averaged
  across Notes, Previous Questions, Solved Problems, and Reference Material.
- Students can request missing or partial categories and see their requests at
  `/requests`. They can contribute to another student's open request from the
  request board; the contribution uses the same upload verification process.
- Admins can upload a resource directly for a pending student request or reject
  the request at `/admin/requests`. Admin uploads remain pending until approved
  through the existing resource-review workflow.
- Approving a linked contribution automatically fulfills its request. The gap
  view recalculates from approved resources, so no separate gap update is needed.
- Demo walkthrough: select DBMS at `/gaps`, open Normalization, request a
  missing category, contribute a file from another student account, then approve
  the upload from the admin review page.

## Resource discovery tools

- Resource uploads store a SHA-256 file hash and up to ten validated tags.
  Exact matches against pending or approved files are blocked. Similar titles
  among approved resources show a warning but do not prevent an upload.
- The upload classifier uses weighted text and keyword matching to suggest a
  subject, matching topic, resource category, and useful tags. Suggestions
  include heuristic match-confidence values and matched phrases. It checks
  title, filename, description, and the first 8 KB of TXT uploads; suggestions
  are reviewed by the student and never automatically saved. The process is
  local and does not send files to an external AI service.
- Natural-language resource search recognizes subject aliases, category
  phrases, semester wording, common search instructions, and basic plural
  forms. For example, search for `show DBMS normalization notes semester 5`
  or `find past exam papers for web technology`.
- `/recommendations` ranks approved resources using the signed-in student's
  recent topic views and subject searches, plus campus-wide views, downloads,
  and ratings. Search tracking records only matched subject IDs, not raw query
  text. Guests see generally popular resources.
- Run the focused local tests with `python -m unittest discover -s tests`.

## Phase 6: engagement and admin analytics

- Students can rate approved resources from 1–5, leave optional feedback, and
  update their own rating. Resource detail pages show the average, rating
  count, and recent written feedback.
- Approved resource detail visits are counted in `resource_views`; successful
  downloads, uploads, ratings, requests, and moderation decisions are recorded
  in `activity_logs`.
- Notifications are created for admins when uploads or requests need review,
  for request owners when a contribution arrives or a request is resolved, and
  for uploaders when moderation is complete. Users can read notifications and
  clear all unread items at `/notifications`.
- The student workspace at `/student` summarizes uploads, requests, and recent
  notifications, upcoming assignment deadlines, and recent announcements.
- The admin analytics dashboard at `/admin/analytics` shows active students,
  resource and request counts, recent views/downloads, ratings, popular
  resources, and the latest audit events.
- Admins can publish assignments and general or subject-specific announcements
  at `/admin/academic`. Students can view upcoming deadlines and announcements
  at `/academic` (up to 100 of each). Publishing an announcement also creates
  student notifications.

## Phase 7: security, testing, and polish

- All POST forms and the upload-classification fetch require a signed-session
  CSRF token. Missing or invalid tokens return a 400 response.
- Server-rendered templates use Jinja autoescaping; user-provided content is
  not marked safe. Forms validate input lengths, numeric ranges, roles, and
  resource ownership/status before database writes.
- SQL values are passed as connector parameters. The few generated `IN`
  placeholder lists contain only `%s` markers; their values remain separately
  parameterized.
- Friendly 400, 403, 404, 413, and 500 pages are provided. Unhandled 500
  exceptions are logged to the Flask server console without exposing the
  traceback in the response.
- Run the basic gap-detector, authorization, CSRF, and Phase 5 helper tests:

  ```powershell
  python -m unittest discover -s tests -v
  ```

- For local HTTP development, keep `SESSION_COOKIE_SECURE=0`. Set it to `1`
  when serving the application over HTTPS.

## Manual checks

- Open `/` and `/resources`; check the pages on desktop and a narrow browser
  window.
- Register a student and confirm that the password is not stored as plain text
  in the `users` table.
- Try registering the same email twice and confirm a useful error appears.
- Sign in at `/student/login` as the student and open `/student`; confirm
  `/admin` returns 403.
- Sign out, then sign in at `/admin/login` as the seeded admin and open `/admin`; confirm
  `/student` returns 403.
- While signed in as admin, visit `/admin/login`; confirm it takes you directly
  to the admin workspace without another login prompt. Repeat for student login.
- As admin, add a subject and topic. As student, upload an allowed small PDF;
  verify it is not publicly searchable before approval. Approve it and confirm
  it appears in search and downloads. Repeat with a rejected upload and confirm
  it remains unavailable to students.
- Try an unsupported extension, a file with mismatched content, and a file over
  16 MB; each should be rejected.
- Open `/gaps`, choose DBMS, and inspect Normalization. Request a missing or
  partial category, then check `/requests` as that student.
- Sign in as the other student, contribute to the open request, and verify it is
  still pending until an admin approves the file. After approval, check the
  request status and topic gap again.
- As admin, reject a pending request and verify its status changes to rejected.
- Search the resource hub for `DBMS normalization notes semester 3`; confirm
  the interpreted filters and results are appropriate. Try a multi-keyword
  query and confirm each keyword narrows results.
- Open `/recommendations` as a guest and as a student. View a few resources
  while signed in, then confirm recommendations prioritize those subjects.
- As a student, open an approved resource, save a 1–5 rating with feedback,
  then update it. Confirm the average/count and feedback appear and your
  dashboard counters update.
- Download an approved resource and check `/admin/analytics` for views and
  downloads. The audit feed should show the download and rating events.
- Upload a resource and create a request as a student. Confirm admins receive
  notifications. Review the upload or reject the request as admin, then verify
  the student sees a notification and can mark it read.
- As admin, open `/admin/analytics` and review summary metrics, popular
  resources, and the recent activity feed.
- As admin, publish an assignment with a due date and an announcement at
  `/admin/academic`. Confirm students see both on `/student`, that an optional
  subject is displayed, and that the announcement creates a notification.
  Remove the test entries when finished.
- Try an incorrect password and verify the account remains signed out.
- Submit a login, request, or upload form without its CSRF token and confirm it
  is rejected; submit a normal form and confirm it still works.
- Visit a nonexistent URL and an admin-only page as a student. Confirm the
  friendly 404 and 403 pages appear. Trigger a server error during development
  and confirm the page shows no traceback while the terminal records the error.
- Enter overly long or out-of-range values in registration, rating, and request
  forms; confirm they are rejected without changing database records.
- Put text such as `<script>alert(1)</script>` in feedback and confirm it is
  displayed as text, not executed. Try SQL-like text in resource search and
  confirm it does not expose pending or rejected resources.
- Visit `/health` and confirm it returns
  `{"status":"ok","database":"connected"}`.

Common setup errors include `mysql is not recognized` (add MySQL's `bin`
folder to `PATH` or use MySQL Workbench), `Access denied` (correct `DB_USER`
and `DB_PASSWORD` in `.env`), and a connection-refused error (start the MySQL
service and confirm `DB_HOST`/`DB_PORT`). If authentication reports a missing
column, check that Flask's `DB_NAME` and the imported SQL both use
`smartcampus_phase1`.
