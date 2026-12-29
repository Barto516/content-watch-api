from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

MAX_BODY_LINES = 2000


def validate_body_lines(body: str) -> None:
    """Comparing very many short lines could block the server for long."""
    if len(body.splitlines()) > MAX_BODY_LINES:
        raise ValidationError(f"Use at most {MAX_BODY_LINES} lines.")


class Content(models.Model):
    class Kind(models.TextChoices):
        ARTICLE = "ARTICLE", "Article"
        OFFER = "OFFER", "Offer"
        DOCUMENT = "DOCUMENT", "Document"

    kind = models.CharField(max_length=10, choices=Kind, default=Kind.ARTICLE)
    title = models.CharField(max_length=255)
    body = models.TextField(
        max_length=50_000, validators=(validate_body_lines,)
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="contents",
    )
    # Goes up by 1 every time the title or the body really changes
    version = models.PositiveIntegerField(default=1, editable=False)
    changed_at = models.DateTimeField(default=timezone.now, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-id",)

    def __str__(self) -> str:
        return self.title


class Revision(models.Model):
    """The full text of the content in one version."""

    content = models.ForeignKey(
        Content, on_delete=models.CASCADE, related_name="revisions"
    )
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    body = models.TextField()
    changed_fields = models.JSONField(default=list)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="revisions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-version",)
        constraints = (
            models.UniqueConstraint(
                fields=("content", "version"), name="unique_revision"
            ),
        )

    def __str__(self) -> str:
        return f"{self.title} (version {self.version})"


class Subscription(models.Model):
    """Who watches what, and which version they saw last."""

    # The unique constraint below already starts with the user,
    # so a separate index for this column would only slow down the writes
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscriptions",
        db_index=False,
    )
    content = models.ForeignKey(
        Content, on_delete=models.CASCADE, related_name="subscriptions"
    )
    last_seen_version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("user", "content"), name="unique_subscription"
            ),
        )

    def __str__(self) -> str:
        return f"User {self.user_id} watches content {self.content_id}"
