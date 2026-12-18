from django.core.cache import cache
from django.db import transaction


def invalidate_course_cache(course_id):
    keys = [
        f"course:detail:{course_id}",
        f"course:lessons:{course_id}",
        f"course:assignments:{course_id}",
    ]
    keys += [f"courses:list:limit:{n}" for n in range(1, 101)]
    transaction.on_commit(lambda: cache.delete_many(keys))


def invalidate_course_lessons_cache(*course_ids):
    keys = [f"course:lessons:{course_id}" for course_id in course_ids if course_id]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))


def invalidate_course_assignments_cache(*course_ids):
    keys = [
        f"course:assignments:{course_id}" for course_id in course_ids if course_id
    ]
    if keys:
        transaction.on_commit(lambda: cache.delete_many(keys))
