from datetime import datetime
from decimal import Decimal

from django.core.cache import cache
from django.db import IntegrityError, transaction  # type: ignore[import-not-found]
from django.shortcuts import get_object_or_404  # type: ignore[import-not-found]
from django.utils import timezone
from ninja import NinjaAPI  # type: ignore[import-not-found]
from ninja import Schema  # type: ignore[import-not-found]
from ninja.errors import HttpError  # type: ignore[import-not-found]
from catalog.cache_utils import (
    invalidate_course_assignments_cache,
    invalidate_course_cache,
    invalidate_course_lessons_cache,
)
from catalog.models import (
    Assignment,
    Course,
    Enrollment,
    Lesson,
    Submission,
)
from users.api import router as auth_router
from users.auth import jwt_auth
from users.models import User
from users.permissions import (
    can_grade_submission,
    can_manage_course,
    can_view_course_content,
    can_view_submission,
    require_roles,
)
from typing import Optional


# ==============================================================================
# Endpoint Pertama

api = NinjaAPI(title="Simple LMS API", version="1.0")
api.add_router("/auth/", auth_router)

@api.get("/hello")

def hello(request):
    return {"message": "Selamat datang di Simple LMS API"}

# ==============================================================================
# API Daftar dan Detail Course

class CourseOut(Schema):
    id: int
    code: str
    title: str
    is_active: bool
    lecturer_username: str
def to_course_out(course):
    return {
        "id": course.id,
        "code": course.code,
        "title": course.title,
        "is_active": course.is_active,
        "lecturer_username": course.lecturer.username,
    }  

@api.get("/courses", response=list[CourseOut])
def list_courses(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    key = f"courses:list:limit:{limit}"
    data = cache.get(key)
    if data is None:
        courses = Course.objects.select_related("lecturer").order_by("code")[:limit]
        data = [to_course_out(course) for course in courses]
        cache.set(key, data, timeout=120)
    return data


@api.get("/courses/{course_id}", response=CourseOut)
def detail_course(request, course_id: int):
    key = f"course:detail:{course_id}"
    data = cache.get(key)
    if data is not None:
        return data

    course = get_object_or_404(
        Course.objects.select_related("lecturer"), pk=course_id
    )
    data = to_course_out(course)
    cache.set(key, data, timeout=300)
    return data


# ==============================================================================
# API Course dan Lesson

@api.get("/courses/{course_id}/lessons", auth=jwt_auth)
def course_lessons(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    if not can_view_course_content(request.auth, course):
        raise HttpError(403, "Forbidden")

    key = f"course:lessons:{course_id}"
    data = cache.get(key)
    if data is not None:
        return data

    lessons = Lesson.objects.filter(course=course).order_by("order")
    data = {
        "course_code": course.code,
        "lessons": [
            {"id": lesson.id, "title": lesson.title, "order": lesson.order}
            for lesson in lessons
        ],
    }
    cache.set(key, data, timeout=300)
    return data



# =============================================================================
#  POST: Menambah Course

class CourseIn(Schema):
    code: str
    title: str
    lecturer_id: int
    description: str = ""

@api.post("/courses", auth=jwt_auth, response={201: CourseOut})
def create_course(request, payload: CourseIn):
    require_roles(request.auth, "ADMIN", "LECTURER")
    if (
        request.auth.role == "LECTURER"
        and payload.lecturer_id != request.auth.pk
    ):
        raise HttpError(403, "Tidak boleh membuat Course untuk dosen lain")
    if not payload.code.strip() or not payload.title.strip():
        raise HttpError(400, "Kode dan judul wajib diisi")

    lecturer = User.objects.filter(
        id=payload.lecturer_id,
        role="LECTURER",
    ).first()
    if lecturer is None:
        raise HttpError(400, "Lecturer tidak ditemukan")

    try:
        with transaction.atomic():
            course = Course.objects.create(
                code=payload.code.strip(),
                title=payload.title.strip(),
                description=payload.description,
                lecturer=lecturer,
            )
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah ada")

    invalidate_course_cache(course.pk)
    return 201, to_course_out(course)

# ==============================================================================
# PUT — Memperbarui Seluruh Data Course

class CourseUpdate(Schema):
    code: str
    title: str
    lecturer_id: int
    description: str
    is_active: bool

class CoursePatch(Schema):
    code: Optional[str] = None
    title: Optional[str] = None
    lecturer_id: Optional[int] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

@api.put("/courses/{course_id}", auth=jwt_auth, response=CourseOut)
def update_course(request, course_id: int, payload: CourseUpdate):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")
    if not payload.code.strip() or not payload.title.strip():
        raise HttpError(400, "Kode dan judul wajib diisi")
    if (
        request.auth.role == "LECTURER"
        and payload.lecturer_id != request.auth.pk
    ):
        raise HttpError(403, "Tidak boleh mengganti pemilik Course")

    lecturer = User.objects.filter(
        id=payload.lecturer_id, role="LECTURER"
    ).first()
    if lecturer is None:
        raise HttpError(400, "Lecturer tidak ditemukan")

    course.code = payload.code.strip()
    course.title = payload.title.strip()
    course.description = payload.description
    course.lecturer = lecturer
    course.is_active = payload.is_active
    try:
        with transaction.atomic():
            course.save()
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah digunakan")

    invalidate_course_cache(course.pk)
    return to_course_out(course)

# =============================================================================
# PATCH — Memperbarui Sebagian Data Course

@api.patch("/courses/{course_id}", auth=jwt_auth, response=CourseOut)
def patch_course(request, course_id: int, payload: CoursePatch):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")

    if hasattr(payload, "model_dump"):
        data = payload.model_dump(exclude_unset=True)
    else:
        data = payload.dict(exclude_unset=True)

    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")
    if any(value is None for value in data.values()):
        raise HttpError(400, "Field tidak boleh null")

    if "code" in data:
        code = data["code"]

        if not code or not code.strip():
            raise HttpError(400, "Kode tidak boleh kosong")

        course.code = code.strip()

    if "title" in data:
        title = data["title"]

        if not title or not title.strip():
            raise HttpError(400, "Judul tidak boleh kosong")

        course.title = title.strip()

    if "description" in data:
        course.description = data["description"]

    if "is_active" in data:
        course.is_active = data["is_active"]

    if "lecturer_id" in data:
        if (
            request.auth.role == "LECTURER"
            and data["lecturer_id"] != request.auth.pk
        ):
            raise HttpError(403, "Tidak boleh mengganti pemilik Course")
        lecturer = User.objects.filter(
            id=data["lecturer_id"],
            role="LECTURER",
        ).first()

        if lecturer is None:
            raise HttpError(400, "Lecturer tidak ditemukan")

        course.lecturer = lecturer

    try:
        with transaction.atomic():
            course.save()
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah digunakan")

    invalidate_course_cache(course.pk)
    return to_course_out(course)

# =============================================================================
# DELETE — Menghapus Course
@api.delete("/courses/{course_id}", auth=jwt_auth, response={204: None})
def delete_course(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")
    old_id = course.pk
    course.delete()
    invalidate_course_cache(old_id)
    return 204, None


# ==============================================================================
# CRUD Lesson

class LessonOut(Schema):
    id: int
    course_id: int
    course_code: str
    title: str
    content: str
    order: int


def to_lesson_out(lesson):
    return {
        "id": lesson.id,
        "course_id": lesson.course_id,
        "course_code": lesson.course.code,
        "title": lesson.title,
        "content": lesson.content,
        "order": lesson.order,
    }


class LessonIn(Schema):
    course_id: int
    title: str
    content: str = ""
    order: int


class LessonUpdate(Schema):
    course_id: int
    title: str
    content: str
    order: int


class LessonPatch(Schema):
    course_id: Optional[int] = None
    title: Optional[str] = None
    content: Optional[str] = None
    order: Optional[int] = None


@api.get("/lessons", auth=jwt_auth, response=list[LessonOut])
def list_lessons(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    lessons = Lesson.objects.select_related("course")
    if request.auth.role == "STUDENT":
        lessons = lessons.filter(course__enrollments__student=request.auth)
    elif request.auth.role == "LECTURER":
        lessons = lessons.filter(course__lecturer=request.auth)
    elif request.auth.role != "ADMIN":
        raise HttpError(403, "Forbidden")
    lessons = lessons.order_by("course__code", "order")[:limit]
    return [to_lesson_out(lesson) for lesson in lessons]


@api.get("/lessons/{lesson_id}", auth=jwt_auth, response=LessonOut)
def detail_lesson(request, lesson_id: int):
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"), pk=lesson_id
    )
    if not can_view_course_content(request.auth, lesson.course):
        raise HttpError(403, "Forbidden")
    return to_lesson_out(lesson)


@api.post("/lessons", auth=jwt_auth, response={201: LessonOut})
def create_lesson(request, payload: LessonIn):
    require_roles(request.auth, "ADMIN", "LECTURER")
    if not payload.title.strip():
        raise HttpError(400, "Judul wajib diisi")
    if payload.order < 1:
        raise HttpError(400, "Order minimal 1")
    course = get_object_or_404(Course, pk=payload.course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")
    try:
        with transaction.atomic():
            lesson = Lesson.objects.create(
                course=course,
                title=payload.title.strip(),
                content=payload.content,
                order=payload.order,
            )
    except IntegrityError:
        raise HttpError(400, "Order sudah digunakan pada Course ini")
    invalidate_course_lessons_cache(course.pk)
    return 201, to_lesson_out(lesson)


@api.put("/lessons/{lesson_id}", auth=jwt_auth, response=LessonOut)
def update_lesson(request, lesson_id: int, payload: LessonUpdate):
    require_roles(request.auth, "ADMIN", "LECTURER")
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"), pk=lesson_id
    )
    if not can_manage_course(request.auth, lesson.course):
        raise HttpError(403, "Forbidden")
    if not payload.title.strip():
        raise HttpError(400, "Judul wajib diisi")
    if payload.order < 1:
        raise HttpError(400, "Order minimal 1")
    course = get_object_or_404(Course, pk=payload.course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Tidak boleh memindahkan Lesson ke Course lain")
    lesson.course = course
    lesson.title = payload.title.strip()
    lesson.content = payload.content
    lesson.order = payload.order
    try:
        with transaction.atomic():
            lesson.save()
    except IntegrityError:
        raise HttpError(400, "Order sudah digunakan pada Course ini")
    invalidate_course_lessons_cache(lesson.course_id, course.pk)
    return to_lesson_out(lesson)


@api.patch("/lessons/{lesson_id}", auth=jwt_auth, response=LessonOut)
def patch_lesson(request, lesson_id: int, payload: LessonPatch):
    require_roles(request.auth, "ADMIN", "LECTURER")
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"), pk=lesson_id
    )
    if not can_manage_course(request.auth, lesson.course):
        raise HttpError(403, "Forbidden")
    if hasattr(payload, "model_dump"):
        data = payload.model_dump(exclude_unset=True)
    else:
        data = payload.dict(exclude_unset=True)
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")
    if any(value is None for value in data.values()):
        raise HttpError(400, "Field tidak boleh null")
    old_course_id = lesson.course_id
    if "course_id" in data:
        course = get_object_or_404(Course, pk=data["course_id"])
        if not can_manage_course(request.auth, course):
            raise HttpError(403, "Tidak boleh memindahkan Lesson ke Course lain")
        lesson.course = course
    if "title" in data:
        if not data["title"].strip():
            raise HttpError(400, "Judul tidak boleh kosong")
        lesson.title = data["title"].strip()
    if "content" in data:
        lesson.content = data["content"]
    if "order" in data:
        if data["order"] < 1:
            raise HttpError(400, "Order minimal 1")
        lesson.order = data["order"]
    try:
        with transaction.atomic():
            lesson.save()
    except IntegrityError:
        raise HttpError(400, "Order sudah digunakan pada Course ini")
    invalidate_course_lessons_cache(old_course_id, lesson.course_id)
    return to_lesson_out(lesson)


@api.delete("/lessons/{lesson_id}", auth=jwt_auth, response={204: None})
def delete_lesson(request, lesson_id: int):
    require_roles(request.auth, "ADMIN", "LECTURER")
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"), pk=lesson_id
    )
    if not can_manage_course(request.auth, lesson.course):
        raise HttpError(403, "Forbidden")
    course_id = lesson.course_id
    lesson.delete()
    invalidate_course_lessons_cache(course_id)
    return 204, None


# ==============================================================================
# API Enrollment

class EnrollmentOut(Schema):
    id: int
    student_id: int
    student_username: str
    course_id: int
    course_code: str
    enrolled_at: datetime


def to_enrollment_out(enrollment):
    return {
        "id": enrollment.id,
        "student_id": enrollment.student_id,
        "student_username": enrollment.student.username,
        "course_id": enrollment.course_id,
        "course_code": enrollment.course.code,
        "enrolled_at": enrollment.enrolled_at,
    }


class EnrollmentIn(Schema):
    student_id: int
    course_id: int


class EnrollmentPatch(Schema):
    student_id: Optional[int] = None
    course_id: Optional[int] = None


def get_student(student_id: int):
    student = User.objects.filter(
        pk=student_id, role=User.Role.STUDENT
    ).first()
    if student is None:
        raise HttpError(400, "Student tidak ditemukan")
    return student


def save_enrollment(enrollment, student_id: int, course_id: int):
    student = get_student(student_id)
    course = get_object_or_404(Course, pk=course_id)
    if Enrollment.objects.filter(
        student=student, course=course
    ).exclude(pk=enrollment.pk).exists():
        raise HttpError(409, "Mahasiswa sudah terdaftar pada Course ini")

    enrollment.student = student
    enrollment.course = course
    try:
        with transaction.atomic():
            enrollment.save()
    except IntegrityError:
        raise HttpError(409, "Enrollment sudah tersedia")
    return to_enrollment_out(enrollment)


@api.get("/enrollments", auth=jwt_auth, response=list[EnrollmentOut])
def list_enrollments(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    enrollments = Enrollment.objects.select_related("student", "course")
    if request.auth.role == "STUDENT":
        enrollments = enrollments.filter(student=request.auth)
    elif request.auth.role == "LECTURER":
        enrollments = enrollments.filter(course__lecturer=request.auth)
    elif request.auth.role != "ADMIN":
        raise HttpError(403, "Forbidden")
    enrollments = enrollments.order_by("id")[:limit]
    return [to_enrollment_out(enrollment) for enrollment in enrollments]


@api.get("/enrollments/{enrollment_id}", auth=jwt_auth, response=EnrollmentOut)
def detail_enrollment(request, enrollment_id: int):
    enrollment = get_object_or_404(
        Enrollment.objects.select_related("student", "course"),
        pk=enrollment_id,
    )
    if request.auth.role == "STUDENT":
        allowed = enrollment.student_id == request.auth.pk
    elif request.auth.role == "LECTURER":
        allowed = enrollment.course.lecturer_id == request.auth.pk
    else:
        allowed = request.auth.role == "ADMIN"
    if not allowed:
        raise HttpError(403, "Forbidden")
    return to_enrollment_out(enrollment)


@api.post("/enrollments", auth=jwt_auth, response={201: EnrollmentOut})
def create_enrollment(request, payload: EnrollmentIn):
    require_roles(request.auth, "ADMIN", "STUDENT")
    if (
        request.auth.role == "STUDENT"
        and payload.student_id != request.auth.pk
    ):
        raise HttpError(
            403, "Mahasiswa hanya boleh mendaftarkan dirinya sendiri"
        )
    result = save_enrollment(
        Enrollment(), payload.student_id, payload.course_id
    )
    return 201, result


@api.put(
    "/enrollments/{enrollment_id}",
    auth=jwt_auth,
    response=EnrollmentOut,
)
def update_enrollment(request, enrollment_id: int, payload: EnrollmentIn):
    require_roles(request.auth, "ADMIN")
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id)
    return save_enrollment(
        enrollment, payload.student_id, payload.course_id
    )


@api.patch(
    "/enrollments/{enrollment_id}",
    auth=jwt_auth,
    response=EnrollmentOut,
)
def patch_enrollment(
    request, enrollment_id: int, payload: EnrollmentPatch
):
    require_roles(request.auth, "ADMIN")
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id)
    data = (
        payload.model_dump(exclude_unset=True)
        if hasattr(payload, "model_dump")
        else payload.dict(exclude_unset=True)
    )
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")
    student_id = data.get("student_id", enrollment.student_id)
    course_id = data.get("course_id", enrollment.course_id)
    if student_id is None or course_id is None:
        raise HttpError(400, "Student dan Course tidak boleh null")
    return save_enrollment(enrollment, student_id, course_id)


@api.delete(
    "/enrollments/{enrollment_id}",
    auth=jwt_auth,
    response={204: None},
)
def delete_enrollment(request, enrollment_id: int):
    require_roles(request.auth, "ADMIN")
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id)
    enrollment.delete()
    return 204, None


# ==============================================================================
# API Assignment

class AssignmentOut(Schema):
    id: int
    course_id: int
    course_code: str
    title: str
    description: str
    deadline: datetime


def to_assignment_out(assignment):
    return {
        "id": assignment.id,
        "course_id": assignment.course_id,
        "course_code": assignment.course.code,
        "title": assignment.title,
        "description": assignment.description,
        "deadline": assignment.deadline,
    }


class AssignmentIn(Schema):
    course_id: int
    title: str
    description: str = ""
    deadline: datetime


class AssignmentPatch(Schema):
    course_id: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[datetime] = None


def schema_data(payload, *, exclude_unset=False):
    if hasattr(payload, "model_dump"):
        return payload.model_dump(exclude_unset=exclude_unset)
    return payload.dict(exclude_unset=exclude_unset)


def save_assignment(assignment, data, user):
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")

    old_course_id = assignment.course_id
    if "course_id" in data:
        if data["course_id"] is None:
            raise HttpError(400, "Course tidak boleh null")
        course = get_object_or_404(Course, pk=data["course_id"])
        if not can_manage_course(user, course):
            raise HttpError(
                403, "Tidak memiliki hak akses terhadap Course tujuan"
            )
        if (
            assignment.pk
            and assignment.course_id != course.pk
            and Submission.objects.filter(assignment=assignment).exists()
        ):
            raise HttpError(
                409,
                "Assignment yang memiliki Submission tidak boleh dipindahkan",
            )
        assignment.course = course

    if "title" in data:
        title = data["title"]
        if title is None or not title.strip():
            raise HttpError(400, "Judul wajib diisi")
        assignment.title = title.strip()

    if "description" in data:
        if data["description"] is None:
            raise HttpError(400, "Deskripsi tidak boleh null")
        assignment.description = data["description"]

    if "deadline" in data:
        deadline = data["deadline"]
        if deadline is None:
            raise HttpError(400, "Deadline tidak boleh null")
        if timezone.is_naive(deadline):
            deadline = timezone.make_aware(deadline)
        assignment.deadline = deadline

    with transaction.atomic():
        assignment.save()
    invalidate_course_assignments_cache(old_course_id, assignment.course_id)
    return to_assignment_out(assignment)


@api.get("/assignments", auth=jwt_auth, response=list[AssignmentOut])
def list_assignments(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    assignments = Assignment.objects.select_related("course")
    if request.auth.role == "STUDENT":
        assignments = assignments.filter(
            course__enrollments__student=request.auth
        )
    elif request.auth.role == "LECTURER":
        assignments = assignments.filter(course__lecturer=request.auth)
    elif request.auth.role != "ADMIN":
        raise HttpError(403, "Forbidden")
    assignments = assignments.order_by("id")[:limit]
    return [to_assignment_out(assignment) for assignment in assignments]


@api.get(
    "/courses/{course_id}/assignments",
    auth=jwt_auth,
    response=list[AssignmentOut],
)
def course_assignments(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    if not can_view_course_content(request.auth, course):
        raise HttpError(403, "Forbidden")

    key = f"course:assignments:{course_id}"
    data = cache.get(key)
    if data is not None:
        return data

    assignments = Assignment.objects.select_related("course").filter(
        course=course
    ).order_by("id")
    data = [to_assignment_out(assignment) for assignment in assignments]
    for item in data:
        if hasattr(item["deadline"], "isoformat"):
            item["deadline"] = item["deadline"].isoformat(
                timespec="milliseconds"
            ).replace("+00:00", "Z")
    cache.set(key, data, timeout=120)
    return data


@api.get(
    "/assignments/{assignment_id}",
    auth=jwt_auth,
    response=AssignmentOut,
)
def detail_assignment(request, assignment_id: int):
    assignment = get_object_or_404(
        Assignment.objects.select_related("course"),
        pk=assignment_id,
    )
    if not can_view_course_content(request.auth, assignment.course):
        raise HttpError(403, "Forbidden")
    return to_assignment_out(assignment)


@api.post("/assignments", auth=jwt_auth, response={201: AssignmentOut})
def create_assignment(request, payload: AssignmentIn):
    require_roles(request.auth, "ADMIN", "LECTURER")
    assignment = Assignment()
    result = save_assignment(
        assignment, schema_data(payload), request.auth
    )
    return 201, result


@api.put(
    "/assignments/{assignment_id}",
    auth=jwt_auth,
    response=AssignmentOut,
)
def update_assignment(request, assignment_id: int, payload: AssignmentIn):
    require_roles(request.auth, "ADMIN", "LECTURER")
    assignment = get_object_or_404(
        Assignment.objects.select_related("course"),
        pk=assignment_id,
    )
    if not can_manage_course(request.auth, assignment.course):
        raise HttpError(403, "Forbidden")
    return save_assignment(
        assignment, schema_data(payload), request.auth
    )


@api.patch(
    "/assignments/{assignment_id}",
    auth=jwt_auth,
    response=AssignmentOut,
)
def patch_assignment(
    request, assignment_id: int, payload: AssignmentPatch
):
    require_roles(request.auth, "ADMIN", "LECTURER")
    assignment = get_object_or_404(
        Assignment.objects.select_related("course"),
        pk=assignment_id,
    )
    if not can_manage_course(request.auth, assignment.course):
        raise HttpError(403, "Forbidden")
    return save_assignment(
        assignment,
        schema_data(payload, exclude_unset=True),
        request.auth,
    )


@api.delete(
    "/assignments/{assignment_id}",
    auth=jwt_auth,
    response={204: None},
)
def delete_assignment(request, assignment_id: int):
    require_roles(request.auth, "ADMIN", "LECTURER")
    assignment = get_object_or_404(
        Assignment.objects.select_related("course"),
        pk=assignment_id,
    )
    if not can_manage_course(request.auth, assignment.course):
        raise HttpError(403, "Forbidden")
    course_id = assignment.course_id
    assignment.delete()
    invalidate_course_assignments_cache(course_id)
    return 204, None


# ==============================================================================
# API Submission

class SubmissionOut(Schema):
    id: int
    assignment_id: int
    assignment_title: str
    student_id: int
    student_username: str
    content: str
    submitted_at: datetime
    grade: Optional[Decimal] = None


def to_submission_out(submission):
    return {
        "id": submission.id,
        "assignment_id": submission.assignment_id,
        "assignment_title": submission.assignment.title,
        "student_id": submission.student_id,
        "student_username": submission.student.username,
        "content": submission.content,
        "submitted_at": submission.submitted_at,
        "grade": submission.grade,
    }


class SubmissionIn(Schema):
    assignment_id: int
    student_id: int
    content: str = ""
    grade: Optional[Decimal] = None


class SubmissionPatch(Schema):
    assignment_id: Optional[int] = None
    student_id: Optional[int] = None
    content: Optional[str] = None
    grade: Optional[Decimal] = None


def save_submission(submission, data, user):
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")

    require_roles(user, "ADMIN", "LECTURER", "STUDENT")

    if user.role == "LECTURER":
        if submission.pk is None or not can_grade_submission(user, submission):
            raise HttpError(403, "Forbidden")
        if set(data) != {"grade"}:
            raise HttpError(403, "Dosen hanya boleh mengubah nilai")

    if user.role == "STUDENT":
        if submission.pk is not None:
            if submission.student_id != user.pk:
                raise HttpError(403, "Forbidden")
            if submission.grade is not None:
                raise HttpError(
                    403, "Submission yang sudah dinilai tidak boleh diubah"
                )
            if (
                "assignment_id" in data
                and data["assignment_id"] != submission.assignment_id
            ):
                raise HttpError(
                    403, "Mahasiswa tidak boleh mengganti Assignment"
                )
        if "student_id" in data and data["student_id"] != user.pk:
            raise HttpError(
                403, "Mahasiswa hanya boleh mengirim jawaban sendiri"
            )
        if "grade" in data:
            raise HttpError(403, "Mahasiswa tidak boleh mengubah nilai")

    if "assignment_id" in data:
        if data["assignment_id"] is None:
            raise HttpError(400, "Assignment tidak boleh null")
        submission.assignment = get_object_or_404(
            Assignment, pk=data["assignment_id"]
        )

    if "student_id" in data:
        if data["student_id"] is None:
            raise HttpError(400, "Student tidak boleh null")
        submission.student = get_student(data["student_id"])

    if not Enrollment.objects.filter(
        student_id=submission.student_id,
        course_id=submission.assignment.course_id,
    ).exists():
        raise HttpError(
            403, "Mahasiswa belum terdaftar pada Course tugas ini"
        )

    if "content" in data:
        if data["content"] is None:
            raise HttpError(400, "Content tidak boleh null")
        submission.content = data["content"]

    if "grade" in data:
        grade = data["grade"]
        if grade is not None:
            if not grade.is_finite() or not (0 <= grade <= 100):
                raise HttpError(400, "Nilai harus antara 0 dan 100")
            if grade != grade.quantize(Decimal("0.01")):
                raise HttpError(400, "Nilai maksimal dua angka desimal")
        submission.grade = grade

    with transaction.atomic():
        if submission.pk is None:
            submission.save()
        elif user.role == "LECTURER":
            submission.save(update_fields=["grade"])
        elif user.role == "STUDENT":
            submission.save(update_fields=["content"])
        else:
            submission.save()
    return to_submission_out(submission)


@api.get("/submissions", auth=jwt_auth, response=list[SubmissionOut])
def list_submissions(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    submissions = Submission.objects.select_related(
        "assignment__course", "student"
    )
    if request.auth.role == "STUDENT":
        submissions = submissions.filter(student=request.auth)
    elif request.auth.role == "LECTURER":
        submissions = submissions.filter(
            assignment__course__lecturer=request.auth
        )
    elif request.auth.role != "ADMIN":
        raise HttpError(403, "Forbidden")
    submissions = submissions.order_by("id")[:limit]
    return [to_submission_out(submission) for submission in submissions]


@api.get(
    "/submissions/{submission_id}",
    auth=jwt_auth,
    response=SubmissionOut,
)
def detail_submission(request, submission_id: int):
    submission = get_object_or_404(
        Submission.objects.select_related(
            "assignment__course", "student"
        ),
        pk=submission_id,
    )
    if not can_view_submission(request.auth, submission):
        raise HttpError(403, "Forbidden")
    return to_submission_out(submission)


@api.post("/submissions", auth=jwt_auth, response={201: SubmissionOut})
def create_submission(request, payload: SubmissionIn):
    require_roles(request.auth, "ADMIN", "STUDENT")
    result = save_submission(
        Submission(),
        schema_data(payload, exclude_unset=True),
        request.auth,
    )
    return 201, result


@api.put(
    "/submissions/{submission_id}",
    auth=jwt_auth,
    response=SubmissionOut,
)
def update_submission(
    request, submission_id: int, payload: SubmissionIn
):
    require_roles(request.auth, "ADMIN", "STUDENT")
    submission = get_object_or_404(
        Submission.objects.select_related(
            "assignment__course", "student"
        ),
        pk=submission_id,
    )
    if not can_view_submission(request.auth, submission):
        raise HttpError(403, "Forbidden")
    return save_submission(
        submission,
        schema_data(payload, exclude_unset=True),
        request.auth,
    )


@api.patch(
    "/submissions/{submission_id}",
    auth=jwt_auth,
    response=SubmissionOut,
)
def patch_submission(
    request, submission_id: int, payload: SubmissionPatch
):
    require_roles(request.auth, "ADMIN", "LECTURER", "STUDENT")
    submission = get_object_or_404(
        Submission.objects.select_related(
            "assignment__course", "student"
        ),
        pk=submission_id,
    )
    if not can_view_submission(request.auth, submission):
        raise HttpError(403, "Forbidden")
    return save_submission(
        submission,
        schema_data(payload, exclude_unset=True),
        request.auth,
    )


@api.delete(
    "/submissions/{submission_id}",
    auth=jwt_auth,
    response={204: None},
)
def delete_submission(request, submission_id: int):
    require_roles(request.auth, "ADMIN")
    submission = get_object_or_404(Submission, pk=submission_id)
    submission.delete()
    return 204, None