from django.test import TestCase

from contents.services import create_content, start_watching
from contents.tests.samples import create_user


class AdminTests(TestCase):
    def test_everything_is_read_only(self):
        admin = create_user(
            "admin@example.com", is_staff=True, is_superuser=True
        )
        content = create_content(admin, title="Title", body="Body")
        start_watching(admin, content)
        self.client.force_login(admin)
        cases = {
            "content": content,
            "revision": content.revisions.get(),
            "subscription": content.subscriptions.get(),
        }

        for model, saved_object in cases.items():
            with self.subTest(model=model):
                url = f"/admin/contents/{model}/"

                self.assertContains(self.client.get(url), "Title")
                self.assertContains(
                    self.client.get(f"{url}{saved_object.pk}/change/"),
                    str(saved_object),
                )
                self.assertEqual(
                    self.client.get(f"{url}add/").status_code, 403
                )
