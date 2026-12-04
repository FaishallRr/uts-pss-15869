# UTS Pemrograman Sisi Server — Simple LMS

Midterm exam (UTS) submission for **Pemrograman Sisi Server (PSS)**.

A simple Learning Management System (LMS) backend built with **Django + PostgreSQL**,
fully containerized with **Docker Compose**.

| | |
|---|---|
| **Name** | Faishal Rasyid Rusianto |
| **NIM** | A11.2024.15869 |
| **Class** | A11.4703 |
| **Lecturer** | Suprayogi, M.Kom. |
| **Report** | [Laporan_UTS_PSS_Faishal_15869.pdf](Laporan_UTS_PSS_Faishal_15869.pdf) &middot; [DOCX source](Laporan_UTS_PSS_Faishal_15869.docx) |

## Project History

This repository grew through the semester:

1. **Week 4 — Django ORM & Models**  
   Custom `User` model with roles, plus `Course`, `Lesson`, `Enrollment`,
   `Assignment`, `Submission`. Seed command, admin registration, unit tests.
2. **Week 5 — Database & Performance Optimization**  
   N+1 query problem, `select_related`, `prefetch_related`, `QuerySet.explain()`,
   and index optimization on 10,000+ courses.
3. **Week 6 — REST API with Django Ninja**  
   Course, Lesson, and Enrollment CRUD endpoints with schema validation,
   query optimization, and automated API tests.
4. **UTS — Exam Evidence**  
   Real Docker/ORM/optimization experiment outputs and the full report PDF.

## Features

- Custom user model with role (ADMIN / LECTURER / STUDENT)
- Course catalog with lecturer (ForeignKey), lessons, enrollments
- Assignments and student submissions with grades
- REST API with Django Ninja: Course, Lesson, and Enrollment CRUD endpoints
- JWT authentication with role-, ownership-, and membership-based API access
- Assignment and Submission APIs with protected grading and revision rules
- Interactive API docs at `/api/docs`
- Idempotent seed command (`seed_demo`)
- Performance dataset generators (10,000 courses)
- Query optimization scripts with captured evidence (`scripts_uts/`)
- Unit tests for models and API endpoints (all passing)

## REST API Endpoints (Weeks 6–8)

Base URL: `http://localhost:8000/api/`. Interactive documentation: `/api/docs`.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/hello` | Health/greeting check |
| POST | `/auth/login` | Login and receive a JWT |
| GET | `/auth/me` | Current identity (Bearer token required) |
| GET | `/courses?limit=20` | List courses (max 100) |
| GET | `/courses/{id}` | Course detail |
| POST | `/courses` | Create course |
| PUT | `/courses/{id}` | Update whole course |
| PATCH | `/courses/{id}` | Update part of a course |
| DELETE | `/courses/{id}` | Delete course |
| GET | `/courses/{id}/lessons` | Lessons of a course (Bearer token required) |
| GET | `/lessons?limit=20` | List accessible lessons (Bearer token required) |
| GET | `/lessons/{id}` | Lesson detail (Bearer token required) |
| POST | `/lessons` | Create lesson (ADMIN / owning LECTURER) |
| PUT | `/lessons/{id}` | Update whole lesson (ADMIN / owning LECTURER) |
| PATCH | `/lessons/{id}` | Update part of a lesson (ADMIN / owning LECTURER) |
| DELETE | `/lessons/{id}` | Delete lesson (ADMIN / owning LECTURER) |
| GET | `/enrollments?limit=20` | List accessible enrollments (Bearer token required) |
| GET | `/enrollments/{id}` | Enrollment detail (Bearer token required) |
| POST | `/enrollments` | Student enrolls self; ADMIN can enroll any student |
| PUT / PATCH | `/enrollments/{id}` | Update enrollment (ADMIN only) |
| DELETE | `/enrollments/{id}` | Remove enrollment (ADMIN only) |
| GET | `/assignments?limit=20` | List accessible assignments (Bearer token required) |
| GET | `/assignments/{id}` | Assignment detail (Bearer token required) |
| POST / PUT / PATCH / DELETE | `/assignments` or `/assignments/{id}` | Manage assignments (ADMIN / owning LECTURER) |
| GET | `/submissions?limit=20` | List accessible submissions (Bearer token required) |
| GET | `/submissions/{id}` | Submission detail (Bearer token required) |
| POST / PUT / PATCH / DELETE | `/submissions` or `/submissions/{id}` | Manage submissions under role and ownership rules |

Example request bodies:

```json
POST /api/lessons
{
  "course_id": 1,
  "title": "REST API dengan Django Ninja",
  "content": "Materi endpoint JSON",
  "order": 6
}
```

```json
POST /api/enrollments
{
  "student_id": 2,
  "course_id": 1
}
```

Business rules enforced by the API:

- `Lesson.order` must be unique per course; `course_id` must exist.
- Enrollment only accepts users with role `STUDENT`; the course must exist and
  a student cannot enroll twice in the same course.
- List endpoints are limited (default 20, max 100) and use `select_related` /
  `prefetch_related` to avoid N+1 queries.
- Course list/detail remain public; API writes and related LMS resources enforce
  JWT, role, course ownership, or enrollment membership as appropriate.
- Students can read only enrolled course content and their own submissions.
  Students cannot change grades or revise a graded submission; only the course
  lecturer or ADMIN can grade, and only ADMIN can delete submissions.
- Configure `JWT_SECRET` in `.env` with a random secret of at least 32
  characters. Access tokens use HS256 and expire after 30 minutes by default.
- `createsuperuser` assigns the API role `ADMIN`; other newly created users
  retain the default `STUDENT` role unless their role is explicitly changed.
- Automated Module 8 security results are recorded in
  [`docs/security-testing-modul8.md`](./docs/security-testing-modul8.md).

## Requirements

- Windows + VS Code (or any OS with Docker)
- Docker Desktop — Python, Django, and PostgreSQL run inside containers,
  no need to install them on the host

## How to Run (Reproduce)

```powershell
# 1. clone
git clone https://github.com/FaishallRr/uts-pss-15869.git
cd uts-pss-15869

# 2. environment file
copy .env.example .env
# Set DJANGO_SECRET_KEY (50+ characters) and JWT_SECRET (32+ characters)
# to separate random values before starting the application.

# 3. build and start both containers (app + db)
docker compose build
docker compose up -d
docker compose ps          # both "app" and "db" should be Up

# 4. create database tables
docker compose exec app python manage.py migrate

# 5. seed sample data (safe to run twice)
docker compose exec app python manage.py seed_demo

# 6. run tests
docker compose exec app python manage.py test catalog

# 7. create the Django admin account (interactive: username, email, password)
docker compose exec app python manage.py createsuperuser

# 8. open the app
# http://localhost:8000/admin/
```

All Django commands run inside the `app` container:

```powershell
docker compose exec app python manage.py ...
```

## Environment Variables

`.env` (not committed, see `.env.example`):

```
DB_NAME=lms_db
DB_USER=lms_user
DB_PASSWORD=lms_password
DJANGO_SECRET_KEY=<random-secret-at-least-50-characters>
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
JWT_SECRET=<different-random-secret-at-least-32-characters>
JWT_ACCESS_MINUTES=30
```

Generate distinct secrets with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
`config/settings.py` reads these from the environment (`HOST=db`, `PORT=5432`).
Set `DJANGO_DEBUG=False`, configure production `DJANGO_ALLOWED_HOSTS`, and
terminate HTTPS at a trusted reverse proxy before deploying publicly.

## Project Structure

```
uts-pss-15869/
├── manage.py
├── config/                          # settings, urls, wsgi/asgi
├── users/                           # custom User (ADMIN/LECTURER/STUDENT) + admin
├── catalog/                         # Course, Lesson, Enrollment, Assignment, Submission
│   └── management/commands/
│       ├── seed_demo.py             # UTS seed data (idempotent)
│       ├── generate_performance_data.py
│       └── generate_relationship_data.py
├── scripts_uts/                     # UTS experiment scripts
│   ├── q4a_check_data.py            # verify seed data
│   ├── q4b_queries.py               # 6 ORM queries (Soal 4b)
│   ├── q5a_before.py                # N+1 without select_related
│   ├── q5b_after.py                 # 1 query with select_related
│   ├── q5c_prefetch.py              # prefetch_related comparison
│   ├── q5d_explain.py               # QuerySet.explain()
│   └── out/                         # captured real outputs (.txt)
├── Laporan_UTS_PSS_Faishal_15869.pdf
├── Laporan_UTS_PSS_Faishal_15869.docx
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── .env.example
└── README.md
```

## ORM Experiments (Soal 4 & 5)

Run these inside Django shell or as scripts:

```powershell
docker compose exec app python manage.py shell
```

```python
# Soal 4b — sample queries
from catalog.models import Course, Lesson, Assignment, Submission, Enrollment
from users.models import User

Course.objects.all().values("code", "title")            # all courses
dosen = User.objects.get(username="suprayogi")
Course.objects.filter(lecturer=dosen)                   # courses by lecturer
course = Course.objects.get(code="PSS01")
Lesson.objects.filter(course=course).order_by("order")  # lessons of a course
Enrollment.objects.filter(course=course).count()        # students enrolled
Assignment.objects.filter(course=course)                # assignments
assignment = Assignment.objects.get(title="Tugas Django ORM")
Submission.objects.filter(assignment=assignment)        # submissions
```

```powershell
# Soal 5 — optimization experiments (real captured outputs in scripts_uts/out/)
docker compose exec app python manage.py shell -c "exec(open('/app/scripts_uts/q5a_before.py').read())"
```

Or run each script file from `scripts_uts/`. Real outputs:

| Script | Result |
|---|---|
| `q5a_before.py` | 100 courses, **101 queries**, 0.0881s (N+1 problem) |
| `q5b_after.py` | 100 courses, **1 query**, 0.0222s (`select_related`) |
| `q5c_prefetch.py` | **2 queries** with prefetch vs **51 queries** without |
| `q5d_explain.py` | both queries use **Index Scan** (not Seq Scan) |

## Seed Data

| Username | Role | Password | Notes |
|---|---|---|---|
| `admin` | ADMIN | set during createsuperuser | Django admin |
| `suprayogi` | LECTURER | `12345` | teaches PSS01, BD01 |
| `faishal` | STUDENT | `12345` | enrolled in PSS01 |
| `ardhi`, `sahal`, `danang`, `candra`, `rangga` | STUDENT | `12345` | enrolled in PSS01 / BD01 |

Courses: `PSS01` (Pemrograman Sisi Server, 5 lessons), `BD01` (Basis Data, 3 lessons),
plus 10,000 `PERF*` courses for performance experiments.

> Local development credentials only. Never commit real secrets
> (`.env` is in `.gitignore`).

## License

For educational purposes (UTS submission).
