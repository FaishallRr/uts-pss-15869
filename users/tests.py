from django.test import TestCase

from users.models import User


class UserManagerTest(TestCase):
    def test_superuser_has_admin_api_role(self):
        user = User.objects.create_superuser(
            username="api_admin",
            email="admin@example.com",
            password="TestPass123!",
        )

        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, User.Role.ADMIN)
