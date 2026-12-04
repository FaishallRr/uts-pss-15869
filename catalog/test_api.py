from django.test import TestCase # type: ignore[import-not-found]
from users.models import User
from catalog.models import Course, Lesson, Enrollment
from users.security import create_access_token


class CourseAPITest(TestCase):
    def setUp(self):
        self.lecturer = User.objects.create_user(
            username="api_lecturer", password="test12345", role="LECTURER"
        )
        self.course = Course.objects.create(
            code="API_TEST", title="Course API Test", lecturer=self.lecturer
        )
        self.auth = {
            "HTTP_AUTHORIZATION": (
                f"Bearer {create_access_token(self.lecturer)}"
            )
        }

    def test_list_courses(self):
        response = self.client.get("/api/courses?limit=5")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(row["code"] == "API_TEST" for row in response.json()))

    def test_detail_course(self):
        response = self.client.get(f"/api/courses/{self.course.id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "API_TEST")

    def test_course_not_found(self):
        response = self.client.get("/api/courses/99999999")
        self.assertEqual(response.status_code, 404)

    def test_put_course(self):
        response = self.client.put(
            f"/api/courses/{self.course.id}",
            data={
                "code": "API_UPDATED",
                "title": "Course Diperbarui",
                "lecturer_id": self.lecturer.id,
                "description": "Update dengan PUT",
                "is_active": True,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Course Diperbarui")

    def test_patch_course(self):
        response = self.client.patch(
            f"/api/courses/{self.course.id}",
            data={"title": "Judul Baru"},
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Judul Baru")
        self.assertEqual(self.course.code, "API_TEST")

    def test_delete_course(self):
        response = self.client.delete(
            f"/api/courses/{self.course.id}", **self.auth
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Course.objects.filter(id=self.course.id).exists())


class LessonAPITest(TestCase):
    def setUp(self):
        self.lecturer = User.objects.create_user(
            username="lesson_lecturer", password="test12345", role="LECTURER"
        )
        self.course = Course.objects.create(
            code="LESSON01", title="Course Lesson", lecturer=self.lecturer
        )
        self.auth = {
            "HTTP_AUTHORIZATION": (
                f"Bearer {create_access_token(self.lecturer)}"
            )
        }

    def test_create_lesson(self):
        response = self.client.post(
            "/api/lessons",
            data={
                "course_id": self.course.id,
                "title": "Lesson Baru",
                "content": "Materi lesson baru",
                "order": 1,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["title"], "Lesson Baru")
        self.assertTrue(
            Lesson.objects.filter(course=self.course, order=1).exists()
        )

    def test_update_lesson_put(self):
        lesson = Lesson.objects.create(
            course=self.course, title="Lesson Lama", content="Lama", order=1
        )
        response = self.client.put(
            f"/api/lessons/{lesson.id}",
            data={
                "course_id": self.course.id,
                "title": "Lesson Diperbarui",
                "content": "Materi baru",
                "order": 2,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200)
        lesson.refresh_from_db()
        self.assertEqual(lesson.title, "Lesson Diperbarui")
        self.assertEqual(lesson.order, 2)

    def test_delete_lesson(self):
        lesson = Lesson.objects.create(
            course=self.course, title="Lesson Hapus", content="Hapus", order=1
        )
        response = self.client.delete(
            f"/api/lessons/{lesson.id}", **self.auth
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Lesson.objects.filter(id=lesson.id).exists())

    def test_create_lesson_course_not_found(self):
        response = self.client.post(
            "/api/lessons",
            data={
                "course_id": 99999999,
                "title": "Lesson Tanpa Course",
                "content": "Tidak ada course",
                "order": 1,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            Lesson.objects.filter(title="Lesson Tanpa Course").exists()
        )


class EnrollmentAPITest(TestCase):
    def setUp(self):
        self.lecturer = User.objects.create_user(
            username="enroll_lecturer", password="test12345", role="LECTURER"
        )
        self.student = User.objects.create_user(
            username="enroll_student", password="test12345", role="STUDENT"
        )
        self.course = Course.objects.create(
            code="ENROLL01", title="Course Enrollment", lecturer=self.lecturer
        )
        self.auth = {
            "HTTP_AUTHORIZATION": (
                f"Bearer {create_access_token(self.student)}"
            )
        }

    def test_create_enrollment(self):
        response = self.client.post(
            "/api/enrollments",
            data={
                "student_id": self.student.id,
                "course_id": self.course.id,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Enrollment.objects.filter(
                student=self.student, course=self.course
            ).exists()
        )

    def test_create_enrollment_duplicate(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        response = self.client.post(
            "/api/enrollments",
            data={
                "student_id": self.student.id,
                "course_id": self.course.id,
            },
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            Enrollment.objects.filter(
                student=self.student, course=self.course
            ).count(),
            1,
        )

