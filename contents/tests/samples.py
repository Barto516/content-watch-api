from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from contents.models import Content
from contents.services import create_content, edit_content
from users.models import User

LOCAL_CACHE = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}


def create_user(email: str = "anna@example.com", **params) -> User:
    return User.objects.create(email=email, **params)


@override_settings(CACHES=LOCAL_CACHE)
class ContentTestCase(APITestCase):
    """The author writes, the reader watches."""

    def setUp(self):
        cache.clear()
        self.author = create_user(
            "author@example.com", first_name="Adam", last_name="Lis"
        )
        self.reader = create_user("reader@example.com")
        self.client.force_authenticate(self.reader)

    def create_content(self, **fields) -> Content:
        defaults = {"title": "Price list", "body": "Tea: 10\nCoffee: 12"}
        return create_content(self.author, **{**defaults, **fields})

    def edit(self, content: Content, times: int = 1) -> None:
        for _ in range(times):
            content.refresh_from_db()
            edit_content(
                content.pk,
                self.author,
                body=f"{content.body}\nLine {content.version}",
            )

    def watch(self, content: Content):
        return self.client.post(f"/api/contents/{content.pk}/watch/")

    def read(self, content: Content) -> dict:
        return self.client.get(f"/api/contents/{content.pk}/").data

    def get_changed(self, **params) -> list[dict]:
        response = self.client.get(
            "/api/watched/", {"changed": "true", **params}
        )
        return response.data["results"]
