"""Registro explícito de garantía; no realiza movimientos bancarios."""
from datetime import date
from decimal import Decimal, InvalidOperation
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .models import Contrato, MovimientoGarantia


def saldo_garantia(contrato):
    saldo = Decimal('0')
    for movimiento in contrato.movimientos_garantia.filter(pendiente_revision=False):
        signo = 1 if movimiento.tipo in ('recepcion', 'traslado_entrada') else -1
        saldo += signo * movimiento.monto
    return saldo


@transaction.atomic
def registrar_movimiento(contrato, *, tipo, monto, actor, referencia, motivo='', evidencia=None, recepcion_historica=False, fecha_recepcion_historica=None):
    contrato = Contrato.objects.select_for_update().get(pk=contrato.pk)
    if contrato.renovado_por_id:
        raise ValidationError('El contrato ya fue renovado.')
    if contrato.movimientos_garantia.filter(tipo='traslado_salida').exists():
        raise ValidationError('La garantía ya fue trasladada.')
    if contrato.tipo != Contrato.Tipo.ALQUILER or tipo not in ('recepcion', 'deduccion', 'devolucion'):
        raise ValidationError('Movimiento no válido para este contrato.')
    if recepcion_historica:
        if tipo != 'recepcion' or contrato.estado == Contrato.Estado.ACTIVO:
            raise ValidationError('La recepción histórica solo corresponde a contratos finalizados.')
        if (not isinstance(fecha_recepcion_historica, date) or not contrato.fecha_finalizacion
                or not contrato.fecha_inicio <= fecha_recepcion_historica <= min(contrato.fecha_finalizacion, date.today())):
            raise ValidationError('Indique una fecha de recepción entre el inicio y la finalización del contrato.')
        if not evidencia:
            raise ValidationError('La recepción histórica requiere comprobante.')
        if contrato.renovado_por_id or contrato.movimientos_garantia.exclude(tipo='recepcion').exists():
            raise ValidationError('No se puede registrar una recepción histórica después de una renovación o liquidación.')
    elif fecha_recepcion_historica is not None:
        raise ValidationError('Seleccione recepción histórica para indicar su fecha.')
    elif tipo == 'recepcion' and contrato.estado != Contrato.Estado.ACTIVO:
        raise ValidationError('No se puede recibir garantía en un contrato finalizado.')
    try:
        monto = Decimal(monto)
        if not monto.is_finite() or monto <= 0 or monto.as_tuple().exponent < -2 or monto >= Decimal('10000000000'):
            raise ValidationError('Monto inválido.')
    except (ValueError, TypeError, InvalidOperation):
        raise ValidationError('Monto inválido.')
    referencia = (referencia or '').strip()
    if not referencia or contrato.movimientos_garantia.filter(referencia=referencia).exists():
        raise ValidationError('Referencia vacía o duplicada.')
    if tipo == 'deduccion' and (not motivo.strip() or not evidencia):
        raise ValidationError('La deducción requiere motivo y evidencia.')
    saldo = saldo_garantia(contrato)
    if tipo == 'recepcion' and saldo + monto > Decimal('9999999999.99'):
        raise ValidationError('El saldo excede el máximo permitido.')
    if tipo != 'recepcion' and monto > saldo:
        raise ValidationError('El saldo no puede ser negativo.')
    return MovimientoGarantia.objects.create(contrato=contrato, tipo=tipo, monto=monto, actor=actor, referencia=referencia, motivo=motivo, evidencia=evidencia, fecha_recepcion_historica=fecha_recepcion_historica, pendiente_revision=bool(recepcion_historica and contrato.continuidad_desconocida))


@transaction.atomic
def aprobar_recepcion_historica(*, contrato, movimiento_id, actor, confirma):
    contrato = Contrato.objects.select_for_update().get(pk=contrato.pk)
    movimiento = MovimientoGarantia.objects.select_for_update().filter(pk=movimiento_id, contrato=contrato, tipo='recepcion', pendiente_revision=True, fecha_recepcion_historica__isnull=False).first()
    if not confirma:
        raise ValidationError('Confirme que revisó el comprobante y que la garantía no fue trasladada ni liquidada.')
    if not movimiento:
        raise ValidationError('La recepción ya fue revisada o no existe.')
    if contrato.renovado_por_id or contrato.movimientos_garantia.exclude(tipo='recepcion').exists():
        raise ValidationError('No se puede aprobar una recepción después de una renovación o liquidación.')
    if saldo_garantia(contrato) + movimiento.monto > Decimal('9999999999.99'):
        raise ValidationError('El saldo excede el máximo permitido.')
    movimiento.pendiente_revision = False
    movimiento.revisado_por = actor
    movimiento.revisado_en = timezone.now()
    movimiento.save(update_fields=['pendiente_revision', 'revisado_por', 'revisado_en'])
    return movimiento


@transaction.atomic
def registrar_fecha_entrega(*, contrato, actor, fecha_entrega):
    from .services_incidencias import _contrato_bloqueado
    contrato = _contrato_bloqueado(contrato, actor, False)
    contrato.fecha_entrega = fecha_entrega
    contrato.save(update_fields=['fecha_entrega'])
    return contrato
