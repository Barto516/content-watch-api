from rest_framework import serializers

from contents.models import Content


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


class ContentShortSerializer(serializers.ModelSerializer):
    """The content without the long body, for lists."""

    author = serializers.CharField(source="author.public_name")

    class Meta:
        model = Content
        fields = ("id", "kind", "title", "author", "version", "changed_at")
        read_only_fields = fields
