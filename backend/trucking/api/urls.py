from django.urls import path

from .views import health, heatmap, plan

urlpatterns = [
    path("health", health, name="health"),
    path("plan", plan, name="plan"),
    path("heatmap", heatmap, name="heatmap"),
]
