from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.users.models import Cuenta

from .models import ActaArriendo, Contrato, EvidenciaActa, ParticipacionActa, VersionActa
from .permissions import can_access_contract


@transaction.atomic
def crear_version(*, contrato, tipo, fecha, estado_inmueble, observaciones, bienes, actor, evidencia=None, evidencia_tipo='', perfil_esperado, usuario_esperado, generacion_esperada, version_esperada=0):
    cuenta = Cuenta.objects.select_for_update().get(pk=contrato.inmueble.cuenta_id)
    contrato = Contrato.objects.select_for_update().get(pk=contrato.pk)
    if not can_access_contract(actor, cuenta, contrato, action='admin'):
        raise PermissionDenied
    if contrato.tipo != Contrato.Tipo.ALQUILER or tipo not in ActaArriendo.Tipo.values:
        raise ValidationError('El acta requiere un contrato de alquiler y un tipo válido.')
    perfil_actual = contrato.inquilino_registrado
    if (str(perfil_actual.pk if perfil_actual else '') != str(perfil_esperado) or str(perfil_actual.user_id if perfil_actual and perfil_actual.user_id else '') != str(usuario_esperado) or contrato.generacion_identidad != generacion_esperada):
        raise ValidationError('El destinatario cambió. Recargue la página antes de guardar.')
    acta, _ = ActaArriendo.objects.get_or_create(contrato=contrato, tipo=tipo)
    anterior = acta.versiones.first()
    if (anterior.numero if anterior else 0) != version_esperada:
        raise ValidationError('El acta cambió. Recargue la página antes de guardar.')
    perfil = contrato.inquilino_registrado
    usuario_id = perfil.user_id if perfil and perfil.cuenta_id == cuenta.pk else None
    version = VersionActa.objects.create(acta=acta, numero=version_esperada + 1, fecha=fecha, estado_inmueble=estado_inmueble, observaciones=observaciones, bienes=bienes, autor=actor, destinatario_perfil=perfil if usuario_id else None, destinatario_usuario_id=usuario_id, acceso_activo=bool(usuario_id))
    if anterior and anterior.acceso_activo and anterior.destinatario_perfil_id == version.destinatario_perfil_id and anterior.destinatario_usuario_id == version.destinatario_usuario_id:
        EvidenciaActa.objects.bulk_create([EvidenciaActa(version=version, original_id=e.original_id or e.pk, content_type=e.content_type) for e in anterior.evidencias.all()])
    if evidencia is not None:
        EvidenciaActa.objects.create(version=version, archivo=evidencia, content_type=evidencia_tipo)
    return version


@transaction.atomic
def participar(*, version, actor, rol, observacion='', desacuerdo=False, confirma=False):
    cuenta = Cuenta.objects.select_for_update().get(pk=version.acta.contrato.inmueble.cuenta_id)
    contrato = Contrato.objects.select_for_update().get(pk=version.acta.contrato_id)
    if rol not in ('inquilino', 'administrador') or not can_access_contract(actor, cuenta, contrato, action='tenant_action' if rol == 'inquilino' else 'admin'):
        raise PermissionDenied
    version = VersionActa.objects.select_for_update().get(pk=version.pk)
    acta = ActaArriendo.objects.get(pk=version.acta_id)
    if rol == 'inquilino' and (not version.acceso_activo or version.destinatario_usuario_id != actor.pk or version.destinatario_perfil_id != contrato.inquilino_registrado_id):
        raise PermissionDenied
    if acta.versiones.first().pk != version.pk:
        raise ValidationError('Esta versión ya no es la vigente. Recargue la página.')
    if not observacion and not desacuerdo and not confirma:
        raise ValidationError('Escriba una observación o seleccione una acción.')
    return ParticipacionActa.objects.create(version=version, actor=actor, rol=rol, observacion=observacion, desacuerdo=desacuerdo, confirma=confirma)
