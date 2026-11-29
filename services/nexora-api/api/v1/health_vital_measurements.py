from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.health.models import VitalMeasurement
from apps.health.services.profile_access import get_accessible_profile
from apps.health.services.vital_measurements import (
    create_vital_measurement,
    get_accessible_vital_measurements,
    record_vital_measurement_read,
)
from apps.identity.authentication import FirebaseIdentityAuthentication


class VitalMeasurementSerializer(serializers.Serializer):
    metric = serializers.ChoiceField(choices=VitalMeasurement.Metric.choices)
    value = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=0)
    secondary_value = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=0, required=False, allow_null=True)
    unit = serializers.CharField(max_length=24, trim_whitespace=True)
    measured_at = serializers.DateTimeField()
    source_type = serializers.ChoiceField(choices=VitalMeasurement.SourceType.choices)
    source_label = serializers.CharField(required=False, allow_blank=True, max_length=120)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate(self, attrs):
        metric = attrs["metric"]
        secondary = attrs.get("secondary_value")
        if metric == VitalMeasurement.Metric.BLOOD_PRESSURE and secondary is None:
            raise serializers.ValidationError({"secondary_value": "Wajib diisi untuk tekanan darah (diastolik)."})
        if metric != VitalMeasurement.Metric.BLOOD_PRESSURE and secondary is not None:
            raise serializers.ValidationError({"secondary_value": "Hanya tekanan darah yang menerima nilai kedua."})
        expected_units = {
            "blood_pressure": {"mmHg"},
            "heart_rate": {"bpm"},
            "body_temperature": {"°C", "°F"},
            "body_weight": {"kg", "lb"},
            "height": {"cm", "m"},
            "blood_glucose": {"mg/dL", "mmol/L"},
            "oxygen_saturation": {"%"},
        }
        if attrs["unit"] not in expected_units[metric]:
            raise serializers.ValidationError({"unit": "Satuan tidak sesuai dengan jenis pengukuran."})
        return attrs


class HealthVitalMeasurementAPIView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def serialize(item):
        return {
            "id": str(item.pk),
            "profileId": str(item.profile_id),
            "metric": item.metric,
            "value": str(item.value),
            "secondaryValue": str(item.secondary_value) if item.secondary_value is not None else None,
            "unit": item.unit,
            "measuredAt": item.measured_at.isoformat(),
            "sourceType": item.source_type,
            "sourceLabel": item.source_label,
            "notes": item.notes,
            "recordedById": str(item.recorded_by_id),
            "createdAt": item.created_at.isoformat(),
        }

    def get(self, request, profile_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="vitals.read")
        measurements = list(get_accessible_vital_measurements(actor=request.user, profile=profile))
        for item in measurements:
            record_vital_measurement_read(actor=request.user, measurement=item)
        return Response({"data": [self.serialize(item) for item in measurements]})

    def post(self, request, profile_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="vitals.write")
        serializer = VitalMeasurementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = create_vital_measurement(actor=request.user, profile=profile, **serializer.validated_data)
            item.full_clean(exclude=["profile", "recorded_by"])
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from exc
        except PermissionError as exc:
            raise PermissionDenied(str(exc)) from exc
        return Response({"data": self.serialize(item)}, status=201)
