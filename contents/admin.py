from django.contrib import admin

from contents.models import Content, Revision, Subscription


class ReadOnlyAdmin(admin.ModelAdmin):
    """Contents are edited only through the API, which saves the history."""

    # Counting a million rows on every page would be slow
    show_full_result_count = False

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Content)
class ContentAdmin(ReadOnlyAdmin):
    list_display = ("title", "kind", "author", "version", "changed_at")
    list_filter = ("kind",)
    list_select_related = ("author",)
    search_fields = ("title",)


@admin.register(Revision)
class RevisionAdmin(ReadOnlyAdmin):
    list_display = ("title", "version", "edited_by", "created_at")
    list_select_related = ("edited_by",)
    search_fields = ("title",)


@admin.register(Subscription)
class SubscriptionAdmin(ReadOnlyAdmin):
    list_display = ("user", "content", "last_seen_version", "created_at")
    list_select_related = ("user", "content")
    search_fields = ("user__email", "content__title")
