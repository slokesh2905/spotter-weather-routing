from datetime import UTC, timedelta

from rest_framework import serializers

from trucking.services import plan


class LocationSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False)


class HeatmapRequestSerializer(serializers.Serializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure = serializers.DateTimeField(default_timezone=UTC)
    load_lb = serializers.IntegerField(min_value=1, max_value=80_000)

    def validate_departure(self, value):
        current = plan.now()
        if not current - timedelta(minutes=15) <= value <= current + timedelta(days=7):
            raise serializers.ValidationError("Departure must be within the past 15 minutes or the next 7 days.")
        return value


class PlanRequestSerializer(HeatmapRequestSerializer):
    interval_mi = serializers.ChoiceField(choices=(10, 25, 50))
