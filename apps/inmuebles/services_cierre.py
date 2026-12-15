"""Resumen compartido como copia revisada para una identidad concreta."""
from django.db import transaction
from .models import ResumenCierreCompartido
from .services_garantias import saldo_garantia
from .services_incidencias import DestinatarioCambio, _contrato_bloqueado, _verificar_destinatario


def resumen_autorizado(contrato, usuario):
    return contrato.resumenes_compartidos.filter(activo=True, generacion_identidad=contrato.generacion_identidad, destinatario_perfil_id=contrato.inquilino_registrado_id, destinatario_usuario=usuario).order_by('-pk').first()


@transaction.atomic
def compartir_resumen(*, contrato, actor, perfil_esperado, usuario_esperado, generacion_esperada, revocar=False):
    contrato = _contrato_bloqueado(contrato, actor, False)
    _verificar_destinatario(contrato, perfil_esperado, usuario_esperado, generacion_esperada)
    perfil = contrato.inquilino_registrado
    if not perfil or not perfil.user_id or perfil.cuenta_id != contrato.inmueble.cuenta_id:
        raise DestinatarioCambio
    contrato.resumenes_compartidos.filter(activo=True).update(activo=False)
    if not revocar:
        return ResumenCierreCompartido.objects.create(contrato=contrato, destinatario_perfil=perfil, destinatario_usuario_id=perfil.user_id, generacion_identidad=contrato.generacion_identidad, actor=actor, fecha_fin=contrato.fecha_fin, fecha_finalizacion=contrato.fecha_finalizacion, fecha_entrega=contrato.fecha_entrega, estado_documental=contrato.estado_documental, saldo=saldo_garantia(contrato), movimientos=contrato.movimientos_garantia.filter(pendiente_revision=False).exists(), garantia_pendiente=contrato.movimientos_garantia.filter(pendiente_revision=True).exists(), moneda=contrato.moneda)


def resumen_desactualizado(contrato, resumen):
    if resumen is None:
        return False
    return any((
        resumen.fecha_fin != contrato.fecha_fin,
        resumen.fecha_finalizacion != contrato.fecha_finalizacion,
        resumen.fecha_entrega != contrato.fecha_entrega,
        resumen.estado_documental != contrato.estado_documental,
        resumen.moneda != contrato.moneda,
        resumen.movimientos != contrato.movimientos_garantia.filter(pendiente_revision=False).exists(),
        resumen.garantia_pendiente != contrato.movimientos_garantia.filter(pendiente_revision=True).exists(),
        resumen.saldo != saldo_garantia(contrato),
    ))
