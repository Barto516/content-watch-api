"""Everything that only reads the data."""

import difflib
from itertools import islice

from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.db.models import Count, F, OuterRef, Q, QuerySet, Subquery

from contents.models import Content, Subscription
from users.models import User

SUMMARY_CACHE_SECONDS = 30
MAX_LISTED_REVISIONS = 20

HAS_CHANGED = Q(content__version__gt=F("last_seen_version"))


def add_last_seen_version(
    queryset: QuerySet[Content], user: User | AnonymousUser
) -> QuerySet[Content]:
    """Read the state of the user for the whole page with one query."""
    subscriptions = Subscription.objects.filter(
        user_id=user.pk, content=OuterRef("pk")
    )
    return queryset.annotate(
        last_seen_version=Subquery(subscriptions.values("last_seen_version"))
    )


def get_watched(
    user_id: int, changed: bool | None = None
) -> QuerySet[Subscription]:
    """Contents watched by the user, the most recently changed first."""
    subscriptions = (
        Subscription.objects.filter(user_id=user_id)
        .select_related("content__author")
        .defer("content__body")
        .annotate(changes_count=F("content__version") - F("last_seen_version"))
        .order_by("-content__changed_at", "-content_id")
    )

    if changed is None:
        return subscriptions

    return subscriptions.filter(HAS_CHANGED if changed else ~HAS_CHANGED)


def get_summary_key(user_id: int) -> str:
    return f"watched-summary:{user_id}"


def get_summary(user_id: int) -> dict[str, int]:
    """Count watched and changed contents, at most 30 seconds old.

    An edit does not clear the cache of all the watching users on purpose.
    With 10 000 of them it would cost more than counting it again.
    """
    summary = cache.get(get_summary_key(user_id))

    if summary is None:
        summary = Subscription.objects.filter(user_id=user_id).aggregate(
            watched=Count("pk"), changed=Count("pk", filter=HAS_CHANGED)
        )
        cache.set(get_summary_key(user_id), summary, SUMMARY_CACHE_SECONDS)

    return summary


def compare_versions(content: Content, since: int) -> dict:
    """Describe what changed between the given and the current version."""
    before = content.revisions.get(version=since)
    revisions = (
        content.revisions.filter(version__gt=since)
        .select_related("edited_by")
        .defer("title", "body")
    )
    diff = difflib.unified_diff(
        before.body.splitlines(), content.body.splitlines(), lineterm="", n=0
    )

    return {
        "since_version": since,
        "current_version": content.version,
        "changes_count": content.version - since,
        "revisions": revisions[:MAX_LISTED_REVISIONS],
        "title_before": before.title,
        "title_after": content.title,
        # Without the two header lines and the line numbers
        "body_changes": [
            line for line in islice(diff, 2, None) if not line.startswith("@@")
        ],
    }
