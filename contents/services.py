"""Everything that changes the data."""

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from contents.models import Content, Revision, Subscription
from contents.queries import get_summary_key
from users.models import User

# Readers notice only these fields, so only they count as a change
TRACKED_FIELDS = ("title", "body")


@transaction.atomic
def create_content(author: User, **fields) -> Content:
    content = Content.objects.create(author=author, **fields)
    save_revision(content, author)
    return content


@transaction.atomic
def edit_content(content_id: int, editor: User, **fields) -> Content:
    """Save the edit and raise the version if readers can see a difference.

    Nothing is written for the watching users, so the cost is the same
    for one user and for 10 000 users.
    """
    # The lock makes sure that two edits at the same time get two versions
    content = (
        Content.objects.select_related("author")
        .select_for_update(of=("self",))
        .get(pk=content_id)
    )
    changed_fields = [
        field
        for field in TRACKED_FIELDS
        if field in fields and fields[field] != getattr(content, field)
    ]

    for field, value in fields.items():
        setattr(content, field, value)

    if changed_fields:
        content.version += 1
        content.changed_at = timezone.now()
        save_revision(content, editor, changed_fields)
        skip_own_change(content, editor)

    content.save()
    return content


def save_revision(
    content: Content, editor: User, changed_fields: list[str] | None = None
) -> None:
    Revision.objects.create(
        content=content,
        version=content.version,
        title=content.title,
        body=content.body,
        changed_fields=changed_fields or [],
        edited_by=editor,
    )


def skip_own_change(content: Content, editor: User) -> None:
    """Editors know their own changes, so do not show them as new."""
    Subscription.objects.filter(
        user=editor, content=content, last_seen_version=content.version - 1
    ).update(last_seen_version=content.version)


def start_watching(user: User, content: Content) -> None:
    """Watch from now on: everything that happened before is not new."""
    # Repeated or simultaneous clicks are ignored by the database itself
    Subscription.objects.bulk_create(
        [
            Subscription(
                user=user, content=content, last_seen_version=content.version
            )
        ],
        ignore_conflicts=True,
    )
    cache.delete(get_summary_key(user.pk))


def stop_watching(user: User, content: Content) -> None:
    Subscription.objects.filter(user=user, content=content).delete()
    cache.delete(get_summary_key(user.pk))


def mark_as_seen(user: User, content: Content) -> int | None:
    """Remember the version that the user has just received.

    Return the version seen before, or None if the user does not watch
    the content.
    """
    subscription = Subscription.objects.filter(
        user_id=user.pk, content=content
    ).first()
    if subscription is None:
        return None

    if subscription.last_seen_version < content.version:
        # The condition is repeated in the query, so a slower request
        # with an older version cannot move the user back
        Subscription.objects.filter(
            pk=subscription.pk, last_seen_version__lt=content.version
        ).update(last_seen_version=content.version)
        cache.delete(get_summary_key(user.pk))

    return subscription.last_seen_version
