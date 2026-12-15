from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from .forms import ParticipacionActaForm, VersionActaForm
from .models import ActaArriendo, Contrato, EvidenciaActa, VersionActa
from .permissions import can_access_contract, contract_access_filter
from .services_actas import crear_version, participar


def _contrato(request, pk, portal):
    action = 'tenant_action' if portal else 'admin'
    return get_object_or_404(Contrato.objects.filter(contract_access_filter(request.user, request.cuenta, action=action)), pk=pk, tipo=Contrato.Tipo.ALQUILER)


@login_required
def actas(request, pk, portal=False):
    contrato = _contrato(request, pk, portal)
    tipo = request.GET.get('tipo', 'entrega')
    if tipo not in ActaArriendo.Tipo.values:
        raise Http404
    acta = ActaArriendo.objects.filter(contrato=contrato, tipo=tipo).first()
    versiones_qs = acta.versiones.all() if acta else VersionActa.objects.none()
    ultima = versiones_qs.first()
    if portal:
        versiones_qs = versiones_qs.filter(acceso_activo=True, destinatario_usuario=request.user, destinatario_perfil_id=contrato.inquilino_registrado_id)
    versiones = list(versiones_qs.prefetch_related('participaciones__actor', 'evidencias'))
    vigente = versiones[0] if versiones and ultima and versiones[0].pk == ultima.pk else None
    form = None
    participacion = ParticipacionActaForm(initial={'version': vigente.pk if vigente else None})
    if not portal:
        initial = {'tipo': tipo, 'version_esperada': ultima.numero if ultima else 0, 'perfil_esperado': str(contrato.inquilino_registrado_id or ''), 'usuario_esperado': str(getattr(contrato.inquilino_registrado, 'user_id', None) or ''), 'generacion_esperada': contrato.generacion_identidad}
        if vigente and (vigente.acceso_activo and vigente.destinatario_perfil_id == contrato.inquilino_registrado_id and vigente.destinatario_usuario_id == getattr(contrato.inquilino_registrado, 'user_id', None)):
            initial.update(fecha=vigente.fecha, estado_inmueble=vigente.estado_inmueble, observaciones=vigente.observaciones, bienes='\n'.join(f"{b['nombre']} | {b['cantidad']} | {b['estado']}" for b in vigente.bienes))
        form = VersionActaForm(initial=initial)
    if request.method == 'POST':
        if request.POST.get('tipo') != tipo:
            raise Http404
        if request.POST.get('accion') == 'version' and not portal:
            form = VersionActaForm(request.POST, request.FILES)
            if form.is_valid():
                data = form.cleaned_data
                upload = data['evidencia']
                try:
                    crear_version(contrato=contrato, tipo=data['tipo'], fecha=data['fecha'], estado_inmueble=data['estado_inmueble'], observaciones=data['observaciones'], bienes=data['bienes'], actor=request.user, evidencia=upload.read() if upload else None, evidencia_tipo=upload.content_type if upload else '', version_esperada=data['version_esperada'], perfil_esperado=data['perfil_esperado'], usuario_esperado=data['usuario_esperado'], generacion_esperada=data['generacion_esperada'])
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    return redirect(f"{request.path}?tipo={tipo}")
        elif request.POST.get('accion') == 'participar':
            participacion = ParticipacionActaForm(request.POST)
            if participacion.is_valid():
                version = get_object_or_404(VersionActa, pk=participacion.cleaned_data['version'], acta__contrato=contrato, acta__tipo=tipo)
                try:
                    participar(version=version, actor=request.user, rol='inquilino' if portal else 'administrador', observacion=participacion.cleaned_data['observacion'], desacuerdo=participacion.cleaned_data['desacuerdo'], confirma=participacion.cleaned_data['confirma'])
                except ValidationError as exc:
                    participacion.add_error(None, exc)
                else:
                    return redirect(f"{request.path}?tipo={tipo}")
        else:
            raise Http404
    return render(request, 'inmuebles/actas.html', {'contrato': contrato, 'tipo': tipo, 'versiones': versiones, 'vigente': vigente, 'form': form, 'participacion': participacion, 'portal': portal})


@login_required
@require_GET
def evidencia(request, pk, portal=False):
    evidencia = get_object_or_404(EvidenciaActa.objects.select_related('version__acta__contrato__inmueble', 'original'), pk=pk)
    version = evidencia.version
    action = 'tenant_action' if portal else 'admin'
    if not can_access_contract(request.user, request.cuenta, version.acta.contrato, action=action) or (portal and (not version.acceso_activo or version.destinatario_usuario_id != request.user.pk or version.destinatario_perfil_id != version.acta.contrato.inquilino_registrado_id)):
        raise Http404
    response = HttpResponse(evidencia.original.archivo if evidencia.original_id else evidencia.archivo, content_type=evidencia.content_type)
    response['Content-Disposition'] = 'attachment; filename="evidencia"'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response
