from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def marcar_continuidad_desconocida(apps, schema_editor):
    Contrato = apps.get_model('inmuebles', 'Contrato')
    Contrato.objects.using(schema_editor.connection.alias).all().update(continuidad_desconocida=True)


class Migration(migrations.Migration):
    dependencies = [('inmuebles', '0036_movimientogarantia_fecha_recepcion_historica')]

    operations = [
        migrations.AddField(
            model_name='contrato', name='renovado_por',
            field=models.OneToOneField(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='renovacion_de', to='inmuebles.contrato'),
        ),
        migrations.AddField(
            model_name='contrato', name='continuidad_desconocida',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddField(
            model_name='movimientogarantia', name='pendiente_revision',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddField(
            model_name='movimientogarantia', name='revisado_por',
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='recepciones_historicas_revisadas', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='movimientogarantia', name='revisado_en',
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(marcar_continuidad_desconocida, migrations.RunPython.noop),
    ]
