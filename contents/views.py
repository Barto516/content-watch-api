from django.db.models import QuerySet
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.serializers import Serializer

from contents.models import Content
from contents.pagination import ContentPagination
from contents.permissions import IsAuthorOrReadOnly
from contents.serializers import ContentSerializer, ContentShortSerializer
from contents.services import create_content, edit_content


class ContentViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Everyone can read, logged-in users can add, authors can edit."""

    queryset = Content.objects.select_related("author")
    permission_classes = (IsAuthenticatedOrReadOnly, IsAuthorOrReadOnly)
    pagination_class = ContentPagination

    def get_queryset(self) -> QuerySet[Content]:
        queryset = super().get_queryset()

        if self.action == "list":
            queryset = queryset.defer("body")

        return queryset

    def get_serializer_class(self) -> type[Serializer]:
        if self.action == "list":
            return ContentShortSerializer

        return ContentSerializer

    def perform_create(self, serializer: Serializer) -> None:
        serializer.instance = create_content(
            self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer: Serializer) -> None:
        serializer.instance = edit_content(
            serializer.instance.pk,
            self.request.user,
            **serializer.validated_data,
        )
