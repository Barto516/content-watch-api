from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from redis.exceptions import ConnectionError as RedisConnectionError

from contents.tests.samples import ContentTestCase

LIST_URLS = ("/api/contents/", "/api/watched/", "/api/watched/?changed=true")


class NumberOfQueriesTests(ContentTestCase):
    def add_watched(self, number: int) -> None:
        for _ in range(number):
            content = self.create_content()
            self.watch(content)
            self.edit(content)

    def test_lists_do_not_ask_for_every_row(self):
        limits = {"/api/contents/": 1}

        for number in (2, 8):
            self.add_watched(number)

            for url in LIST_URLS:
                # Watched contents are also counted for the pagination
                with (
                    self.subTest(url=url, number=number),
                    self.assertNumQueries(limits.get(url, 2)),
                ):
                    self.client.get(url)

    def test_reading_writes_only_when_there_is_something_new(self):
        self.add_watched(1)
        content = self.reader.subscriptions.get().content

        # Content with the author, subscription, update of the subscription
        with self.assertNumQueries(3):
            self.read(content)
        with self.assertNumQueries(2):
            self.read(content)


class SummaryCacheTests(ContentTestCase):
    def setUp(self):
        super().setUp()
        self.content = self.create_content()
        self.watch(self.content)

    def get_summary(self) -> dict:
        return self.client.get("/api/watched/summary/").data

    def test_second_request_does_not_use_the_database(self):
        self.assertEqual(self.get_summary(), {"watched": 1, "changed": 0})

        with self.assertNumQueries(0):
            self.get_summary()

    def test_own_actions_are_visible_at_once(self):
        self.edit(self.content)
        self.assertEqual(self.get_summary(), {"watched": 1, "changed": 1})

        self.read(self.content)
        self.assertEqual(self.get_summary(), {"watched": 1, "changed": 0})

        self.client.delete(f"/api/contents/{self.content.pk}/watch/")
        self.assertEqual(self.get_summary(), {"watched": 0, "changed": 0})

        self.watch(self.content)
        self.assertEqual(self.get_summary(), {"watched": 1, "changed": 0})

    def test_edit_by_others_is_visible_after_the_cache_expires(self):
        self.get_summary()
        self.edit(self.content)

        self.assertEqual(self.get_summary()["changed"], 0)
        cache.clear()
        self.assertEqual(self.get_summary()["changed"], 1)

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "content_watch.cache.SafeRedisCache",
                "LOCATION": "redis://localhost:1/0",
            }
        }
    )
    def test_api_works_without_redis(self):
        with patch(
            "redis.connection.ConnectionPool.get_connection",
            side_effect=RedisConnectionError,
        ):
            self.edit(self.content)
            self.assertEqual(self.get_summary()["changed"], 1)
            self.read(self.content)
            self.assertEqual(self.get_summary()["changed"], 0)
