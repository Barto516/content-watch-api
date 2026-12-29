from rest_framework import status

from contents.queries import MAX_LISTED_REVISIONS
from contents.services import edit_content
from contents.tests.samples import ContentTestCase


class ChangesTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.content = self.create_content()
        self.watch(self.content)

    def get_changes(self, **params):
        return self.client.get(
            f"/api/contents/{self.content.pk}/changes/", params
        )

    def test_show_exactly_what_changed(self):
        edit_content(
            self.content.pk, self.author, body="Tea: 11\nCoffee: 12\nCake: 9"
        )
        edit_content(self.content.pk, self.author, title="New prices")

        data = self.get_changes().data

        self.assertEqual(data["since_version"], 1)
        self.assertEqual(data["changes_count"], 2)
        self.assertEqual(data["title_before"], "Price list")
        self.assertEqual(data["title_after"], "New prices")
        self.assertEqual(
            data["body_changes"], ["-Tea: 10", "+Tea: 11", "+Cake: 9"]
        )
        self.assertEqual(
            [
                (revision["version"], revision["changed_fields"])
                for revision in data["revisions"]
            ],
            [(3, ["title"]), (2, ["body"])],
        )
        self.assertEqual(data["revisions"][0]["edited_by"], "Adam Lis")

    def test_checking_changes_does_not_count_as_seen(self):
        self.edit(self.content)

        self.get_changes()

        self.assertEqual(len(self.get_changed()), 1)

    def test_link_from_reading_works_after_reading(self):
        self.edit(self.content, times=2)
        url = self.read(self.content)["changes_url"]

        self.assertEqual(self.get_changes().data["changes_count"], 0)
        self.assertEqual(self.client.get(url).data["changes_count"], 2)

    def test_without_watching_everything_is_compared(self):
        self.edit(self.content, times=2)
        self.client.force_authenticate(None)

        self.assertEqual(self.get_changes().data["since_version"], 1)

    def test_long_history_is_shortened(self):
        self.edit(self.content, times=MAX_LISTED_REVISIONS + 5)

        data = self.get_changes().data

        self.assertEqual(data["changes_count"], MAX_LISTED_REVISIONS + 5)
        self.assertEqual(len(data["revisions"]), MAX_LISTED_REVISIONS)

    def test_wrong_version(self):
        for since in (0, 2, "x"):
            with self.subTest(since=since):
                response = self.get_changes(since=since)

                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
