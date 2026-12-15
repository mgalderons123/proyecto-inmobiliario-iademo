from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from .models import Contrato, EventoCierre
from .permissions import can_access_contract, contract_access_filter
from .services_garantias import saldo_garantia
from .services_cierre import compartir_resumen, resumen_autorizado, resumen_desactualizado
from .services_incidencias import DestinatarioCambio, _contrato_bloqueado, _verificar_destinatario
from .upload_validation import MAX_PRIVATE_UPLOAD_SIZE, validate_private_upload


class EventoCierreForm(forms.Form):
    tipo = forms.ChoiceField(choices=EventoCierre._meta.get_field('tipo').choices)
    fecha = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    detalle = forms.CharField(widget=forms.Textarea)
    evidencia = forms.FileField(required=False)


def _contrato(request, pk, portal):
    return get_object_or_404(Contrato.objects.filter(contract_access_filter(request.user, request.cuenta, action='tenant_action' if portal else 'admin')), pk=pk, tipo=Contrato.Tipo.ALQUILER)


def _eventos(contrato, usuario, portal):
    eventos = contrato.eventos_cierre.all()
    if portal:
        eventos = eventos.filter(compartido=True, destinatario_usuario=usuario, destinatario_perfil_id=contrato.inquilino_registrado_id, generacion_identidad=contrato.generacion_identidad)
    return eventos


@login_required
def cierre(request, pk, portal=False):
    contrato = _contrato(request, pk, portal)
    perfil = contrato.inquilino_registrado
    identidad = {'perfil_esperado': str(perfil.pk) if perfil else '', 'usuario_esperado': str(perfil.user_id) if perfil and perfil.user_id else '', 'generacion_esperada': str(contrato.generacion_identidad)}
    form = EventoCierreForm(request.POST or None, request.FILES or None)
    if request.method == 'POST':
        if portal:
            raise Http404
        if request.POST.get('accion') in ('compartir_resumen', 'revocar_resumen'):
            try:
                compartir_resumen(contrato=contrato, actor=request.user, perfil_esperado=request.POST.get('perfil_esperado'), usuario_esperado=request.POST.get('usuario_esperado'), generacion_esperada=request.POST.get('generacion_esperada'), revocar=request.POST['accion'] == 'revocar_resumen')
            except DestinatarioCambio:
                return HttpResponse('El destinatario cambió. Revise el contrato antes de compartir.', status=409)
            return redirect(request.path)
        if request.POST.get('accion') in ('compartir', 'revocar'):
            try:
                with transaction.atomic():
                    actual = _contrato_bloqueado(contrato, request.user, False)
                    _verificar_destinatario(actual, *(request.POST.get(k) for k in ('perfil_esperado', 'usuario_esperado', 'generacion_esperada')))
                    evento = get_object_or_404(EventoCierre.objects.select_for_update(), pk=request.POST.get('evento'), contrato=actual)
                    perfil_actual = actual.inquilino_registrado
                    if (evento.generacion_identidad != actual.generacion_identidad or not perfil_actual or not perfil_actual.user_id or evento.destinatario_perfil_id != perfil_actual.pk or evento.destinatario_usuario_id != perfil_actual.user_id):
                        raise DestinatarioCambio
                    evento.compartido = request.POST['accion'] == 'compartir'
                    evento.save(update_fields=['compartido'])
            except DestinatarioCambio:
                return HttpResponse('El destinatario cambió. Revise el contrato antes de compartir.', status=409)
            return redirect(request.path)
        if form.is_valid():
            try:
                with transaction.atomic():
                    actual = _contrato_bloqueado(contrato, request.user, False)
                    _verificar_destinatario(actual, *(request.POST.get(k) for k in ('perfil_esperado', 'usuario_esperado', 'generacion_esperada')))
                    archivo = form.cleaned_data['evidencia']
                    contenido, content_type = None, ''
                    if archivo:
                        validate_private_upload(archivo)
                        archivo.seek(0)
                        contenido = archivo.read(MAX_PRIVATE_UPLOAD_SIZE + 1)
                        if len(contenido) > MAX_PRIVATE_UPLOAD_SIZE:
                            raise ValidationError('El archivo no puede superar 5 MB.')
                        content_type = archivo.content_type[:100]
                    perfil_actual = actual.inquilino_registrado
                    destinatario = perfil_actual.user if perfil_actual and perfil_actual.cuenta_id == actual.inmueble.cuenta_id else None
                    EventoCierre.objects.create(contrato=actual, tipo=form.cleaned_data['tipo'], fecha=form.cleaned_data['fecha'], detalle=form.cleaned_data['detalle'], actor=request.user, destinatario_perfil=perfil_actual if destinatario else None, destinatario_usuario=destinatario, generacion_identidad=actual.generacion_identidad, evidencia=contenido, content_type=content_type)
            except DestinatarioCambio:
                return HttpResponse('El destinatario cambió. Revise el contrato antes de guardar.', status=409)
            except ValidationError as exc:
                form.add_error('evidencia', exc)
            else:
                return redirect(request.path)
    # Los saldos históricos no se atribuyen a un nuevo destinatario.
    resumen = resumen_autorizado(contrato, request.user) if portal else contrato
    saldo = (saldo_garantia(contrato) if resumen == contrato else resumen.saldo) if resumen else None
    movimientos = (contrato.movimientos_garantia.filter(pendiente_revision=False).exists() if resumen == contrato else resumen.movimientos) if resumen else False
    garantia_pendiente = (contrato.movimientos_garantia.filter(pendiente_revision=True).exists() if resumen == contrato else resumen.garantia_pendiente) if resumen else False
    acta = contrato.actas.filter(tipo='devolucion').first()
    version = acta.versiones.first() if acta else None
    if portal and version and (not version.acceso_activo or version.destinatario_usuario_id != request.user.pk or version.destinatario_perfil_id != contrato.inquilino_registrado_id):
        version = None
    versiones = acta.versiones.all() if acta else None
    if portal and versiones is not None:
        versiones = versiones.filter(acceso_activo=True, destinatario_usuario=request.user, destinatario_perfil_id=contrato.inquilino_registrado_id)
    # No existe una acción de resolución: conservar visibles todos los desacuerdos.
    desacuerdo = bool(versiones is not None and versiones.filter(participaciones__desacuerdo=True).exists())
    return render(request, 'inmuebles/cierre.html', {'contrato': contrato, 'portal': portal, 'form': form, 'identidad': identidad, 'eventos': _eventos(contrato, request.user, portal), 'saldo': saldo, 'acta': version, 'desacuerdo': desacuerdo, 'movimientos': movimientos, 'garantia_pendiente': garantia_pendiente, 'datos_actuales': bool(resumen), 'resumen': resumen, 'resumen_desactualizado': portal and resumen_desactualizado(contrato, resumen)})


@login_required
@require_GET
def evidencia(request, pk, portal=False):
    evento = get_object_or_404(EventoCierre.objects.select_related('contrato__inmueble'), pk=pk, evidencia__isnull=False)
    contrato = evento.contrato
    if not can_access_contract(request.user, request.cuenta, contrato, action='tenant_action' if portal else 'admin') or not _eventos(contrato, request.user, portal).filter(pk=pk).exists():
        raise Http404
    response = HttpResponse(evento.evidencia, content_type=evento.content_type)
    response['Content-Disposition'] = 'attachment; filename="evidencia"'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response
