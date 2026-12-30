from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import (
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer

from contents.models import Content, Subscription
from contents.pagination import ContentPagination
from contents.permissions import IsAuthorOrReadOnly
from contents.queries import (
    add_last_seen_version,
    compare_versions,
    get_summary,
    get_watched,
)
from contents.serializers import (
    ChangesQuerySerializer,
    ChangesSerializer,
    ContentDetailSerializer,
    ContentListSerializer,
    ContentSerializer,
    SubscriptionSerializer,
    SummarySerializer,
    WatchedQuerySerializer,
    get_changes_url,
)
from contents.services import (
    create_content,
    edit_content,
    mark_as_seen,
    start_watching,
    stop_watching,
)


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
            queryset = add_last_seen_version(
                queryset.defer("body"), self.request.user
            )

        return queryset

    def get_serializer_class(self) -> type[Serializer]:
        if self.action == "list":
            return ContentListSerializer
        if self.action == "retrieve":
            return ContentDetailSerializer
        if self.action == "watch":
            # No data is needed, only a button in the browsable API
            return Serializer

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

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        """Read the content. For a watching user it also counts as seen."""
        content = self.get_object()
        seen_before = mark_as_seen(request.user, content)

        content.is_watched = seen_before is not None
        content.changes_since_last_visit = None
        content.changes_url = None

        if content.is_watched:
            content.changes_since_last_visit = max(
                content.version - seen_before, 0
            )
            content.changes_url = get_changes_url(
                content.pk, min(seen_before, content.version), request
            )

        return Response(self.get_serializer(content).data)

    @extend_schema(request=None, responses={204: None})
    @action(
        methods=("POST",), detail=True, permission_classes=(IsAuthenticated,)
    )
    def watch(self, request: Request, pk: int = None) -> Response:
        """Start watching. Changes made before this moment are not new."""
        start_watching(request.user, self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={204: None})
    @watch.mapping.delete
    def unwatch(self, request: Request, pk: int = None) -> Response:
        """Stop watching. It is not an error if it was not watched."""
        stop_watching(request.user, self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        parameters=[ChangesQuerySerializer], responses=ChangesSerializer
    )
    @action(methods=("GET",), detail=True)
    def changes(self, request: Request, pk: int = None) -> Response:
        """Show exactly what changed. It does not count as seen."""
        content = self.get_object()
        query = ChangesQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        since = query.validated_data.get("since")
        if since is None:
            subscription = Subscription.objects.filter(
                user_id=request.user.pk, content=content
            ).first()
            since = subscription.last_seen_version if subscription else 1

        if since > content.version:
            raise ValidationError(
                {"since": [f"The current version is {content.version}."]}
            )

        return Response(
            ChangesSerializer(compare_versions(content, since)).data
        )


class WatchedViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """What changed for the user since they last saw it."""

    queryset = Subscription.objects.all()
    serializer_class = SubscriptionSerializer
    permission_classes = (IsAuthenticated,)

    def get_query(self) -> dict:
        query = WatchedQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        user_id = query.validated_data.setdefault(
            "user_id", self.request.user.pk
        )

        if user_id != self.request.user.pk and not self.request.user.is_staff:
            raise PermissionDenied("Only admins can check other users.")

        return query.validated_data

    def get_queryset(self) -> QuerySet[Subscription]:
        return get_watched(**self.get_query())

    @extend_schema(parameters=[WatchedQuerySerializer])
    def list(self, request: Request, *args, **kwargs) -> Response:
        """Watched contents, the most recently changed first."""
        return super().list(request, *args, **kwargs)

    @extend_schema(responses=SummarySerializer)
    @action(methods=("GET",), detail=False, pagination_class=None)
    def summary(self, request: Request) -> Response:
        """Numbers for a badge, cached for 30 seconds."""
        return Response(get_summary(request.user.pk))
