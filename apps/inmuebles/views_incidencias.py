from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from .forms import IncidenciaForm, ComentarioIncidenciaForm, EstadoIncidenciaForm, ResponsableIncidenciaForm
from .models import Contrato, IncidenciaArriendo, EvidenciaIncidencia
from .permissions import can_access_contract, contract_access_filter
from .services_incidencias import DestinatarioCambio, crear_incidencia, registrar_evento, verificar_formulario


def _contrato(request, pk, portal):
    return get_object_or_404(Contrato.objects.filter(contract_access_filter(request.user, request.cuenta, action='tenant_action' if portal else 'admin')), pk=pk, tipo=Contrato.Tipo.ALQUILER)


def _incidencias(request, contrato, portal):
    qs = IncidenciaArriendo.objects.filter(contrato=contrato)
    if portal:
        qs = qs.filter(acceso_activo=True, destinatario_usuario=request.user, destinatario_perfil_id=contrato.inquilino_registrado_id)
    return qs


def _identidad_formulario(request, contrato, incidencia=None):
    if request.method == 'POST':
        return {key: request.POST.get(key) for key in ('perfil_esperado', 'usuario_esperado', 'generacion_esperada', 'acceso_esperado')}
    perfil = contrato.inquilino_registrado
    return {'perfil_esperado': str(perfil.pk) if perfil else '',
            'usuario_esperado': str(perfil.user_id) if perfil and perfil.user_id else '',
            'generacion_esperada': str(contrato.generacion_identidad),
            'acceso_esperado': '1' if incidencia and incidencia.acceso_activo else '0'}


def _verificar_post(request, contrato, identidad):
    if request.method == 'POST':
        verificar_formulario(contrato=contrato, actor=request.user,
                             perfil_esperado=identidad['perfil_esperado'],
                             usuario_esperado=identidad['usuario_esperado'],
                             generacion_esperada=identidad['generacion_esperada'])


@login_required
def incidencias(request, pk, portal=False):
    contrato = _contrato(request, pk, portal)
    identidad = _identidad_formulario(request, contrato)
    if not portal:
        try:
            _verificar_post(request, contrato, identidad)
        except DestinatarioCambio:
            return HttpResponse('El destinatario cambió. Revise el contrato antes de guardar.', status=409)
    form = IncidenciaForm(request.POST or None, request.FILES or None, portal=portal)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            incidencia = crear_incidencia(contrato=contrato, actor=request.user, portal=portal, descripcion=data['descripcion'], fecha_incidencia=data['fecha_incidencia'], responsable_propuesto=data.get('responsable_propuesto', ''), evidencia=data['evidencia'], perfil_esperado=request.POST.get('perfil_esperado'), usuario_esperado=identidad['usuario_esperado'], generacion_esperada=identidad['generacion_esperada'])
        except DestinatarioCambio:
            return HttpResponse("El destinatario cambió. Revise el contrato antes de guardar.", status=409)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            return redirect('inmuebles:portal_incidencia_detail' if portal else 'inmuebles:incidencia_detail', pk=incidencia.pk)
    return render(request, 'inmuebles/incidencias.html', {'contrato': contrato, 'incidencias': _incidencias(request, contrato, portal), 'form': form, 'portal': portal, 'identidad': identidad})


@login_required
def detalle(request, pk, portal=False):
    incidencia = get_object_or_404(IncidenciaArriendo.objects.select_related('contrato__inmueble'), pk=pk)
    contrato = _contrato(request, incidencia.contrato_id, portal)
    incidencia = get_object_or_404(_incidencias(request, contrato, portal), pk=pk)
    identidad = _identidad_formulario(request, contrato, incidencia)
    if not portal:
        try:
            _verificar_post(request, contrato, identidad)
        except DestinatarioCambio:
            return HttpResponse('El destinatario cambió. Revise la incidencia antes de guardar.', status=409)
    comentario = ComentarioIncidenciaForm()
    estado = EstadoIncidenciaForm(initial={'estado': incidencia.estado})
    responsable = ResponsableIncidenciaForm(initial={'responsable': incidencia.responsable_propuesto})
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'comentario':
            comentario = ComentarioIncidenciaForm(request.POST, request.FILES)
            form = comentario
        elif accion == 'estado' and not portal:
            estado = EstadoIncidenciaForm(request.POST)
            form = estado
        elif accion == 'responsable' and not portal:
            responsable = ResponsableIncidenciaForm(request.POST)
            form = responsable
        else:
            raise Http404
        if form.is_valid():
            data = form.cleaned_data
            try:
                registrar_evento(incidencia=incidencia, actor=request.user, portal=portal, tipo=accion, detalle=data.get('detalle', data.get('estado', data.get('responsable', ''))), evidencia=data.get('evidencia'), perfil_esperado=request.POST.get('perfil_esperado'), usuario_esperado=request.POST.get('usuario_esperado'), acceso_esperado=identidad['acceso_esperado'], generacion_esperada=identidad['generacion_esperada'])
            except DestinatarioCambio:
                return HttpResponse("El destinatario cambió. Revise la incidencia antes de guardar.", status=409)
            except ValidationError as exc:
                form.add_error(None, exc)
            except PermissionDenied:
                raise Http404
            else:
                return redirect(request.path)
    return render(request, 'inmuebles/incidencia_detail.html', {'incidencia': incidencia, 'contrato': contrato, 'identidad': identidad, 'portal': portal, 'comentario': comentario, 'estado': estado, 'responsable': responsable, 'eventos': incidencia.eventos.select_related('actor').prefetch_related('evidencias')})


@login_required
@require_GET
def evidencia(request, pk, portal=False):
    evidencia = get_object_or_404(EvidenciaIncidencia.objects.select_related('evento__incidencia__contrato__inmueble'), pk=pk)
    incidencia = evidencia.evento.incidencia
    contrato = incidencia.contrato
    if not can_access_contract(request.user, request.cuenta, contrato, action='tenant_action' if portal else 'admin') or not _incidencias(request, contrato, portal).filter(pk=incidencia.pk).exists():
        raise Http404
    response = HttpResponse(evidencia.archivo, content_type=evidencia.content_type)
    response['Content-Disposition'] = 'attachment; filename="evidencia"'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response
