from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from contents.models import Content, Subscription
from contents.services import edit_content
from contents.tests.samples import ContentTestCase, create_user


class VersionTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.content = self.create_content()
        self.client.force_authenticate(self.author)

    def patch(self, **data):
        return self.client.patch(f"/api/contents/{self.content.pk}/", data)

    def test_new_content_has_version_1(self):
        response = self.client.post(
            "/api/contents/",
            {"kind": "OFFER", "title": "Junior developer", "body": "Remote"},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["version"], 1)
        self.assertEqual(response.data["author"], "Adam Lis")

        content = Content.objects.get(pk=response.data["id"])
        self.assertEqual(content.revisions.get().body, "Remote")

    def test_change_of_title_or_body_raises_version(self):
        for number, data in enumerate(
            ({"title": "New prices"}, {"body": "Tea: 11"}), start=2
        ):
            with self.subTest(data=data):
                response = self.patch(**data)

                self.assertEqual(response.data["version"], number)
                revision = self.content.revisions.get(version=number)
                self.assertEqual(revision.changed_fields, list(data))
                self.assertEqual(revision.edited_by, self.author)

    def test_saving_without_a_visible_change_is_not_a_change(self):
        cases = (
            {"title": "Price list", "body": "Tea: 10\nCoffee: 12"},
            {"title": "  Price list  "},
            {"body": "Tea: 10\r\nCoffee: 12"},
            {"kind": "DOCUMENT"},
            {},
        )

        for data in cases:
            with self.subTest(data=data):
                response = self.patch(**data)

                self.assertEqual(response.data["version"], 1)

        self.assertEqual(self.content.revisions.count(), 1)
        changed_at = Content.objects.get().changed_at
        self.assertEqual(changed_at, self.content.changed_at)
        self.assertEqual(Content.objects.get().kind, "DOCUMENT")

    def test_too_long_body_is_rejected(self):
        for body in ("a" * 50_001, "a\n" * 2001):
            with self.subTest(length=len(body)):
                response = self.patch(body=body)

                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
                self.assertIn("body", response.data)

        self.assertEqual(self.patch(body="a\n" * 2000).status_code, 200)

    def test_version_cannot_be_set_by_hand(self):
        response = self.patch(title="New prices", version=50)

        self.assertEqual(response.data["version"], 2)

    def test_only_author_or_admin_can_edit(self):
        cases = (
            (None, status.HTTP_401_UNAUTHORIZED),
            (self.reader, status.HTTP_403_FORBIDDEN),
            (create_user("admin@example.com", is_staff=True), 200),
            (self.author, status.HTTP_200_OK),
        )

        for user, expected_status in cases:
            with self.subTest(user=user):
                self.client.force_authenticate(user)

                response = self.patch(title=f"Title by {user}")

                self.assertEqual(response.status_code, expected_status)

    def test_cost_of_edit_does_not_depend_on_watching_users(self):
        def count_queries() -> int:
            self.content.refresh_from_db()
            with CaptureQueriesContext(connection) as queries:
                edit_content(
                    self.content.pk,
                    self.author,
                    title=f"Title {self.content.version}",
                )
            return len(queries)

        for_nobody = count_queries()
        Subscription.objects.bulk_create(
            Subscription(
                user=create_user(f"user{number}@example.com"),
                content=self.content,
                last_seen_version=1,
            )
            for number in range(20)
        )

        self.assertEqual(count_queries(), for_nobody)
