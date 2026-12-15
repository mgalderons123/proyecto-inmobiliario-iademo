from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.inmuebles.models import Contrato, IncidenciaArriendo, Inmueble, Inquilino


@pytest.mark.django_db
def test_incidencias_historial_evidencias_y_aislamiento(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='incidente-tenant')
    otro = get_user_model().objects.create_user(username='incidente-otro')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    perfil_otro = Inquilino.objects.create(cuenta=inmueble.cuenta, user=otro, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    lista = reverse('inmuebles:portal_incidencias', kwargs={'pk': contrato.pk})
    client.force_login(tenant)
    response = client.post(lista, {'descripcion': 'Fuga privada', 'fecha_incidencia': '2026-12-01', 'evidencia': SimpleUploadedFile('foto.png', b'\x89PNG\r\n\x1a\nfoto', content_type='image/png')})
    assert response.status_code == 302
    incidencia = IncidenciaArriendo.objects.get()
    detalle = reverse('inmuebles:portal_incidencia_detail', kwargs={'pk': incidencia.pk})
    evidencia = reverse('inmuebles:portal_incidencia_evidencia', kwargs={'pk': incidencia.eventos.get().evidencias.get().pk})
    assert client.get(evidencia).content == b'\x89PNG\r\n\x1a\nfoto'
    assert client.post(detalle, {'accion': 'comentario', 'detalle': 'Hay humedad'}).status_code == 302
    assert client.post(detalle, {'accion': 'estado', 'estado': 'cerrada'}).status_code == 404
    client.force_login(otro)
    assert client.get(lista).status_code == 404
    assert client.get(detalle).status_code == 404
    assert client.get(evidencia).status_code == 404
    client.force_login(user)
    admin_detail = reverse('inmuebles:incidencia_detail', kwargs={'pk': incidencia.pk})
    assert client.post(admin_detail, {'accion': 'estado', 'estado': 'en_proceso', 'perfil_esperado': str(perfil.pk), 'usuario_esperado': str(tenant.pk), 'generacion_esperada': '0', 'acceso_esperado': '1'}).status_code == 302
    assert client.post(admin_detail, {'accion': 'responsable', 'responsable': 'Por revisar', 'perfil_esperado': str(perfil.pk), 'usuario_esperado': str(tenant.pk), 'generacion_esperada': '0', 'acceso_esperado': '1'}).status_code == 302
    response = client.get(admin_detail)
    assert 'no una decisión legal automática' in response.content.decode()
    assert incidencia.eventos.count() == 4
    admin_list = reverse('inmuebles:incidencias', kwargs={'pk': contrato.pk})
    assert client.post(admin_list, {'descripcion': 'Reparación administrador', 'fecha_incidencia': '2026-12-02', 'responsable_propuesto': 'A definir', 'perfil_esperado': str(perfil.pk), 'usuario_esperado': str(tenant.pk), 'generacion_esperada': '0'}).status_code == 302
    contrato.inquilino_registrado = perfil_otro
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(otro)
    assert b'Fuga privada' not in client.get(lista).content
    assert client.get(detalle).status_code == 404
    assert client.get(evidencia).status_code == 404
    contrato.inquilino_registrado = perfil
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(tenant)
    assert client.get(detalle).status_code == 404
    assert client.get(evidencia).status_code == 404
    client.force_login(user)
    assert 'Fuga privada' in client.get(admin_detail).content.decode()
    assert incidencia.eventos.count() == 4


@pytest.mark.django_db
def test_revocacion_cambio_usuario_perfil(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='incidente-perfil-a')
    otro = get_user_model().objects.create_user(username='incidente-perfil-b')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    client.force_login(tenant)
    lista = reverse('inmuebles:portal_incidencias', kwargs={'pk': contrato.pk})
    assert client.post(lista, {'descripcion': 'Privado', 'fecha_incidencia': '2026-12-01'}).status_code == 302
    incidencia = IncidenciaArriendo.objects.get()
    perfil.user = otro
    perfil.save(update_fields=['user'])
    client.force_login(otro)
    assert b'Privado' not in client.get(lista).content
    perfil.user = tenant
    perfil.save(update_fields=['user'])
    client.force_login(tenant)
    assert b'Privado' not in client.get(lista).content
    incidencia.refresh_from_db()
    assert not incidencia.acceso_activo


@pytest.mark.django_db
def test_formulario_administrador_obsoleto_no_comparte_con_nuevo_inquilino(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='incidencia-stale-a')
    b = get_user_model().objects.create_user(username='incidencia-stale-b')
    perfil_a = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    perfil_b = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil_a, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    client.force_login(user)
    lista = reverse('inmuebles:incidencias', kwargs={'pk': contrato.pk})
    esperado_a = {'perfil_esperado': str(perfil_a.pk), 'usuario_esperado': str(a.pk), 'generacion_esperada': '0'}
    response = client.get(lista)
    assert f'name="perfil_esperado" value="{perfil_a.pk}"' in response.content.decode()
    assert client.post(lista, {'descripcion': 'Incidencia A', 'fecha_incidencia': '2026-12-01', **esperado_a}).status_code == 302
    incidencia = IncidenciaArriendo.objects.get()
    detalle = reverse('inmuebles:incidencia_detail', kwargs={'pk': incidencia.pk})
    assert 'name="acceso_esperado" value="1"' in client.get(detalle).content.decode()
    contrato.inquilino_registrado = perfil_b
    contrato.save(update_fields=['inquilino_registrado'])
    upload = SimpleUploadedFile('a.png', b'\x89PNG\r\n\x1a\nprivado', content_type='image/png')
    assert client.post(lista, {'descripcion': 'Privado A', 'fecha_incidencia': '2026-12-01', 'evidencia': upload, **esperado_a}).status_code == 409
    assert client.post(detalle, {'accion': 'comentario', 'detalle': 'Privado A', 'acceso_esperado': '1', **esperado_a}).status_code == 409
    assert IncidenciaArriendo.objects.count() == 1 and incidencia.eventos.count() == 1
    client.force_login(b)
    assert b'Privado A' not in client.get(reverse('inmuebles:portal_incidencias', kwargs={'pk': contrato.pk})).content
    contrato.inquilino_registrado = perfil_a
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(user)
    assert client.post(detalle, {'accion': 'comentario', 'detalle': 'Obsoleto', 'acceso_esperado': '1', **esperado_a}).status_code == 409
    assert client.post(detalle, {'accion': 'comentario', 'detalle': 'Archivo histórico', 'acceso_esperado': '0', **esperado_a, 'generacion_esperada': '2'}).status_code == 302
    client.force_login(a)
    assert client.get(reverse('inmuebles:portal_incidencia_detail', kwargs={'pk': incidencia.pk})).status_code in (403, 404)


@pytest.mark.django_db
def test_servicio_valida_evidencia_y_aislamiento(client, user):
    from django.core.exceptions import ValidationError
    from apps.inmuebles.services_incidencias import crear_incidencia, registrar_evento
    from apps.users.models import MembresiaCuenta
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='incidencia-validacion-tenant')
    ajeno = get_user_model().objects.create_user(username='incidencia-validacion-ajeno')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    args = dict(contrato=contrato, actor=user, portal=False, descripcion='Privado', fecha_incidencia=date.today(), perfil_esperado=str(perfil.pk), usuario_esperado=str(tenant.pk), generacion_esperada='0')
    for contenido in (b'no es png', b'\x89PNG\r\n\x1a\n' + b'x' * (5 * 1024 * 1024)):
        with pytest.raises(ValidationError):
            crear_incidencia(**args, evidencia=SimpleUploadedFile('foto.png', contenido, content_type='image/png'))
    assert not IncidenciaArriendo.objects.exists()
    incidencia = crear_incidencia(**args)
    with pytest.raises(ValidationError):
        registrar_evento(incidencia=incidencia, actor=user, portal=False, tipo='comentario', detalle='Mal archivo', perfil_esperado=str(perfil.pk), usuario_esperado=str(tenant.pk), generacion_esperada='0', acceso_esperado='1', evidencia=SimpleUploadedFile('foto.png', b'invalid', content_type='image/png'))
    assert incidencia.eventos.count() == 1
    from apps.users.accounts import ensure_account_for_user
    ensure_account_for_user(ajeno)
    client.force_login(ajeno)
    assert client.get(reverse('inmuebles:incidencia_detail', kwargs={'pk': incidencia.pk})).status_code == 404
    membresia = MembresiaCuenta.objects.get(cuenta=inmueble.cuenta, user=tenant)
    membresia.activa = False
    membresia.save(update_fields=['activa'])
    client.force_login(tenant)
    assert client.get(reverse('inmuebles:portal_incidencia_detail', kwargs={'pk': incidencia.pk})).status_code in (403, 404)


@pytest.mark.django_db
def test_historial_y_evidencia_no_se_modifican_por_orm(user):
    from apps.inmuebles.services_incidencias import crear_incidencia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    incidencia = crear_incidencia(contrato=contrato, actor=user, portal=False, descripcion='Registrado', fecha_incidencia=date.today(), perfil_esperado='', usuario_esperado='', generacion_esperada='0', evidencia=SimpleUploadedFile('foto.png', b'\x89PNG\r\n\x1a\nfoto', content_type='image/png'))
    evento = incidencia.eventos.get()
    evidencia = evento.evidencias.get()
    for objeto, campo, valor in ((evento, 'detalle', 'alterado'), (evidencia, 'nombre', 'alterado')):
        setattr(objeto, campo, valor)
        with pytest.raises(ValueError):
            objeto.save()
        with pytest.raises(ValueError):
            objeto.delete()
        with pytest.raises(ValueError):
            type(objeto).objects.filter(pk=objeto.pk).update(**{campo: valor})
        with pytest.raises(ValueError):
            type(objeto).objects.filter(pk=objeto.pk).delete()
    evento.refresh_from_db()
    evidencia.refresh_from_db()
    assert evento.detalle == 'Registrado' and evidencia.nombre == 'foto.png'


@pytest.mark.django_db
def test_generacion_detecta_aba_y_formulario_invalido(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='generacion-a')
    b = get_user_model().objects.create_user(username='generacion-b')
    perfil_a = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    perfil_b = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil_a, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    client.force_login(user)
    url = reverse('inmuebles:incidencias', kwargs={'pk': contrato.pk})
    esperado = {'perfil_esperado': str(perfil_a.pk), 'usuario_esperado': str(a.pk), 'generacion_esperada': '0'}
    invalid = client.post(url, {'descripcion': 'Contenido privado', 'fecha_incidencia': 'inválida', **esperado})
    assert invalid.status_code == 200
    assert 'name="generacion_esperada" value="0"' in invalid.content.decode()
    contrato.inquilino_registrado = perfil_b
    contrato.save(update_fields=['inquilino_registrado'])
    assert client.post(url, {'descripcion': 'Contenido privado', 'fecha_incidencia': 'inválida', **esperado}).status_code == 409
    contrato.inquilino_registrado = perfil_a
    contrato.save(update_fields=['inquilino_registrado'])
    contrato.refresh_from_db()
    assert contrato.generacion_identidad == 2
    assert client.post(url, {'descripcion': 'Contenido privado', 'fecha_incidencia': '2026-12-01', **esperado}).status_code == 409
    nuevo = {**esperado, 'generacion_esperada': '2'}
    perfil_a.user = b
    perfil_b.user = None
    perfil_b.save(update_fields=['user'])
    perfil_a.save(update_fields=['user'])
    perfil_a.user = a
    perfil_a.save(update_fields=['user'])
    contrato.refresh_from_db()
    assert contrato.generacion_identidad == 4
    assert client.post(url, {'descripcion': 'Contenido privado', 'fecha_incidencia': '2026-12-01', **nuevo}).status_code == 409
    assert not IncidenciaArriendo.objects.exists()
    vigente = {**esperado, 'generacion_esperada': '4'}
    assert client.post(url, {'descripcion': 'Nueva', 'fecha_incidencia': '2026-12-01', **vigente}).status_code == 302
