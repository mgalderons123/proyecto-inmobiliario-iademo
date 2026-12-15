"""Registro de incidencias con autorización comprobada bajo bloqueo de cuenta."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.users.models import Cuenta
from .models import Contrato, IncidenciaArriendo, EventoIncidencia, EvidenciaIncidencia
from .permissions import can_access_contract
from .upload_validation import MAX_PRIVATE_UPLOAD_SIZE, validate_private_upload


def _contrato_bloqueado(contrato, actor, portal):
    cuenta = Cuenta.objects.select_for_update().get(pk=contrato.inmueble.cuenta_id)
    contrato = Contrato.objects.select_for_update().get(pk=contrato.pk)
    if contrato.tipo != Contrato.Tipo.ALQUILER or not can_access_contract(actor, cuenta, contrato, action='tenant_action' if portal else 'admin'):
        raise PermissionDenied
    return contrato


class DestinatarioCambio(Exception):
    pass


def _verificar_destinatario(contrato, perfil_esperado, usuario_esperado, generacion_esperada):
    perfil = contrato.inquilino_registrado
    perfil_id = str(perfil.pk) if perfil else ''
    usuario_id = str(perfil.user_id) if perfil and perfil.user_id else ''
    if perfil_esperado != perfil_id or usuario_esperado != usuario_id or generacion_esperada != str(contrato.generacion_identidad):
        raise DestinatarioCambio


def _evidencia(evento, archivo):
    if archivo:
        archivo.seek(0)
        validate_private_upload(archivo)
        contenido = archivo.read(MAX_PRIVATE_UPLOAD_SIZE + 1)
        if len(contenido) > MAX_PRIVATE_UPLOAD_SIZE:
            raise ValidationError('El archivo no puede superar 5 MB.')
        EvidenciaIncidencia.objects.create(evento=evento, archivo=contenido, content_type=archivo.content_type[:100], nombre=archivo.name[:200])


@transaction.atomic
def crear_incidencia(*, contrato, actor, portal, descripcion, fecha_incidencia, responsable_propuesto='', evidencia=None, perfil_esperado=None, usuario_esperado=None, generacion_esperada=None):
    contrato = _contrato_bloqueado(contrato, actor, portal)
    if not portal:
        _verificar_destinatario(contrato, perfil_esperado, usuario_esperado, generacion_esperada)
    if not descripcion.strip() or (portal and responsable_propuesto):
        raise ValidationError('Datos de incidencia inválidos.')
    perfil = contrato.inquilino_registrado
    usuario_id = perfil.user_id if perfil and perfil.cuenta_id == contrato.inmueble.cuenta_id else None
    incidencia = IncidenciaArriendo.objects.create(contrato=contrato, destinatario_perfil=perfil if usuario_id else None, destinatario_usuario_id=usuario_id, acceso_activo=bool(usuario_id), descripcion=descripcion, fecha_incidencia=fecha_incidencia, responsable_propuesto=responsable_propuesto, creado_por=actor)
    evento = EventoIncidencia.objects.create(incidencia=incidencia, actor=actor, tipo='creacion', detalle=descripcion)
    _evidencia(evento, evidencia)
    return incidencia


@transaction.atomic
def registrar_evento(*, incidencia, actor, portal, tipo, detalle='', evidencia=None, perfil_esperado=None, usuario_esperado=None, acceso_esperado=None, generacion_esperada=None):
    contrato = _contrato_bloqueado(incidencia.contrato, actor, portal)
    incidencia = IncidenciaArriendo.objects.select_for_update().get(pk=incidencia.pk, contrato=contrato)
    if not portal:
        _verificar_destinatario(contrato, perfil_esperado, usuario_esperado, generacion_esperada)
        if acceso_esperado != ('1' if incidencia.acceso_activo else '0'):
            raise DestinatarioCambio
    if portal and (not incidencia.acceso_activo or incidencia.destinatario_usuario_id != actor.pk or incidencia.destinatario_perfil_id != contrato.inquilino_registrado_id):
        raise PermissionDenied
    if tipo == 'comentario':
        if not detalle.strip() and not evidencia:
            raise ValidationError('Escriba un comentario o adjunte evidencia.')
    elif not portal and tipo == 'estado':
        if detalle not in IncidenciaArriendo.Estado.values:
            raise ValidationError('Estado inválido.')
        if incidencia.estado == detalle:
            raise ValidationError('Seleccione un estado diferente.')
        anterior = incidencia.get_estado_display()
        incidencia.estado = detalle
        incidencia.save(update_fields=['estado'])
        detalle = f'{anterior} → {incidencia.get_estado_display()}'
    elif not portal and tipo == 'responsable':
        if len(detalle) > 200:
            raise ValidationError('El responsable no puede superar 200 caracteres.')
        anterior = incidencia.responsable_propuesto or 'Sin definir'
        incidencia.responsable_propuesto = detalle
        incidencia.save(update_fields=['responsable_propuesto'])
        detalle = f'{anterior} → {detalle or "Sin definir"}'
    else:
        raise PermissionDenied
    evento = EventoIncidencia.objects.create(incidencia=incidencia, actor=actor, tipo=tipo, detalle=detalle)
    _evidencia(evento, evidencia)
    return evento


@transaction.atomic
def verificar_formulario(*, contrato, actor, perfil_esperado, usuario_esperado, generacion_esperada):
    contrato = _contrato_bloqueado(contrato, actor, False)
    _verificar_destinatario(contrato, perfil_esperado, usuario_esperado, generacion_esperada)
