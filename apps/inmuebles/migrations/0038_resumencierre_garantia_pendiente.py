from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inmuebles', '0037_continuidad_garantia')]
    operations = [
        migrations.AddField(
            model_name='resumencierrecompartido',
            name='garantia_pendiente',
            field=models.BooleanField(default=False),
        ),
    ]
