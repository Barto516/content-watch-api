"""Everything that changes the data."""

from django.db import transaction
from django.utils import timezone

from contents.models import Content, Revision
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
    """Save the edit and raise the version if readers can see a difference."""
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
