from django.test import TestCase, override_settings
from django.utils import timezone

from catalog.models import (
    Assignment,
    Course,
    Enrollment,
    Lesson,
    Submission,
)
from users.models import User
from users.security import create_access_token


class Modul8SecurityTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_test",
            password="TestPass123!",
            role=User.Role.ADMIN,
        )
        self.lecturer_a = User.objects.create_user(
            username="lecturer_a",
            password="TestPass123!",
            role=User.Role.LECTURER,
        )
        self.lecturer_b = User.objects.create_user(
            username="lecturer_b",
            password="TestPass123!",
            role=User.Role.LECTURER,
        )
        self.student_a = User.objects.create_user(
            username="student_a",
            password="TestPass123!",
            role=User.Role.STUDENT,
        )
        self.student_b = User.objects.create_user(
            username="student_b",
            password="TestPass123!",
            role=User.Role.STUDENT,
        )
        self.course_a = Course.objects.create(
            code="COURSE_A",
            title="Course A",
            lecturer=self.lecturer_a,
        )
        self.course_b = Course.objects.create(
            code="COURSE_B",
            title="Course B",
            lecturer=self.lecturer_b,
        )
        self.enrollment = Enrollment.objects.create(
            student=self.student_a,
            course=self.course_a,
        )
        self.lesson = Lesson.objects.create(
            course=self.course_a,
            title="Lesson A",
            content="Materi",
            order=1,
        )
        self.assignment = Assignment.objects.create(
            course=self.course_a,
            title="Tugas A",
            deadline=timezone.now(),
        )
        self.submission = Submission.objects.create(
            assignment=self.assignment,
            student=self.student_a,
            content="Jawaban",
        )

    def auth(self, user):
        return {
            "HTTP_AUTHORIZATION": (
                f"Bearer {create_access_token(user)}"
            )
        }

    def test_login_and_me_require_valid_credentials_and_token(self):
        response = self.client.post(
            "/api/auth/login",
            data={"username": "student_a", "password": "TestPass123!"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["token_type"], "bearer")

        response = self.client.get(
            "/api/auth/me",
            HTTP_AUTHORIZATION=f"Bearer {response.json()['access_token']}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], User.Role.STUDENT)

        response = self.client.post(
            "/api/auth/login",
            data={"username": "student_a", "password": "wrong"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_me_rejects_missing_or_invalid_token(self):
        self.assertEqual(
            self.client.get("/api/auth/me").status_code,
            401,
        )
        self.assertEqual(
            self.client.get(
                "/api/auth/me",
                HTTP_AUTHORIZATION="Bearer invalid",
            ).status_code,
            401,
        )

    @override_settings(JWT_ACCESS_MINUTES=-1)
    def test_expired_jwt_is_rejected(self):
        response = self.client.get(
            "/api/auth/me",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 401)

    def test_protected_lesson_endpoint_rejects_missing_token(self):
        response = self.client.get("/api/lessons")
        self.assertEqual(response.status_code, 401)

    def test_course_reads_remain_public_and_student_cannot_create(self):
        self.assertEqual(self.client.get("/api/courses").status_code, 200)

        response = self.client.post(
            "/api/courses",
            data={
                "code": "STUDENT_COURSE",
                "title": "Forbidden",
                "lecturer_id": self.lecturer_a.pk,
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 403)

    def test_lecturer_cannot_edit_or_transfer_another_lecturers_course(self):
        response = self.client.patch(
            f"/api/courses/{self.course_b.pk}",
            data={"title": "Takeover"},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.patch(
            f"/api/courses/{self.course_a.pk}",
            data={"lecturer_id": self.lecturer_b.pk},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 403)

    def test_enrollment_is_self_service_and_duplicate_returns_conflict(self):
        response = self.client.post(
            "/api/enrollments",
            data={
                "student_id": self.student_b.pk,
                "course_id": self.course_a.pk,
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            "/api/enrollments",
            data={
                "student_id": self.student_a.pk,
                "course_id": self.course_a.pk,
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 409)

        response = self.client.get(
            "/api/enrollments",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()], [
            self.enrollment.pk
        ])

    def test_lecturer_enrollment_list_is_limited_to_owned_courses(self):
        outside_enrollment = Enrollment.objects.create(
            student=self.student_b,
            course=self.course_b,
        )

        response = self.client.get(
            "/api/enrollments",
            **self.auth(self.lecturer_a),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.json()],
            [self.enrollment.pk],
        )
        self.assertNotIn(
            outside_enrollment.pk,
            [row["id"] for row in response.json()],
        )

    def test_lessons_are_scoped_and_cannot_move_to_unowned_course(self):
        response = self.client.get(
            f"/api/courses/{self.course_a.pk}/lessons",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"/api/lessons/{self.lesson.pk}",
            **self.auth(self.student_b),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.put(
            f"/api/lessons/{self.lesson.pk}",
            data={
                "course_id": self.course_b.pk,
                "title": "Moved",
                "content": "Content",
                "order": 1,
            },
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_create_lessons_or_assignments(self):
        lesson_response = self.client.post(
            "/api/lessons",
            data={
                "course_id": self.course_a.pk,
                "title": "Forbidden lesson",
                "content": "Content",
                "order": 2,
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )
        assignment_response = self.client.post(
            "/api/assignments",
            data={
                "course_id": self.course_a.pk,
                "title": "Forbidden assignment",
                "description": "",
                "deadline": timezone.now().isoformat(),
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )

        self.assertEqual(lesson_response.status_code, 403)
        self.assertEqual(assignment_response.status_code, 403)

    def test_lesson_collection_filters_access_before_limit(self):
        outside_course = Course.objects.create(
            code="AAA_OUTSIDE",
            title="Not enrolled",
            lecturer=self.lecturer_b,
        )
        outside_lesson = Lesson.objects.create(
            course=outside_course,
            title="Hidden lesson",
            content="Must not leak",
            order=1,
        )

        response = self.client.get(
            "/api/lessons?limit=1",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertNotEqual(response.json()[0]["id"], outside_lesson.pk)
        self.assertEqual(response.json()[0]["id"], self.lesson.pk)

    def test_assignment_move_with_submission_is_rejected(self):
        own_course = Course.objects.create(
            code="COURSE_A2",
            title="Another owned course",
            lecturer=self.lecturer_a,
        )
        response = self.client.patch(
            f"/api/assignments/{self.assignment.pk}",
            data={"course_id": own_course.pk},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 409)

    def test_assignment_and_submission_collections_are_scoped(self):
        self.assertEqual(
            self.client.get(
                f"/api/assignments/{self.assignment.pk}",
                **self.auth(self.student_a),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                f"/api/assignments/{self.assignment.pk}",
                **self.auth(self.student_b),
            ).status_code,
            403,
        )
        response = self.client.patch(
            f"/api/assignments/{self.assignment.pk}",
            data={"title": "Other lecturer"},
            content_type="application/json",
            **self.auth(self.lecturer_b),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            "/api/submissions",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.json()],
            [self.submission.pk],
        )

    def test_submission_requires_membership_and_correct_grading_lecturer(self):
        response = self.client.post(
            "/api/submissions",
            data={
                "assignment_id": self.assignment.pk,
                "student_id": self.student_b.pk,
                "content": "Jawaban",
            },
            content_type="application/json",
            **self.auth(self.student_b),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            "/api/submissions",
            data={
                "assignment_id": self.assignment.pk,
                "student_id": self.student_a.pk,
                "content": "Jawaban baru",
                "grade": 0,
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"grade": 90},
            content_type="application/json",
            **self.auth(self.lecturer_b),
        )
        self.assertEqual(response.status_code, 403)

    def test_enrolled_student_can_create_own_submission(self):
        response = self.client.post(
            "/api/submissions",
            data={
                "assignment_id": self.assignment.pk,
                "student_id": self.student_a.pk,
                "content": "Jawaban baru",
            },
            content_type="application/json",
            **self.auth(self.student_a),
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["student_id"], self.student_a.pk)
        self.assertIsNone(response.json()["grade"])

    def test_submission_visibility_revision_and_grading_rules(self):
        response = self.client.get(
            f"/api/submissions/{self.submission.pk}",
            **self.auth(self.student_b),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"content": "Jawaban revisi"},
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"content": "Dosen mengubah jawaban"},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"grade": 101},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"grade": 89.555},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"grade": 89.5},
            content_type="application/json",
            **self.auth(self.lecturer_a),
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.patch(
            f"/api/submissions/{self.submission.pk}",
            data={"content": "After grading"},
            content_type="application/json",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 403)

    def test_only_admin_can_delete_submission(self):
        response = self.client.delete(
            f"/api/submissions/{self.submission.pk}",
            **self.auth(self.student_a),
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.delete(
            f"/api/submissions/{self.submission.pk}",
            **self.auth(self.admin),
        )
        self.assertEqual(response.status_code, 204)
