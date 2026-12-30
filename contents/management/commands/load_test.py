import time
from collections.abc import Callable
from statistics import median

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandParser
from django.db import connection, transaction
from rest_framework.test import APIClient

from contents.models import Content, Subscription
from contents.queries import get_summary_key
from contents.services import create_content
from users.models import User

CREATE_USERS = """
INSERT INTO users_user (
    email, password, first_name, last_name,
    is_staff, is_superuser, is_active, date_joined
)
SELECT 'load-test-' || number || '@example.com', '!', '', '',
    false, false, true, now()
FROM generate_series(1, %(users)s) AS number
RETURNING id
"""

CREATE_CONTENTS = """
INSERT INTO contents_content (
    kind, title, body, author_id, version, changed_at, created_at
)
SELECT 'ARTICLE', 'Load test ' || number, repeat('Some text. ', 300),
    %(author)s, 3 + number %% 5, now() - number * interval '1 minute', now()
FROM generate_series(1, %(contents)s) AS number
RETURNING id
"""

# Every user gets different contents and has not seen up to 2 last versions
CREATE_SUBSCRIPTIONS = """
INSERT INTO contents_subscription (
    user_id, content_id, last_seen_version, created_at
)
SELECT u.id, c.id, c.version - number %% 3, now()
FROM users_user AS u
CROSS JOIN generate_series(1, %(watched)s) AS number
JOIN contents_content AS c
    ON c.id = %(first_content)s
        + (u.id * 7919 + number * 104729) %% %(contents)s
WHERE u.id = ANY(%(user_ids)s)
"""


class Command(BaseCommand):
    help = (  # noqa: VNE003
        "Create a lot of data, measure the API and remove the data. "
        "Everything runs in a transaction that is never saved."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--users", type=int, default=10_000)
        parser.add_argument("--contents", type=int, default=20_000)
        parser.add_argument("--watched", type=int, default=200)
        parser.add_argument("--repeat", type=int, default=50)

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        self.stdout.write("Creating data...")
        user_ids, popular = self.create_data(**options)
        self.stdout.write(
            f"{len(user_ids)} users, {options['contents']} contents, "
            f"{Subscription.objects.count()} watched\n\n"
        )
        self.measure_all(user_ids[: options["repeat"]], popular)

        transaction.set_rollback(True)

    def create_data(self, **options) -> tuple[list[int], Content]:
        author = User.objects.create(email="load-test@example.com")

        with connection.cursor() as cursor:
            cursor.execute(CREATE_USERS, {"users": options["users"]})
            user_ids = [row[0] for row in cursor.fetchall()]
            cursor.execute(
                CREATE_CONTENTS,
                {"contents": options["contents"], "author": author.pk},
            )
            first_content = min(row[0] for row in cursor.fetchall())
            cursor.execute(
                CREATE_SUBSCRIPTIONS,
                {
                    "watched": options["watched"],
                    "contents": options["contents"],
                    "first_content": first_content,
                    "user_ids": user_ids,
                },
            )

            popular = create_content(author, title="Popular", body="Text")
            Subscription.objects.bulk_create(
                Subscription(
                    user_id=user_id, content=popular, last_seen_version=1
                )
                for user_id in user_ids
            )
            cursor.execute("ANALYZE")

        return user_ids, popular

    def measure_all(self, user_ids: list[int], popular: Content) -> None:
        def edit_popular(client: APIClient, user: User) -> None:
            client.force_authenticate(popular.author)
            client.patch(
                f"/api/contents/{popular.pk}/", {"body": f"Text for {user.pk}"}
            )

        def get_summary_from_database(client: APIClient, user: User) -> None:
            cache.delete(get_summary_key(user.pk))
            client.get("/api/watched/summary/")

        def get(url: str) -> Callable:
            return lambda client, user: client.get(url)

        cases = {
            "Edit a content watched by everyone": edit_popular,
            "List of contents": get("/api/contents/"),
            "Everything I watch": get("/api/watched/"),
            "What changed for me": get("/api/watched/?changed=true"),
            "Numbers for a badge, first time": get_summary_from_database,
            "Numbers for a badge, from cache": get("/api/watched/summary/"),
            "Read a changed content": get(f"/api/contents/{popular.pk}/"),
        }
        users = User.objects.in_bulk(user_ids).values()

        self.stdout.write(f"{'':34}{'median':>10}{'slowest':>10}")
        for name, request in cases.items():
            times = [self.measure(request, user) for user in users]
            self.stdout.write(
                f"{name:34}{median(times):>7.1f} ms{max(times):>7.1f} ms"
            )

    @staticmethod
    def measure(request: Callable, user: User) -> float:
        client = APIClient(SERVER_NAME="127.0.0.1")
        client.force_authenticate(user)
        started_at = time.perf_counter()
        request(client, user)
        return (time.perf_counter() - started_at) * 1000
