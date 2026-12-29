from io import StringIO

from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import override_settings
from rest_framework.test import APITestCase

from contents.models import Content
from contents.tests.samples import LOCAL_CACHE, ContentTestCase
from users.models import User


class LoadTestCommandTests(ContentTestCase):
    def test_measure_and_leave_nothing_behind(self):
        output = StringIO()

        call_command(
            "load_test",
            users=5,
            contents=20,
            watched=3,
            repeat=2,
            stdout=output,
        )

        self.assertIn("5 users, 20 contents, 20 watched", output.getvalue())
        self.assertIn("What changed for me", output.getvalue())
        self.assertEqual(Content.objects.count(), 0)
        self.assertEqual(User.objects.count(), 2)


@override_settings(CACHES=LOCAL_CACHE)
class DemoCommandTests(APITestCase):
    def test_reader_has_missed_a_few_changes(self):
        cache.clear()
        output = StringIO()

        call_command("create_demo", stdout=output)

        password = output.getvalue().split("them: ")[1].split()[0]
        response = self.client.post(
            "/api/users/token/",
            {"email": "reader@example.com", "password": password},
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.data['access']}"
        )
        changed = self.client.get("/api/watched/?changed=true").data["results"]
        self.assertEqual(
            {
                entry["content"]["title"]: entry["changes_count"]
                for entry in changed
            },
            {"Python Developer": 3, "How to store passwords": 1},
        )

        with self.assertRaises(CommandError):
            call_command("create_demo")
