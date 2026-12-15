from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inmuebles', '0035_resumencierrecompartido')]

    operations = [
        migrations.AddField(
            model_name='movimientogarantia',
            name='fecha_recepcion_historica',
            field=models.DateField(blank=True, null=True),
        ),
    ]
