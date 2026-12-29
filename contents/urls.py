from rest_framework import routers

from contents.views import ContentViewSet, WatchedViewSet

router = routers.DefaultRouter()
router.register("contents", ContentViewSet)
router.register("watched", WatchedViewSet, basename="watched")

urlpatterns = router.urls

app_name = "contents"
