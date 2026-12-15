from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("inmuebles", "0021_migrate_tenants_and_assign_plans")]
    operations = [
        migrations.AddField(
            model_name="documentocontrato",
            name="compartido_inquilino",
            field=models.BooleanField(default=False),
        ),
    ]
