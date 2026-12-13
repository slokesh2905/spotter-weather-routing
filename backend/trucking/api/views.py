from django.http import JsonResponse
from django.views.decorators.http import require_GET
from rest_framework.decorators import api_view
from rest_framework.response import Response

from trucking.providers.mapbox import NoRouteError, UpstreamError
from trucking.services.heatmap import build_heatmap
from trucking.services.plan import plan_trip

from .serializers import HeatmapRequestSerializer, PlanRequestSerializer


@require_GET
def health(request):
    return JsonResponse({"ok": True})


@api_view(["POST"])
def plan(request):
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    origin, dest = data["origin"], data["destination"]
    try:
        result = plan_trip((origin["lon"], origin["lat"]), (dest["lon"], dest["lat"]),
                           data["departure"], data["load_lb"], data["interval_mi"])
    except NoRouteError as exc:
        return Response({"detail": str(exc)}, status=422)
    except UpstreamError as exc:
        return Response({"detail": str(exc)}, status=502)
    return Response(result)


@api_view(["POST"])
def heatmap(request):
    serializer = HeatmapRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    origin, dest = data["origin"], data["destination"]
    return Response(build_heatmap((origin["lon"], origin["lat"]), (dest["lon"], dest["lat"]),
                                  data["departure"], data["load_lb"]))
