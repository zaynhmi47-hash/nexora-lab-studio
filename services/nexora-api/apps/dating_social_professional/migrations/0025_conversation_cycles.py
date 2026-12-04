from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0024_dating_moment_media_cleanup"),
    ]

    operations = [
        migrations.AlterField(
            model_name="datingconversation",
            name="match",
            field=models.ForeignKey(
                db_index=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="conversations",
                to="dating_social_professional.datingmatch",
            ),
        ),
    ]
