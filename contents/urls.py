from rest_framework import routers

from contents.views import ContentViewSet

router = routers.DefaultRouter()
router.register("contents", ContentViewSet)

urlpatterns = router.urls

app_name = "contents"
