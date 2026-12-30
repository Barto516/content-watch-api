from rest_framework.pagination import CursorPagination


class ContentPagination(CursorPagination):
    """The last page is as fast as the first one and nothing is counted."""

    page_size = 20
    ordering = "-id"
