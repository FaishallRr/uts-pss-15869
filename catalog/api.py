from datetime import datetime

from ninja import NinjaAPI  # type: ignore[import-not-found]
from ninja import Schema # type: ignore[import-not-found]
from django.shortcuts import get_object_or_404 # type: ignore[import-not-found]
from catalog.models import Course
from catalog.models import Lesson
from catalog.models import Enrollment
from django.db import IntegrityError, transaction # type: ignore[import-not-found]
from ninja.errors import HttpError #type: ignore[import-not-found]
from users.models import User
from typing import Optional


# ==============================================================================
# Endpoint Pertama

api = NinjaAPI(title="Simple LMS API", version="1.0")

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
    courses = Course.objects.select_related("lecturer").order_by("code")[:limit]
    return [to_course_out(course) for course in courses]

@api.get("/courses/{course_id}", response=CourseOut)

def detail_course(request, course_id: int):
    course = get_object_or_404(
        Course.objects.select_related("lecturer"), pk=course_id
    )
    return to_course_out(course)


# ==============================================================================
# API Course dan Lesson

@api.get("/courses/{course_id}/lessons")

def course_lessons(request, course_id: int):
    course = get_object_or_404(
        Course.objects.prefetch_related("lessons"), pk=course_id
    )
    return {
        "course_code": course.code,
        "lessons": [
            {"id": lesson.id, "title": lesson.title, "order": lesson.order}
            for lesson in course.lessons.all()
         ],
    }



# =============================================================================
#  POST: Menambah Course

class CourseIn(Schema):
    code: str
    title: str
    lecturer_id: int
    description: str = ""

@api.post("/courses", response={201: CourseOut})

def create_course(request, payload: CourseIn):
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

@api.put("/courses/{course_id}", response=CourseOut)
def update_course(request, course_id: int, payload: CourseUpdate):
    course = get_object_or_404(Course, pk=course_id)
    if not payload.code.strip() or not payload.title.strip():
        raise HttpError(400, "Kode dan judul wajib diisi")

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
    return to_course_out(course)

# =============================================================================
# PATCH — Memperbarui Sebagian Data Course

@api.patch("/courses/{course_id}", response=CourseOut)
def patch_course(request, course_id: int, payload: CoursePatch):
    course = get_object_or_404(Course, pk=course_id)

    if hasattr(payload, "model_dump"):
        data = payload.model_dump(exclude_unset=True)
    else:
        data = payload.dict(exclude_unset=True)

    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")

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

    return to_course_out(course)

# =============================================================================
# DELETE — Menghapus Course
@api.delete("/courses/{course_id}", response={204: None})
def delete_course(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    course.delete()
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


@api.get("/lessons", response=list[LessonOut])
def list_lessons(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    lessons = Lesson.objects.select_related("course").order_by(
        "course__code", "order"
    )[:limit]
    return [to_lesson_out(lesson) for lesson in lessons]


@api.get("/lessons/{lesson_id}", response=LessonOut)
def detail_lesson(request, lesson_id: int):
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"), pk=lesson_id
    )
    return to_lesson_out(lesson)


@api.post("/lessons", response={201: LessonOut})
def create_lesson(request, payload: LessonIn):
    if not payload.title.strip():
        raise HttpError(400, "Judul wajib diisi")
    if payload.order < 1:
        raise HttpError(400, "Order minimal 1")
    course = get_object_or_404(Course, pk=payload.course_id)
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
    return 201, to_lesson_out(lesson)


@api.put("/lessons/{lesson_id}", response=LessonOut)
def update_lesson(request, lesson_id: int, payload: LessonUpdate):
    lesson = get_object_or_404(Lesson, pk=lesson_id)
    if not payload.title.strip():
        raise HttpError(400, "Judul wajib diisi")
    if payload.order < 1:
        raise HttpError(400, "Order minimal 1")
    course = get_object_or_404(Course, pk=payload.course_id)
    lesson.course = course
    lesson.title = payload.title.strip()
    lesson.content = payload.content
    lesson.order = payload.order
    try:
        with transaction.atomic():
            lesson.save()
    except IntegrityError:
        raise HttpError(400, "Order sudah digunakan pada Course ini")
    return to_lesson_out(lesson)


@api.patch("/lessons/{lesson_id}", response=LessonOut)
def patch_lesson(request, lesson_id: int, payload: LessonPatch):
    lesson = get_object_or_404(Lesson, pk=lesson_id)
    if hasattr(payload, "model_dump"):
        data = payload.model_dump(exclude_unset=True)
    else:
        data = payload.dict(exclude_unset=True)
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")
    if "course_id" in data:
        lesson.course = get_object_or_404(Course, pk=data["course_id"])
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
    return to_lesson_out(lesson)


@api.delete("/lessons/{lesson_id}", response={204: None})
def delete_lesson(request, lesson_id: int):
    lesson = get_object_or_404(Lesson, pk=lesson_id)
    lesson.delete()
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


@api.get("/enrollments", response=list[EnrollmentOut])
def list_enrollments(request, limit: int = 20):
    limit = max(1, min(limit, 100))
    enrollments = Enrollment.objects.select_related(
        "student", "course"
    ).order_by("id")[:limit]
    return [to_enrollment_out(enrollment) for enrollment in enrollments]


@api.post("/enrollments", response={201: EnrollmentOut})
def create_enrollment(request, payload: EnrollmentIn):
    student = get_object_or_404(User, pk=payload.student_id)
    if student.role != User.Role.STUDENT:
        raise HttpError(
            400, "Hanya mahasiswa dengan role STUDENT yang dapat didaftarkan"
        )
    course = get_object_or_404(Course, pk=payload.course_id)
    try:
        with transaction.atomic():
            enrollment = Enrollment.objects.create(
                student=student,
                course=course,
            )
    except IntegrityError:
        raise HttpError(400, "Mahasiswa sudah terdaftar pada Course ini")
    return 201, to_enrollment_out(enrollment)


@api.delete("/enrollments/{enrollment_id}", response={204: None})
def delete_enrollment(request, enrollment_id: int):
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id)
    enrollment.delete()
    return 204, None