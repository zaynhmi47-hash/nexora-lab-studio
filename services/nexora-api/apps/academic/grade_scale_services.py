from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.academic.models import (
    AcademicFinalGrade,
    AcademicGradeScale,
    AcademicGradeScaleBand,
)


def validate_grade_scale_bands(*, minimum_score, maximum_score, bands):
    if not bands:
        raise ValidationError({"bands": "At least one grade band is required."})
    ordered = sorted(bands, key=lambda item: Decimal(str(item["minimum_score"])))
    previous_maximum = None
    letters = set()
    for band in ordered:
        lower = Decimal(str(band["minimum_score"]))
        upper = Decimal(str(band["maximum_score"]))
        letter = band["grade_letter"].strip().upper()
        if lower < minimum_score or upper > maximum_score or lower > upper:
            raise ValidationError({"bands": "Every grade band must fit inside the scale score range."})
        if previous_maximum is not None:
            if lower <= previous_maximum:
                raise ValidationError({"bands": "Grade score bands must not overlap."})
            if lower != previous_maximum + Decimal("0.01"):
                raise ValidationError({"bands": "Grade score bands must be contiguous to avoid unmapped scores."})
        if letter in letters:
            raise ValidationError({"bands": "Grade letters must be unique within a scale."})
        if Decimal(str(band["grade_point"])) < 0:
            raise ValidationError({"bands": "Grade points cannot be negative."})
        letters.add(letter)
        previous_maximum = upper
    if ordered[0]["minimum_score"] != minimum_score or Decimal(str(ordered[-1]["maximum_score"])) != maximum_score:
        raise ValidationError({"bands": "Grade bands must cover the complete configured score range."})


@transaction.atomic
def configure_grade_scale(*, organization, program, title, minimum_score, maximum_score,
                          repeat_attempt_policy, bands):
    program.__class__.objects.select_for_update().get(pk=program.pk)
    if program.organization_id != organization.pk:
        raise ValidationError({"program": "Program belongs to another organization."})
    minimum_score = Decimal(str(minimum_score))
    maximum_score = Decimal(str(maximum_score))
    validate_grade_scale_bands(
        minimum_score=minimum_score, maximum_score=maximum_score, bands=bands,
    )
    current = AcademicGradeScale.objects.select_for_update().filter(
        organization=organization, program=program, is_active=True, deleted_at__isnull=True,
    ).first()
    next_version = (AcademicGradeScale.objects.filter(
        organization=organization, program=program, deleted_at__isnull=True,
    ).order_by("-version").values_list("version", flat=True).first() or 0) + 1
    if current:
        current.is_active = False
        current.save(update_fields=("is_active", "updated_at"))
    scale = AcademicGradeScale(
        organization=organization, program=program, title=title.strip(),
        version=next_version, minimum_score=minimum_score, maximum_score=maximum_score,
        repeat_attempt_policy=repeat_attempt_policy,
    )
    scale.full_clean()
    scale.save()
    for position, band in enumerate(sorted(bands, key=lambda item: Decimal(str(item["minimum_score"])))):
        row = AcademicGradeScaleBand(
            scale=scale, minimum_score=band["minimum_score"],
            maximum_score=band["maximum_score"], grade_letter=band["grade_letter"].strip().upper(),
            grade_point=band["grade_point"], is_passing=band.get("is_passing", True),
            position=position,
        )
        row.full_clean()
        row.save()
    return scale


def calculate_student_gpa(*, organization, membership, program, term=None):
    scale = AcademicGradeScale.objects.filter(
        organization=organization, program=program, is_active=True, deleted_at__isnull=True,
    ).prefetch_related("bands").first()
    if scale is None:
        return {"available": False, "value": None, "credit_units": 0,
                "note": ("IP semester belum tersedia: institusi belum mengonfigurasi skala konversi nilai untuk program studi ini."
                         if term is not None else
                         "IPK belum tersedia: institusi belum mengonfigurasi skala konversi nilai untuk program studi ini.")}

    grade_query = AcademicFinalGrade.objects.active().filter(
        organization=organization, membership=membership,
        status=AcademicFinalGrade.Status.PUBLISHED,
        offering__classroom__program=program,
    )
    if term is not None:
        if term.organization_id != organization.pk:
            raise ValidationError({"term": "Academic term belongs to another organization."})
        grade_query = grade_query.filter(offering__classroom__term=term)
    grades = list(grade_query.select_related(
        "offering__course", "offering__classroom__term", "offering__curriculum_entry"
    ).order_by(
        "offering__classroom__term__starts_on", "offering__classroom__term__code", "published_at",
    ))
    if not grades:
        return {"available": False, "value": None, "credit_units": 0,
                "note": ("IP semester belum tersedia: belum ada nilai akhir yang dipublikasikan pada periode ini."
                         if term is not None else "IPK belum tersedia: belum ada nilai akhir yang dipublikasikan.")}

    grouped = {}
    for grade in grades:
        grouped.setdefault(grade.offering.course_id, []).append(grade)
    selected = []
    for attempts in grouped.values():
        if scale.repeat_attempt_policy == AcademicGradeScale.RepeatAttemptPolicy.ALL:
            selected.extend(attempts)
        elif scale.repeat_attempt_policy == AcademicGradeScale.RepeatAttemptPolicy.HIGHEST:
            selected.append(max(attempts, key=lambda item: (item.final_score if item.final_score is not None else Decimal("-1"), item.published_at)))
        else:
            selected.append(attempts[-1])

    weighted_points = Decimal("0")
    total_credits = Decimal("0")
    for grade in selected:
        if grade.final_score is None:
            return {"available": False, "value": None, "credit_units": 0,
                    "note": ("IP semester belum tersedia: terdapat nilai akhir tanpa skor numerik."
                             if term is not None else "IPK belum tersedia: terdapat nilai akhir tanpa skor numerik.")}
        score = Decimal(grade.final_score)
        if score < scale.minimum_score or score > scale.maximum_score:
            return {"available": False, "value": None, "credit_units": 0,
                    "note": (f"IP semester belum tersedia: skor {score} berada di luar rentang skala nilai versi {scale.version}."
                             if term is not None else f"IPK belum tersedia: skor {score} berada di luar rentang skala nilai versi {scale.version}.")}
        band = next((item for item in scale.bands.all()
                     if item.minimum_score <= score <= item.maximum_score), None)
        if band is None:
            return {"available": False, "value": None, "credit_units": 0,
                    "note": (f"IP semester belum tersedia: skor {score} belum dipetakan pada skala nilai versi {scale.version}."
                             if term is not None else f"IPK belum tersedia: skor {score} belum dipetakan pada skala nilai versi {scale.version}.")}
        credits = Decimal(str(
            grade.offering.curriculum_entry.credit_units
            if grade.offering.curriculum_entry_id else grade.offering.course.credit_units
        ))
        weighted_points += band.grade_point * credits
        total_credits += credits
    if total_credits <= 0:
        return {"available": False, "value": None, "credit_units": 0,
                "note": ("IP semester belum tersedia: total SKS yang dapat dihitung adalah nol."
                         if term is not None else "IPK belum tersedia: total SKS yang dapat dihitung adalah nol.")}
    value = (weighted_points / total_credits).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "available": True, "value": str(value), "credit_units": int(total_credits),
        "scale": {"title": scale.title, "version": scale.version},
        "repeat_attempt_policy": scale.repeat_attempt_policy,
        "period": ({"term_code": term.code, "term_name": term.name,
                    "starts_on": term.starts_on.isoformat(), "ends_on": term.ends_on.isoformat()}
                   if term is not None else None),
        "note": ("IP semester dihitung dari nilai akhir published pada periode ini dengan bobot mutu dan SKS."
                 if term is not None else
                 "IPK dihitung dari nilai akhir published dengan bobot mutu dan SKS; kebijakan pengulangan mengikuti konfigurasi institusi."),
    }
