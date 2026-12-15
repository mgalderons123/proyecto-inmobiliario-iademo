from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.inmuebles.models import Contrato, Inmueble, Inquilino


@pytest.mark.django_db
def test_cierre_documentado_privado_y_reasignacion(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='cierre-a')
    b = get_user_model().objects.create_user(username='cierre-b')
    pa = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    pb = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=pa, tipo='alquiler', fecha_inicio=date(2026, 1, 1), fecha_finalizacion=date(2026, 10, 1), fecha_entrega=date(2026, 10, 15), monto=100, creado_por=user)
    from apps.inmuebles.services_garantias import registrar_movimiento
    registrar_movimiento(contrato, tipo='recepcion', monto='50.00', actor=user, referencia='deposito')
    contrato.estado = 'finalizado'
    contrato.save(update_fields=['estado'])
    admin = reverse('inmuebles:cierre', kwargs={'pk': contrato.pk})
    portal = reverse('inmuebles:portal_cierre', kwargs={'pk': contrato.pk})
    identidad = {'perfil_esperado': str(pa.pk), 'usuario_esperado': str(a.pk), 'generacion_esperada': '0'}
    client.force_login(user)
    for tipo, detalle in [('causa', 'Causa alegada'), ('comunicacion', 'Aviso privado'), ('controversia', 'Desacuerdo'), ('mediacion', 'Sesión voluntaria')]:
        data = {'tipo': tipo, 'detalle': detalle, 'fecha': '2026-10-02', **identidad}
        if tipo == 'comunicacion':
            data['evidencia'] = SimpleUploadedFile('aviso.pdf', b'%PDF-1.4\naviso', content_type='application/pdf')
        assert client.post(admin, data).status_code == 302
    from apps.inmuebles.models import EventoCierre
    for evento in EventoCierre.objects.all():
        assert client.post(admin, {'accion': 'compartir', 'evento': evento.pk, **identidad}).status_code == 302
    assert client.post(admin, {'accion': 'compartir_resumen', **identidad}).status_code == 302
    client.force_login(a)
    body = client.get(portal).content.decode()
    for expected in ('Causa alegada', 'Aviso privado', 'Desacuerdo', 'Sesión voluntaria', '01/10/2026', '15/10/2026', 'no constituye una notificación legal', 'Acta', 'Garantía', '50,00', 'Documentos'):
        assert expected in body
    from apps.inmuebles.models import EventoCierre
    evento = EventoCierre.objects.get(tipo='comunicacion')
    descarga = reverse('inmuebles:portal_cierre_evidencia', kwargs={'pk': evento.pk})
    assert client.get(descarga).content == b'%PDF-1.4\naviso'
    client.force_login(b)
    assert client.get(portal).status_code == 404
    assert client.get(descarga).status_code == 404
    contrato.inquilino_registrado = pb
    contrato.save(update_fields=['inquilino_registrado'])
    assert 'Aviso privado' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'tipo': 'controversia', 'detalle': 'Obsoleto', 'fecha': '2026-10-03', **identidad}).status_code == 409
    contrato.inquilino_registrado = pa
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(a)
    assert 'Aviso privado' not in client.get(portal).content.decode()
    assert client.get(descarga).status_code == 404


@pytest.mark.django_db
def test_cierre_muestra_desacuerdo_en_acta_visible_y_conserva_saldo(client, user):
    from apps.inmuebles.services_actas import crear_version as _crear_version, participar
    def crear_version(*, contrato, **kwargs):
        perfil = contrato.inquilino_registrado
        return _crear_version(contrato=contrato, perfil_esperado=str(perfil.pk if perfil else ""), usuario_esperado=str(perfil.user_id if perfil and perfil.user_id else ""), generacion_esperada=contrato.generacion_identidad, **kwargs)
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='cierre-desacuerdo')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date(2026, 1, 1), monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto='30.00', actor=user, referencia='garantia')
    version = crear_version(contrato=contrato, tipo='devolucion', fecha=date(2026, 10, 15), estado_inmueble='Observado', observaciones='', bienes=[], actor=user, version_esperada=0)
    participar(version=version, actor=tenant, rol='inquilino', observacion='Diferencia', desacuerdo=True)
    crear_version(contrato=contrato, tipo='devolucion', fecha=date(2026, 10, 16), estado_inmueble='Actualizado', observaciones='', bienes=[], actor=user, version_esperada=1)
    client.force_login(tenant)
    response = client.get(reverse('inmuebles:portal_cierre', kwargs={'pk': contrato.pk}))
    assert 'Desacuerdo registrado' in response.content.decode()
    assert contrato.movimientos_garantia.count() == 1


@pytest.mark.django_db
def test_cierre_privado_hasta_compartir_y_datos_historicos_ocultos(client, user):
    from apps.inmuebles.models import EventoCierre
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='cierre-privado-a')
    b = get_user_model().objects.create_user(username='cierre-privado-b')
    pa = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    pb = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=pa, tipo='alquiler', fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 12, 10), fecha_finalizacion=date(2026, 10, 1), fecha_entrega=date(2026, 10, 15), estado_documental='completo', monto=100, creado_por=user)
    admin = reverse('inmuebles:cierre', kwargs={'pk': contrato.pk})
    portal = reverse('inmuebles:portal_cierre', kwargs={'pk': contrato.pk})
    identidad = {'perfil_esperado': str(pa.pk), 'usuario_esperado': str(a.pk), 'generacion_esperada': '0'}
    client.force_login(user)
    assert client.post(admin, {'tipo': 'controversia', 'fecha': '2026-10-01', 'detalle': 'Solo administrador', **identidad}).status_code == 302
    evento = EventoCierre.objects.get()
    client.force_login(a)
    assert 'Solo administrador' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir', 'evento': evento.pk, **identidad}).status_code == 302
    client.force_login(a)
    assert 'Solo administrador' in client.get(portal).content.decode()
    contrato.inquilino_registrado = pb
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(b)
    body = client.get(portal).content.decode()
    assert 'Solo administrador' not in body
    assert '01/10/2026' not in body and '15/10/2026' not in body and 'Completo' not in body
    assert '10/12/2026' not in client.get(reverse('inmuebles:portal_contratos')).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir', 'evento': evento.pk, **identidad}).status_code == 409
    assert client.post(admin, {'accion': 'compartir', 'evento': evento.pk, 'perfil_esperado': str(pb.pk), 'usuario_esperado': str(b.pk), 'generacion_esperada': '1'}).status_code == 409


@pytest.mark.django_db
def test_api_devuelve_fecha_entrega_sin_alterar_terminacion(jwt_client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio=date(2026, 1, 1), fecha_finalizacion=date(2026, 10, 1), fecha_entrega=date(2026, 10, 15), monto=100, creado_por=user)
    response = jwt_client.get(reverse('api_contrato_detail', kwargs={'pk': contrato.pk}))
    assert response.status_code == 200
    assert response.data['fecha_finalizacion'] == '2026-10-01'
    assert response.data['fecha_entrega'] == '2026-10-15'


@pytest.mark.django_db
def test_compartir_resumen_es_explicito_versionado_y_revocado_por_cambio(client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    a = get_user_model().objects.create_user(username='resumen-a')
    b = get_user_model().objects.create_user(username='resumen-b')
    pa = Inquilino.objects.create(cuenta=inmueble.cuenta, user=a, nombre='A', creado_por=user)
    pb = Inquilino.objects.create(cuenta=inmueble.cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 12, 10), fecha_entrega=date(2026, 10, 15), monto=100, creado_por=user)
    contrato.inquilino_registrado = pa
    contrato.save(update_fields=['inquilino_registrado'])
    admin = reverse('inmuebles:cierre', kwargs={'pk': contrato.pk})
    portal = reverse('inmuebles:portal_cierre', kwargs={'pk': contrato.pk})
    primera = {'perfil_esperado': str(pa.pk), 'usuario_esperado': str(a.pk), 'generacion_esperada': '1'}
    client.force_login(a)
    assert '15/10/2026' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **primera}).status_code == 302
    client.force_login(a)
    response = client.get(portal).content.decode()
    assert '15/10/2026' in response and 'Copia compartida el' in response
    assert 'desactualizada' not in response
    assert '10/12/2026' in client.get(reverse('inmuebles:portal_contratos')).content.decode()
    contrato.fecha_entrega = date(2026, 11, 20)
    contrato.save(update_fields=['fecha_entrega'])
    response = client.get(portal).content.decode()
    assert '20/11/2026' not in response and 'desactualizada' in response
    assert 'desactualizada' in client.get(reverse('inmuebles:portal_contratos')).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **primera}).status_code == 302
    client.force_login(a)
    response = client.get(portal).content.decode()
    assert '20/11/2026' in response and 'desactualizada' not in response
    client.force_login(user)
    assert client.post(admin, {'accion': 'revocar_resumen', **primera}).status_code == 302
    client.force_login(a)
    assert '20/11/2026' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **primera}).status_code == 302
    contrato.inquilino_registrado = pb
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(b)
    assert '20/11/2026' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **primera}).status_code == 409
    segunda = {'perfil_esperado': str(pb.pk), 'usuario_esperado': str(b.pk), 'generacion_esperada': '2'}
    assert client.post(admin, {'accion': 'compartir_resumen', **segunda}).status_code == 302
    client.force_login(b)
    assert '20/11/2026' in client.get(portal).content.decode()
    contrato.inquilino_registrado = pa
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(a)
    assert '20/11/2026' not in client.get(portal).content.decode()
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **primera}).status_code == 409


@pytest.mark.django_db
def test_api_registra_entrega_sin_cambiar_terminacion(jwt_client, user):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio=date(2026, 1, 1), fecha_finalizacion=date(2026, 10, 1), monto=100, creado_por=user)
    url = reverse('api_contrato_fecha_entrega', kwargs={'pk': contrato.pk})
    r = jwt_client.post(url, {'fecha_entrega': '2026-10-15'}, format='json')
    assert r.status_code == 200
    contrato.refresh_from_db()
    assert contrato.fecha_finalizacion == date(2026, 10, 1) and contrato.fecha_entrega == date(2026, 10, 15)
    assert jwt_client.post(url, {'fecha_entrega': 'invalida'}, format='json').status_code == 400


@pytest.mark.django_db
def test_api_fecha_entrega_deniega_inquilino_y_otra_cuenta(user, jwt_client):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='fecha-inquilino')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date(2026, 1, 1), monto=100, creado_por=user)
    otro = get_user_model().objects.create_user(username='fecha-otro-admin')
    otro_inmueble = Inmueble.objects.create(titulo='Otra casa', direccion='Calle', creado_por=otro, latitud=0, longitud=0)
    otro_contrato = Contrato.objects.create(inmueble=otro_inmueble, tipo='alquiler', fecha_inicio=date(2026, 1, 1), monto=100, creado_por=otro)
    url = reverse('api_contrato_fecha_entrega', kwargs={'pk': contrato.pk})
    inquilino_api = APIClient()
    inquilino_api.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(tenant).access_token}')
    assert inquilino_api.post(url, {'fecha_entrega': '2026-10-15'}, format='json').status_code == 403
    assert jwt_client.post(reverse('api_contrato_fecha_entrega', kwargs={'pk': otro_contrato.pk}), {'fecha_entrega': '2026-10-15'}, format='json').status_code == 404
    contrato.refresh_from_db()
    otro_contrato.refresh_from_db()
    assert contrato.fecha_entrega is None and otro_contrato.fecha_entrega is None


@pytest.mark.django_db
@pytest.mark.parametrize('tipo', ['venta', 'autorizacion_venta'])
def test_portal_preserva_fecha_fin_de_otros_contratos(client, user, tipo):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='otros-contratos')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo=tipo, fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 12, 10), monto=100, creado_por=user)
    client.force_login(tenant)
    assert '10/12/2026' in client.get(reverse('inmuebles:portal_contratos')).content.decode()

@pytest.mark.django_db
def test_resumen_distingue_recepcion_pendiente_y_detecta_su_revision(client, user):
    from apps.inmuebles.services_garantias import registrar_movimiento, aprobar_recepcion_historica
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    tenant = get_user_model().objects.create_user(username='cierre-garantia-pendiente')
    perfil = Inquilino.objects.create(cuenta=inmueble.cuenta, user=tenant, nombre='A', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=perfil, tipo='alquiler', fecha_inicio=date(2020, 1, 1), fecha_finalizacion=date(2021, 1, 1), estado='finalizado', continuidad_desconocida=True, monto=100, creado_por=user)
    admin = reverse('inmuebles:cierre', kwargs={'pk': contrato.pk})
    portal = reverse('inmuebles:portal_cierre', kwargs={'pk': contrato.pk})
    identidad = {'perfil_esperado': str(perfil.pk), 'usuario_esperado': str(tenant.pk), 'generacion_esperada': '0'}
    movimiento = registrar_movimiento(contrato, tipo='recepcion', monto='50', actor=user, referencia='referencia-privada', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'comprobante-privado')
    client.force_login(user)
    assert 'revisión pendiente' in client.get(admin).content.decode()
    assert client.post(admin, {'accion': 'compartir_resumen', **identidad}).status_code == 302
    client.force_login(tenant)
    contenido = client.get(portal).content.decode()
    assert 'revisión pendiente' in contenido and 'saldo registrado' not in contenido
    assert 'referencia-privada' not in contenido and '50,00' not in contenido
    assert 'desactualizada' not in contenido
    aprobar_recepcion_historica(contrato=contrato, movimiento_id=movimiento.pk, actor=user, confirma=True)
    contenido = client.get(portal).content.decode()
    assert 'desactualizada' in contenido and 'revisión pendiente' in contenido
    assert '50,00' not in contenido
    client.force_login(user)
    assert client.post(admin, {'accion': 'compartir_resumen', **identidad}).status_code == 302
    client.force_login(tenant)
    contenido = client.get(portal).content.decode()
    assert 'saldo registrado' in contenido and '50,00' in contenido
    assert 'revisión pendiente' not in contenido and 'desactualizada' not in contenido
