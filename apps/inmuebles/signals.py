"""Revoke document grants before Django applies SET_NULL cascades."""
from django.contrib.auth import get_user_model
from django.db.models import F
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from apps.users.models import Cuenta
from .models import Contrato, DocumentoContrato, Inquilino, VersionActa, IncidenciaArriendo, _revocar_documentos


@receiver(pre_delete, sender=Inquilino)
def revoke_deleted_tenant(sender, instance, using, **kwargs):
    Cuenta.objects.using(using).select_for_update().get(pk=instance.cuenta_id)
    Contrato.objects.using(using).filter(inquilino_registrado_id=instance.pk).update(generacion_identidad=F('generacion_identidad') + 1)
    _revocar_documentos(DocumentoContrato.objects.using(using).filter(compartido_con_perfil_id=instance.pk))
    VersionActa.objects.using(using).filter(destinatario_perfil_id=instance.pk, acceso_activo=True).update(acceso_activo=False)
    IncidenciaArriendo.objects.using(using).filter(destinatario_perfil_id=instance.pk, acceso_activo=True).update(acceso_activo=False)


@receiver(pre_delete, sender=get_user_model())
def revoke_deleted_user(sender, instance, using, **kwargs):
    grants = DocumentoContrato.objects.using(using).filter(compartido_con_usuario_id=instance.pk, compartido_inquilino=True)
    actas = VersionActa.objects.using(using).filter(destinatario_usuario_id=instance.pk, acceso_activo=True)
    incidencias = IncidenciaArriendo.objects.using(using).filter(destinatario_usuario_id=instance.pk, acceso_activo=True)
    contratos = Contrato.objects.using(using).filter(inquilino_registrado__user_id=instance.pk)
    account_ids = sorted(set(contratos.values_list("inmueble__cuenta_id", flat=True)) | set(incidencias.values_list("contrato__inmueble__cuenta_id", flat=True)) | set(grants.values_list("contrato__inmueble__cuenta_id", flat=True)) | set(actas.values_list("acta__contrato__inmueble__cuenta_id", flat=True)))
    list(Cuenta.objects.using(using).select_for_update().filter(pk__in=account_ids).order_by("pk"))
    contratos.update(generacion_identidad=F('generacion_identidad') + 1)
    _revocar_documentos(grants)
    actas.update(acceso_activo=False)
    incidencias.update(acceso_activo=False)
