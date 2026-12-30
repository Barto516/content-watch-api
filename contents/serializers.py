from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.reverse import reverse

from contents.models import Content, Revision, Subscription


class ContentSerializer(serializers.ModelSerializer):
    """Used for adding, editing and reading one content."""

    author = serializers.CharField(source="author.public_name", read_only=True)

    class Meta:
        model = Content
        fields = (
            "id",
            "kind",
            "title",
            "body",
            "author",
            "version",
            "changed_at",
            "created_at",
        )

    def validate_body(self, body: str) -> str:
        """HTML forms send other line endings, which is not a real change."""
        return body.replace("\r\n", "\n").replace("\r", "\n")


class ContentDetailSerializer(ContentSerializer):
    """The content together with the news for the watching user."""

    is_watched = serializers.BooleanField(read_only=True)
    changes_since_last_visit = serializers.IntegerField(
        read_only=True, allow_null=True
    )
    changes_url = serializers.URLField(read_only=True, allow_null=True)

    class Meta(ContentSerializer.Meta):
        fields = ContentSerializer.Meta.fields + (
            "is_watched",
            "changes_since_last_visit",
            "changes_url",
        )


class ContentShortSerializer(serializers.ModelSerializer):
    """The content without the long body, for lists."""

    author = serializers.CharField(source="author.public_name")

    class Meta:
        model = Content
        fields = ("id", "kind", "title", "author", "version", "changed_at")
        read_only_fields = fields


class ContentListSerializer(ContentShortSerializer):
    is_watched = serializers.SerializerMethodField()
    has_changed = serializers.SerializerMethodField()

    class Meta(ContentShortSerializer.Meta):
        fields = ContentShortSerializer.Meta.fields + (
            "is_watched",
            "has_changed",
        )
        read_only_fields = fields

    def get_is_watched(self, content: Content) -> bool:
        return content.last_seen_version is not None

    def get_has_changed(self, content: Content) -> bool:
        return (
            content.last_seen_version is not None
            and content.last_seen_version < content.version
        )


class SubscriptionSerializer(serializers.ModelSerializer):
    """One watched content and how far behind the user is."""

    content = ContentShortSerializer()
    has_changed = serializers.SerializerMethodField()
    changes_count = serializers.IntegerField()
    changes_url = serializers.SerializerMethodField()

    class Meta:
        model = Subscription
        fields = (
            "content",
            "last_seen_version",
            "has_changed",
            "changes_count",
            "changes_url",
        )
        read_only_fields = fields

    def get_has_changed(self, subscription: Subscription) -> bool:
        return subscription.changes_count > 0

    @extend_schema_field(serializers.URLField)
    def get_changes_url(self, subscription: Subscription) -> str:
        return get_changes_url(
            subscription.content_id,
            subscription.last_seen_version,
            self.context.get("request"),
        )


def get_changes_url(content_id: int, since: int, request) -> str:
    url = reverse(
        "contents:content-changes", args=(content_id,), request=request
    )
    return f"{url}?since={since}"


class RevisionSerializer(serializers.ModelSerializer):
    edited_by = serializers.CharField(source="edited_by.public_name")

    class Meta:
        model = Revision
        fields = ("version", "changed_fields", "edited_by", "created_at")
        read_only_fields = fields


class ChangesSerializer(serializers.Serializer):
    since_version = serializers.IntegerField()
    current_version = serializers.IntegerField()
    changes_count = serializers.IntegerField()
    revisions = RevisionSerializer(many=True)
    title_before = serializers.CharField()
    title_after = serializers.CharField()
    body_changes = serializers.ListField(
        child=serializers.CharField(),
        help_text="Removed lines start with -, added lines with +",
    )


class SummarySerializer(serializers.Serializer):
    watched = serializers.IntegerField()
    changed = serializers.IntegerField()


class ChangesQuerySerializer(serializers.Serializer):
    since = serializers.IntegerField(
        min_value=1,
        required=False,
        help_text=(
            "Compare with this version. By default the one that "
            "the user saw last, or the first one."
        ),
    )


class WatchedQuerySerializer(serializers.Serializer):
    changed = serializers.BooleanField(
        required=False,
        allow_null=True,
        default=None,
        help_text="true: only changed, false: only up to date",
    )
    user_id = serializers.IntegerField(
        min_value=1,
        required=False,
        help_text="Check another user, only for admins",
    )
