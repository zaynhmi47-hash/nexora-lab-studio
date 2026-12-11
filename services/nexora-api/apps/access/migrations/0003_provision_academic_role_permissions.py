from django.db import migrations


def provision_existing_academic_roles(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    definitions = {
        "academic.read": ("Academic read", "Read academic programs, courses and records."),
        "academic.manage": ("Academic manage", "Manage curriculum, programs, offerings and study plans."),
        "academic.grade": ("Academic grade", "Record and publish grades for assigned classrooms."),
    }
    permissions = {}
    for code, (name, description) in definitions.items():
        permissions[code], _ = Permission.objects.get_or_create(
            code=code,
            defaults={"name": name, "description": description, "category": "academic", "is_system": True},
        )
    for role in Role.objects.filter(slug__in=("owner", "admin", "member"), deleted_at__isnull=True):
        codes = {"academic.read"}
        if role.slug in {"owner", "admin"}:
            codes.update({"academic.manage", "academic.grade"})
        for code in codes:
            RolePermission.objects.get_or_create(role=role, permission=permissions[code])


class Migration(migrations.Migration):
    dependencies = [
        ("access", "0002_academic_grade_permission"),
    ]

    operations = [
        migrations.RunPython(provision_existing_academic_roles, migrations.RunPython.noop),
    ]
