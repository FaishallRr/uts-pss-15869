from django.test import TestCase
from django.core.cache import cache
from django.utils import timezone

from catalog.models import Assignment, Course, Enrollment, Lesson
from users.models import User
from users.security import create_access_token


class CacheWeek9Test(TestCase):
    def setUp(self):
        self.lecturer = User.objects.create_user(
            username="cache_owner",
            password="test12345",
            role="LECTURER",
        )
        self.other = User.objects.create_user(
            username="cache_other",
            password="test12345",
            role="LECTURER",
        )
        self.student = User.objects.create_user(
            username="cache_student",
            password="test12345",
            role="STUDENT",
        )
        self.outsider = User.objects.create_user(
            username="cache_outsider",
            password="test12345",
            role="STUDENT",
        )
        self.course = Course.objects.create(
            code="CACHE_TEST",
            title="Judul Lama",
            lecturer=self.lecturer,
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            title="Lesson Lama",
            content="Materi lama",
            order=1,
        )
        self.assignment = Assignment.objects.create(
            course=self.course,
            title="Tugas Lama",
            deadline=timezone.now(),
        )
        self.url = f"/api/courses/{self.course.pk}"
        self.key = f"course:detail:{self.course.pk}"
        self.lesson_key = f"course:lessons:{self.course.pk}"
        self.assignment_key = f"course:assignments:{self.course.pk}"
        self.keys = [self.key, self.lesson_key, self.assignment_key, "week9:test:crud"] + [
            f"courses:list:limit:{n}"
            for n in range(1, 101)
        ]
        cache.delete_many(self.keys)
        self.addCleanup(cache.delete_many, self.keys)

    def auth(self, user):
        return {
            "HTTP_AUTHORIZATION": "Bearer " + create_access_token(user)
        }

    def test_set_get_delete(self):
        cache.set("week9:test:crud", {"ok": True}, timeout=60)
        self.assertEqual(cache.get("week9:test:crud"), {"ok": True})
        cache.delete("week9:test:crud")
        self.assertIsNone(cache.get("week9:test:crud"))

    def test_detail_miss_hit(self):
        self.assertIsNone(cache.get(self.key))
        with self.assertNumQueries(1):
            r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(cache.get(self.key), r.json())
        with self.assertNumQueries(0):
            r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)

    def test_patch_invalidation(self):
        self.client.get(self.url)
        for n in (5, 10):
            self.client.get(f"/api/courses?limit={n}")
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.patch(
                self.url,
                data={"title": "Judul Baru"},
                content_type="application/json",
                **self.auth(self.lecturer),
            )
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(cache.get(self.key))
        for n in (5, 10):
            self.assertIsNone(cache.get(f"courses:list:limit:{n}"))
        self.assertEqual(
            self.client.get(self.url).json()["title"],
            "Judul Baru",
        )

    def test_other_lecturer_forbidden(self):
        self.client.get(self.url)
        r = self.client.patch(
            self.url,
            data={"title": "Ditolak"},
            content_type="application/json",
            **self.auth(self.other),
        )
        self.assertEqual(r.status_code, 403)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Judul Lama")

    def test_delete_invalidation(self):
        self.client.get(self.url)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.delete(self.url, **self.auth(self.lecturer))
        self.assertEqual(r.status_code, 204)
        self.assertIsNone(cache.get(self.key))
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_lesson_cache_miss_hit_and_invalidation(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        url = f"/api/courses/{self.course.pk}/lessons"
        self.assertIsNone(cache.get(self.lesson_key))

        first = self.client.get(url, **self.auth(self.student))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(cache.get(self.lesson_key), first.json())

        second = self.client.get(url, **self.auth(self.student))
        self.assertEqual(second.json(), first.json())

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(
                f"/api/lessons/{self.lesson.pk}",
                data={"title": "Lesson Baru"},
                content_type="application/json",
                **self.auth(self.lecturer),
            )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(cache.get(self.lesson_key))
        self.assertEqual(
            self.client.get(url, **self.auth(self.student)).json()["lessons"][0]["title"],
            "Lesson Baru",
        )

    def test_assignment_cache_miss_hit_and_invalidation(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        url = f"/api/courses/{self.course.pk}/assignments"
        self.assertIsNone(cache.get(self.assignment_key))

        first = self.client.get(url, **self.auth(self.student))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(cache.get(self.assignment_key), first.json())

        self.assertEqual(
            self.client.get(url, **self.auth(self.student)).json(),
            first.json(),
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(
                f"/api/assignments/{self.assignment.pk}",
                data={"title": "Tugas Baru"},
                content_type="application/json",
                **self.auth(self.lecturer),
            )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(cache.get(self.assignment_key))
        self.assertEqual(
            self.client.get(url, **self.auth(self.student)).json()[0]["title"],
            "Tugas Baru",
        )

    def test_cached_content_requires_token(self):
        self.client.get(f"/api/courses/{self.course.pk}/lessons", **self.auth(self.lecturer))
        self.client.get(f"/api/courses/{self.course.pk}/assignments", **self.auth(self.lecturer))

        self.assertEqual(
            self.client.get(f"/api/courses/{self.course.pk}/lessons").status_code,
            401,
        )
        self.assertEqual(
            self.client.get(f"/api/courses/{self.course.pk}/assignments").status_code,
            401,
        )

    def test_cached_content_checks_membership(self):
        Enrollment.objects.create(student=self.student, course=self.course)
        lessons_url = f"/api/courses/{self.course.pk}/lessons"
        assignments_url = f"/api/courses/{self.course.pk}/assignments"
        self.client.get(lessons_url, **self.auth(self.student))
        self.client.get(assignments_url, **self.auth(self.student))

        self.assertEqual(
            self.client.get(lessons_url, **self.auth(self.outsider)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(assignments_url, **self.auth(self.outsider)).status_code,
            403,
        )

        Enrollment.objects.filter(student=self.student, course=self.course).delete()
        self.assertEqual(
            self.client.get(lessons_url, **self.auth(self.student)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(assignments_url, **self.auth(self.student)).status_code,
            403,
        )

    def test_session_demo_increments_visits(self):
        self.assertEqual(
            self.client.get("/session-demo/").json(),
            {"visits": 1},
        )
        self.assertEqual(
            self.client.get("/session-demo/").json(),
            {"visits": 2},
        )
