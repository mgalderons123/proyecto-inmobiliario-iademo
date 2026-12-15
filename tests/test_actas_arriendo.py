from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.inmuebles.models import Contrato, Inmueble, Inquilino, VersionActa
from apps.users.models import MembresiaCuenta


@pytest.mark.django_db
def test_actas_versiones_participacion_y_aislamiento(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    cuenta = inmueble.cuenta
    tenant = get_user_model().objects.create_user(username='inquilino-actas', password='x')
    otro = get_user_model().objects.create_user(username='otro-actas', password='x')
    for persona in (tenant, otro):
        MembresiaCuenta.objects.create(cuenta=cuenta, user=persona, rol=MembresiaCuenta.Roles.INQUILINO)
    perfil = Inquilino.objects.create(cuenta=cuenta, user=tenant, nombre='Inquilino', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    admin_url = reverse('inmuebles:actas', kwargs={'pk': contrato.pk})
    portal_url = reverse('inmuebles:portal_actas', kwargs={'pk': contrato.pk})
    datos = {'accion': 'version', 'tipo': 'entrega', 'version_esperada': 0, 'perfil_esperado': perfil.pk, 'usuario_esperado': tenant.pk, 'generacion_esperada': contrato.generacion_identidad, 'fecha': '2026-12-01', 'estado_inmueble': 'Bueno', 'bienes': 'Silla | 2 | Buena'}
    datos['evidencia'] = SimpleUploadedFile('foto.png', b'\x89PNG\r\n\x1a\nfoto', content_type='image/png')
    client.force_login(user)
    assert client.post(admin_url, datos).status_code == 302
    primera = VersionActa.objects.get(acta__contrato=contrato)
    assert primera.bienes == [{'nombre': 'Silla', 'cantidad': 2, 'estado': 'Buena'}]
    evidencia_url = reverse('inmuebles:portal_acta_evidencia', kwargs={'pk': primera.evidencias.get().pk})
    client.force_login(otro)
    assert client.get(portal_url).status_code == 404
    assert client.get(evidencia_url).status_code == 404
    assert client.post(portal_url, {'accion': 'participar', 'tipo': 'entrega', 'version': primera.pk, 'confirma': 'on'}).status_code == 404
    client.force_login(tenant)
    assert client.get(evidencia_url).content == b'\x89PNG\r\n\x1a\nfoto'
    assert client.post(portal_url, {'accion': 'participar', 'tipo': 'entrega', 'version': primera.pk, 'observacion': 'Falta pintura', 'desacuerdo': 'on', 'confirma': 'on'}).status_code == 302
    client.force_login(user)
    assert client.post(admin_url, {'accion': 'participar', 'tipo': 'entrega', 'version': primera.pk, 'observacion': 'Anotado'}).status_code == 302
    datos.update(version_esperada=1, estado_inmueble='Revisado', evidencia=SimpleUploadedFile('otra.png', b'\x89PNG\r\n\x1a\notra', content_type='image/png'))
    assert client.post(admin_url, datos).status_code == 302
    segunda = VersionActa.objects.get(acta=primera.acta, numero=2)
    assert segunda.evidencias.count() == 2 and not segunda.participaciones.exists()
    copia = segunda.evidencias.get(original__isnull=False)
    assert copia.archivo is None and copia.original_id == primera.evidencias.get().pk
    assert client.get(reverse('inmuebles:acta_evidencia', kwargs={'pk': copia.pk})).content == b'\x89PNG\r\n\x1a\nfoto'
    assert primera.participaciones.count() == 2
    primera.estado_inmueble = 'Cambiar historia'
    with pytest.raises(ValueError):
        primera.save()
    client.force_login(tenant)
    response = client.post(portal_url, {'accion': 'participar', 'tipo': 'entrega', 'version': primera.pk, 'confirma': 'on'})
    assert response.status_code == 200 and b'ya no es la vigente' in response.content
    assert segunda.participaciones.count() == 0
    client.force_login(user)
    assert client.post(admin_url + '?tipo=devolucion', {'accion': 'version', 'tipo': 'devolucion', 'version_esperada': 0, 'perfil_esperado': perfil.pk, 'usuario_esperado': tenant.pk, 'generacion_esperada': contrato.generacion_identidad, 'fecha': '2026-12-02', 'estado_inmueble': 'Vacío', 'bienes': ''}).status_code == 302
    assert VersionActa.objects.get(acta__tipo='devolucion').bienes == []


@pytest.mark.django_db
def test_revocacion_irreversible_al_reasignar_contrato_y_perfil(client, user):
    from apps.inmuebles.services_actas import crear_version as _crear_version
    def crear_version(*, contrato, **kwargs):
        perfil = contrato.inquilino_registrado
        return _crear_version(contrato=contrato, perfil_esperado=str(perfil.pk if perfil else ""), usuario_esperado=str(perfil.user_id if perfil and perfil.user_id else ""), generacion_esperada=contrato.generacion_identidad, **kwargs)
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    cuenta = inmueble.cuenta
    a = get_user_model().objects.create_user(username='acta-a')
    b = get_user_model().objects.create_user(username='acta-b')
    perfil_a = Inquilino.objects.create(cuenta=cuenta, user=a, nombre='A', creado_por=user)
    perfil_b = Inquilino.objects.create(cuenta=cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil_a, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    primera = crear_version(contrato=contrato, tipo='entrega', fecha=date.today(), estado_inmueble='Detalle privado A', observaciones='', bienes=[], actor=user, evidencia=b'privado A', evidencia_tipo='image/png')
    portal = reverse('inmuebles:portal_actas', kwargs={'pk': contrato.pk})
    foto = reverse('inmuebles:portal_acta_evidencia', kwargs={'pk': primera.evidencias.get().pk})
    contrato.inquilino_registrado = perfil_b
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(b)
    assert b'Detalle privado A' not in client.get(portal).content
    assert client.get(foto).status_code == 404
    assert client.post(portal, {'accion': 'participar', 'tipo': 'entrega', 'version': primera.pk, 'confirma': 'on'}).status_code in (403, 404)
    admin_url = reverse('inmuebles:actas', kwargs={'pk': contrato.pk})
    client.force_login(user)
    assert b'Detalle privado A' not in client.get(admin_url).context['form'].as_p().encode()
    segunda = crear_version(contrato=contrato, tipo='entrega', fecha=date.today(), estado_inmueble='Detalle B', observaciones='', bienes=[], actor=user, version_esperada=1)
    assert not segunda.evidencias.exists()
    contrato.inquilino_registrado = perfil_a
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(a)
    response = client.get(portal)
    assert b'Detalle privado A' not in response.content and b'Detalle B' not in response.content
    assert client.get(foto).status_code == 404
    tercera = crear_version(contrato=contrato, tipo='entrega', fecha=date.today(), estado_inmueble='Nueva A', observaciones='', bienes=[], actor=user, version_esperada=2)
    c = get_user_model().objects.create_user(username='acta-c')
    perfil_a.user = c
    perfil_a.save(update_fields=['user'])
    client.force_login(c)
    assert b'Nueva A' not in client.get(portal).content
    perfil_a.user = a
    perfil_a.save(update_fields=['user'])
    client.force_login(a)
    assert b'Nueva A' not in client.get(portal).content
    tercera.refresh_from_db()
    assert not tercera.acceso_activo


@pytest.mark.django_db
def test_tipo_fijado_y_borrado_protegido(client, jwt_client, user):
    from apps.inmuebles.services_actas import crear_version as _crear_version
    def crear_version(*, contrato, **kwargs):
        perfil = contrato.inquilino_registrado
        return _crear_version(contrato=contrato, perfil_esperado=str(perfil.pk if perfil else ""), usuario_esperado=str(perfil.user_id if perfil and perfil.user_id else ""), generacion_esperada=contrato.generacion_identidad, **kwargs)
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    crear_version(contrato=contrato, tipo='entrega', fecha=date.today(), estado_inmueble='Bueno', observaciones='', bienes=[], actor=user)
    url = reverse('inmuebles:actas', kwargs={'pk': contrato.pk})
    client.force_login(user)
    response = client.post(url, {'accion': 'version', 'tipo': 'devolucion', 'version_esperada': 0, 'fecha': '2026-12-01', 'estado_inmueble': 'Bueno'})
    assert response.status_code == 404 and not contrato.actas.filter(tipo='devolucion').exists()
    response = client.post(reverse('inmuebles:delete', kwargs={'pk': inmueble.pk}))
    assert response.status_code == 302 and Inmueble.objects.filter(pk=inmueble.pk).exists()
    response = jwt_client.delete(reverse('api_inmueble_detail', kwargs={'pk': inmueble.pk}))
    assert response.status_code == 409 and VersionActa.objects.filter(acta__contrato=contrato).exists()

    response = jwt_client.delete(reverse('api_contrato_detail', kwargs={'pk': contrato.pk}))
    assert response.status_code == 409
    assert Contrato.objects.filter(pk=contrato.pk).exists()
    assert VersionActa.objects.filter(acta__contrato=contrato, estado_inmueble='Bueno').exists()

@pytest.mark.django_db
def test_formulario_acta_obsoleto_rechaza_reasignacion_y_aba(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='acta-form-a')
    b = get_user_model().objects.create_user(username='acta-form-b')
    pa = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    pb = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=pa, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    url = reverse('inmuebles:actas', kwargs={'pk': contrato.pk})
    client.force_login(user)
    form = client.get(url).context['form']
    datos = dict(form.initial, accion='version', fecha='2026-01-01', estado_inmueble='Privado A', bienes='')
    contrato.inquilino_registrado = pb
    contrato.save(update_fields=['inquilino_registrado'])
    assert client.post(url, datos).status_code == 200
    contrato.inquilino_registrado = pa
    contrato.save(update_fields=['inquilino_registrado'])
    assert client.post(url, datos).status_code == 200
    assert not VersionActa.objects.filter(acta__contrato=contrato).exists()

@pytest.mark.django_db(transaction=True)
def test_postgres_participacion_espera_revocacion_aba():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import connection, transaction, close_old_connections
    from django.core.exceptions import PermissionDenied
    from apps.inmuebles.services_actas import crear_version, participar
    from apps.users.accounts import ensure_account_for_user
    from apps.users.models import Cuenta
    if connection.vendor != 'postgresql':
        pytest.skip('Requires PostgreSQL row locks')
    admin = get_user_model().objects.create_user(username='acta-lock-admin')
    cuenta = ensure_account_for_user(admin)
    a = get_user_model().objects.create_user(username='acta-lock-a')
    b = get_user_model().objects.create_user(username='acta-lock-b')
    MembresiaCuenta.objects.create(cuenta=cuenta, user=a, rol=MembresiaCuenta.Roles.INQUILINO)
    inmueble = Inmueble.objects.create(cuenta=cuenta, titulo='Casa', direccion='Calle', creado_por=admin)
    pa = Inquilino.objects.create(cuenta=cuenta, user=a, nombre='A', creado_por=admin)
    pb = Inquilino.objects.create(cuenta=cuenta, user=b, nombre='B', creado_por=admin)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=pa, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=admin)
    version = crear_version(contrato=contrato, tipo='entrega', fecha=date.today(), estado_inmueble='A', observaciones='', bienes=[], actor=admin, perfil_esperado=str(pa.pk), usuario_esperado=str(a.pk), generacion_esperada=contrato.generacion_identidad)
    started = Event()
    def attempt():
        close_old_connections()
        stale = VersionActa.objects.select_related('acta__contrato__inmueble').get(pk=version.pk)
        started.set()
        try:
            with pytest.raises(PermissionDenied):
                participar(version=stale, actor=a, rol='inquilino', confirma=True)
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=1) as executor:
        with transaction.atomic():
            Cuenta.objects.select_for_update().get(pk=cuenta.pk)
            future = executor.submit(attempt)
            assert started.wait(5)
            contrato.inquilino_registrado = pb
            contrato.save(update_fields=['inquilino_registrado'])
            contrato.inquilino_registrado = pa
            contrato.save(update_fields=['inquilino_registrado'])
        future.result(timeout=10)
    assert not version.participaciones.exists()
