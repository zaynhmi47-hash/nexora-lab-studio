from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.health.models import Medication, MedicationDoseLog
from apps.health.services.medications import (
    create_medication,
    create_medication_dose_log,
    get_accessible_medications,
    get_medication_dose_logs,
    get_medication_for_profile,
    record_medication_dose_read,
    record_medication_read,
    update_medication,
)
from apps.health.services.profile_access import get_accessible_profile
from apps.identity.authentication import FirebaseIdentityAuthentication


class MedicationSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=160)
    active_ingredient = serializers.CharField(required=False, allow_blank=True, max_length=160)
    dosage = serializers.CharField(max_length=80)
    route = serializers.ChoiceField(choices=Medication.Route.choices, required=False)
    frequency = serializers.ChoiceField(choices=Medication.Frequency.choices)
    schedule_times = serializers.ListField(child=serializers.RegexField(r"^(?:[01]\d|2[0-3]):[0-5]\d$"), required=False, allow_empty=True, max_length=8)
    days_of_week = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=7), required=False, allow_empty=True, max_length=7)
    instructions = serializers.CharField(required=False, allow_blank=True, max_length=500)
    prescriber_name = serializers.CharField(required=False, allow_blank=True, max_length=160)
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=Medication.Status.choices, required=False)
    source_type = serializers.ChoiceField(choices=Medication.SourceType.choices, required=False)

    def validate(self, attrs):
        start_date = attrs.get("start_date") or getattr(self.instance, "start_date", None)
        if attrs.get("end_date") and start_date and attrs["end_date"] < start_date:
            raise serializers.ValidationError({"end_date": "Tanggal akhir tidak boleh sebelum tanggal mulai."})
        frequency = attrs.get("frequency", getattr(self.instance, "frequency", None))
        schedule_times = attrs.get("schedule_times", getattr(self.instance, "schedule_times", []))
        expected_times = {
            Medication.Frequency.DAILY: 1,
            Medication.Frequency.TWICE_DAILY: 2,
            Medication.Frequency.THREE_TIMES_DAILY: 3,
        }.get(frequency)
        if expected_times is not None and len(schedule_times) != expected_times:
            raise serializers.ValidationError({"schedule_times": f"Frekuensi ini memerlukan tepat {expected_times} waktu."})
        if frequency == Medication.Frequency.CUSTOM and not schedule_times:
            raise serializers.ValidationError({"schedule_times": "Jadwal wajib untuk frekuensi khusus."})
        days_of_week = attrs.get("days_of_week", getattr(self.instance, "days_of_week", []))
        if len(set(days_of_week)) != len(days_of_week):
            raise serializers.ValidationError({"days_of_week": "Hari jadwal tidak boleh duplikat."})
        if frequency == Medication.Frequency.WEEKLY and not days_of_week:
            raise serializers.ValidationError({"days_of_week": "Pilih minimal satu hari untuk jadwal mingguan."})
        if frequency == Medication.Frequency.WEEKLY and not schedule_times:
            raise serializers.ValidationError({"schedule_times": "Pilih minimal satu waktu untuk jadwal mingguan."})
        if frequency != Medication.Frequency.WEEKLY and days_of_week:
            raise serializers.ValidationError({"days_of_week": "Hari khusus hanya berlaku untuk frekuensi mingguan."})
        return attrs


class MedicationDoseSerializer(serializers.Serializer):
    scheduled_for = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=MedicationDoseLog.Status.choices)
    taken_at = serializers.DateTimeField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def validate(self, attrs):
        if attrs["status"] == MedicationDoseLog.Status.TAKEN and attrs.get("taken_at") is None:
            raise serializers.ValidationError({"taken_at": "Waktu konsumsi wajib untuk status diminum."})
        if attrs["status"] == MedicationDoseLog.Status.SKIPPED and attrs.get("taken_at") is not None:
            raise serializers.ValidationError({"taken_at": "Waktu konsumsi harus kosong jika dosis dilewati."})
        return attrs


class HealthMedicationAPIView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def serialize(item):
        return {
            "id": str(item.pk),
            "profileId": str(item.profile_id),
            "name": item.name,
            "activeIngredient": item.active_ingredient,
            "dosage": item.dosage,
            "route": item.route,
            "frequency": item.frequency,
            "scheduleTimes": item.schedule_times,
            "daysOfWeek": item.days_of_week,
            "instructions": item.instructions,
            "prescriberName": item.prescriber_name,
            "startDate": item.start_date.isoformat(),
            "endDate": item.end_date.isoformat() if item.end_date else None,
            "status": item.status,
            "sourceType": item.source_type,
            "createdAt": item.created_at.isoformat(),
        }

    def get(self, request, profile_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="medications.read")
        items = list(get_accessible_medications(actor=request.user, profile=profile))
        for item in items:
            record_medication_read(actor=request.user, medication=item)
        return Response({"data": [self.serialize(item) for item in items]})

    def post(self, request, profile_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="medications.write")
        serializer = MedicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = create_medication(actor=request.user, profile=profile, **serializer.validated_data)
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from exc
        return Response({"data": self.serialize(item)}, status=201)


class HealthMedicationDetailAPIView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def patch(self, request, profile_id, medication_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="medications.write")
        medication = get_medication_for_profile(actor=request.user, profile=profile, medication_id=medication_id, scope="medications.write")
        serializer = MedicationSerializer(medication, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            item = update_medication(actor=request.user, medication=medication, **serializer.validated_data)
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from exc
        return Response({"data": HealthMedicationAPIView.serialize(item)})


class HealthMedicationDoseAPIView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def serialize(item):
        return {
            "id": str(item.pk),
            "medicationId": str(item.medication_id),
            "scheduledFor": item.scheduled_for.isoformat(),
            "status": item.status,
            "takenAt": item.taken_at.isoformat() if item.taken_at else None,
            "notes": item.notes,
            "createdAt": item.created_at.isoformat(),
        }

    def get(self, request, profile_id, medication_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="medications.read")
        medication = get_medication_for_profile(actor=request.user, profile=profile, medication_id=medication_id)
        logs = list(get_medication_dose_logs(actor=request.user, medication=medication))
        for dose in logs:
            record_medication_dose_read(actor=request.user, dose=dose)
        return Response({"data": [self.serialize(item) for item in logs]})

    def post(self, request, profile_id, medication_id):
        profile = get_accessible_profile(actor=request.user, profile_id=profile_id, scope="medications.write")
        medication = get_medication_for_profile(actor=request.user, profile=profile, medication_id=medication_id, scope="medications.write")
        serializer = MedicationDoseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            dose = create_medication_dose_log(actor=request.user, medication=medication, **serializer.validated_data)
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from exc
        return Response({"data": self.serialize(dose)}, status=201)
