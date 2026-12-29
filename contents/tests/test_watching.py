from django.db import connection
from rest_framework import status

from contents.models import Subscription
from contents.services import edit_content, mark_as_seen
from contents.tests.samples import ContentTestCase, create_user


class WatchingTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.content = self.create_content()

    def test_old_changes_are_not_new_for_new_watcher(self):
        self.edit(self.content, times=3)

        response = self.watch(self.content)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Subscription.objects.get().last_seen_version, 4)
        self.assertEqual(self.get_changed(), [])

    def test_watching_again_does_not_hide_changes(self):
        self.watch(self.content)
        self.edit(self.content)

        response = self.watch(self.content)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(len(self.get_changed()), 1)

    def test_stop_watching(self):
        url = f"/api/contents/{self.content.pk}/watch/"
        self.watch(self.content)
        self.edit(self.content)

        for _ in range(2):
            response = self.client.delete(url)

            self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.assertEqual(self.get_changed(), [])

    def test_browsable_api_shows_only_a_button(self):
        response = self.client.get(
            f"/api/contents/{self.content.pk}/watch/",
            headers={"Accept": "text/html"},
        )

        self.assertNotContains(response, 'name="title"', status_code=405)

    def test_login_required(self):
        self.client.force_authenticate(None)
        url = f"/api/contents/{self.content.pk}/watch/"

        for response in (
            self.client.post(url),
            self.client.delete(url),
            self.client.get("/api/watched/"),
            self.client.get("/api/watched/summary/"),
        ):
            with self.subTest(response=response):
                self.assertEqual(
                    response.status_code, status.HTTP_401_UNAUTHORIZED
                )


class SeenVersionTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.content = self.create_content()
        self.watch(self.content)

    def test_story_from_the_task(self):
        """Open, someone edits, come back, see that it changed."""
        self.read(self.content)
        self.assertEqual(self.get_changed(), [])

        self.edit(self.content)
        self.assertEqual(len(self.get_changed()), 1)

        self.assertEqual(self.read(self.content)["version"], 2)
        self.assertEqual(self.get_changed(), [])

    def test_many_changes_give_one_entry_with_a_number(self):
        self.edit(self.content, times=5)

        entry = self.get_changed()[0]

        self.assertEqual(len(self.get_changed()), 1)
        self.assertEqual(entry["changes_count"], 5)
        self.assertEqual(entry["last_seen_version"], 1)
        self.assertEqual(entry["content"]["version"], 6)

    def test_reading_shows_what_was_missed_only_once(self):
        self.edit(self.content, times=2)

        first = self.read(self.content)
        second = self.read(self.content)

        self.assertEqual(first["changes_since_last_visit"], 2)
        self.assertTrue(first["changes_url"].endswith("/changes/?since=1"))
        self.assertEqual(second["changes_since_last_visit"], 0)

    def test_change_made_during_reading_is_not_lost(self):
        old_version = self.content
        self.edit(old_version)
        received = type(old_version).objects.get(pk=old_version.pk)
        self.edit(old_version)

        mark_as_seen(self.reader, received)

        self.assertEqual(received.version, 2)
        self.assertEqual(self.get_changed()[0]["changes_count"], 1)

    def test_slow_request_does_not_move_the_user_back(self):
        received_earlier = type(self.content).objects.get(pk=self.content.pk)
        self.edit(self.content)
        self.read(self.content)

        mark_as_seen(self.reader, received_earlier)

        self.assertEqual(self.get_changed(), [])

    def test_two_tabs_opened_at_the_same_time(self):
        """The faster tab is not moved back by the slower one."""
        self.edit(self.content)
        slower_tab = type(self.content).objects.get(pk=self.content.pk)
        self.edit(self.content)

        def faster_tab(execute, sql, params, many, context):
            if sql.startswith("UPDATE"):
                with connection.cursor() as cursor:
                    cursor.cursor.execute(
                        "UPDATE contents_subscription SET last_seen_version=3"
                    )
            return execute(sql, params, many, context)

        with connection.execute_wrapper(faster_tab):
            mark_as_seen(self.reader, slower_tab)

        self.assertEqual(self.get_changed(), [])

    def test_list_does_not_count_as_seen(self):
        self.edit(self.content)

        entry = self.client.get("/api/contents/").data["results"][0]

        self.assertTrue(entry["is_watched"])
        self.assertTrue(entry["has_changed"])
        self.assertNotIn("body", entry)
        self.assertEqual(len(self.get_changed()), 1)

    def test_reading_by_others_changes_nothing(self):
        self.edit(self.content)

        for user in (None, create_user("other@example.com")):
            self.client.force_authenticate(user)
            data = self.read(self.content)

            self.assertFalse(data["is_watched"])
            self.assertIsNone(data["changes_since_last_visit"])

        self.client.force_authenticate(self.reader)
        self.assertEqual(len(self.get_changed()), 1)

    def test_own_edit_is_not_new_for_the_editor(self):
        self.client.force_authenticate(self.author)
        self.watch(self.content)

        self.edit(self.content)

        self.assertEqual(self.get_changed(), [])

    def test_own_edit_does_not_hide_changes_of_others(self):
        self.client.force_authenticate(self.author)
        self.watch(self.content)
        admin = create_user("admin@example.com", is_staff=True)
        edit_content(self.content.pk, admin, title="Edited by admin")

        self.edit(self.content)

        self.assertEqual(self.get_changed()[0]["changes_count"], 2)


class WatchedListTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.changed, self.same, self.not_watched = (
            self.create_content(title=title)
            for title in ("Changed", "Same", "Not watched")
        )
        self.watch(self.changed)
        self.watch(self.same)
        self.edit(self.changed)
        self.edit(self.not_watched)

    def get_titles(self, **params) -> list[str]:
        response = self.client.get("/api/watched/", params)
        return [
            entry["content"]["title"] for entry in response.data["results"]
        ]

    def test_filter_by_change(self):
        self.assertEqual(self.get_titles(), ["Changed", "Same"])
        self.assertEqual(self.get_titles(changed="true"), ["Changed"])
        self.assertEqual(self.get_titles(changed="false"), ["Same"])

    def test_admin_can_check_what_changed_for_user_x(self):
        admin = create_user("admin@example.com", is_staff=True)
        self.client.force_authenticate(admin)

        self.assertEqual(self.get_titles(), [])
        self.assertEqual(
            self.get_titles(user_id=self.reader.pk, changed="true"),
            ["Changed"],
        )

    def test_user_cannot_check_others(self):
        response = self.client.get(
            "/api/watched/", {"user_id": self.author.pk}
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.get_titles(user_id=self.reader.pk), ["Changed", "Same"]
        )

    def test_wrong_parameters(self):
        for params in ({"changed": "maybe"}, {"user_id": "anna"}):
            with self.subTest(params=params):
                response = self.client.get("/api/watched/", params)

                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
