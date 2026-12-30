from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from contents.models import Content


class IsAuthorOrReadOnly(BasePermission):
    """Everyone can read, only the author or an admin can edit."""

    def has_object_permission(
        self, request: Request, view: APIView, obj: Content
    ) -> bool:
        return (
            request.method in SAFE_METHODS
            or obj.author_id == request.user.pk
            or request.user.is_staff
        )
