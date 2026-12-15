import pytest

from apps.inmuebles.models import Contrato, Inmueble
from apps.inmuebles.services import renovar_contrato


@pytest.mark.django_db
@pytest.mark.parametrize('frecuencia', ['diario', 'semanal', 'trimestral'])
def test_renovacion_conserva_frecuencia(user, frecuencia):
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo=Contrato.Tipo.ALQUILER, frecuencia_pago=frecuencia, fecha_inicio='2020-01-01', monto=100, creado_por=user)
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100)
    assert nuevo.frecuencia_pago == frecuencia

@pytest.mark.django_db
@pytest.mark.parametrize('tipo,frecuencia,fecha', [
    ('alquiler', 'mensual', '1980-01-01'),
    ('alquiler', 'diario', '2027-01-01'),
    ('alquiler', 'semanal', None),
    ('venta', 'mensual', '2027-01-01'),
    ('autorizacion_venta', 'mensual', '2027-01-01'),
])
def test_evaluacion_informativa_sin_bloqueos(tipo, frecuencia, fecha):
    from types import SimpleNamespace
    from apps.inmuebles.legal_rules import evaluar_contrato
    contrato = SimpleNamespace(tipo=tipo, frecuencia_pago=frecuencia, fecha_inicio=fecha, moneda='EUR', destino='')
    avisos = evaluar_contrato(contrato)
    assert all(not aviso.bloquea for aviso in avisos)
    assert all(aviso.estado in {'vigente', 'propuesta', 'revision_requerida'} and aviso.fuente and aviso.version and aviso.razones for aviso in avisos)
    if tipo != 'alquiler':
        assert not avisos
    else:
        assert any(a.estado == 'revision_requerida' for a in avisos)
        assert any(a.estado == 'propuesta' for a in avisos)


@pytest.mark.django_db
def test_datos_adicionales_guardados_por_api(jwt_client, user):
    from django.urls import reverse
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    r = jwt_client.post(reverse('api_contrato_list_create'), {'inmueble': inmueble.pk, 'tipo': 'venta', 'inquilino_nombre': 'Comprador', 'fecha_inicio': '2027-01-01', 'monto': '100', 'destino': 'comercial', 'canales_comunicacion': 'Correo', 'estado_documental': 'en_revision'}, format='json')
    assert r.status_code == 201, r.data
    contrato = Contrato.objects.get(pk=r.data['id'])
    assert (contrato.destino, contrato.canales_comunicacion, contrato.estado_documental) == ('comercial', 'Correo', 'en_revision')


@pytest.mark.django_db
def test_version_documental_es_independiente_y_mismo_contrato(jwt_client, user):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    anterior = DocumentoContrato.objects.create(contrato=contrato, nombre='Original', archivo=b'original', compartido_inquilino=True)
    r = jwt_client.post(reverse('api_documento_create'), {'contrato': contrato.pk, 'nombre': 'Revisión', 'version_anterior': anterior.pk, 'archivo': SimpleUploadedFile('v2.pdf', b'%PDF-content', content_type='application/pdf')}, format='multipart')
    assert r.status_code == 201, r.data
    nueva = DocumentoContrato.objects.get(pk=r.data['id'])
    assert nueva.version_anterior_id == anterior.pk and nueva.numero_version == 2
    assert nueva.subido_por == user
    assert not nueva.compartido_inquilino
    anterior.refresh_from_db()
    assert bytes(anterior.archivo) == b'original'

@pytest.mark.django_db
def test_version_anterior_de_otro_contrato_y_rama_duplicada_rechazadas(jwt_client, user):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    primero = Contrato.objects.create(inmueble=inmueble, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    otro = Contrato.objects.create(inmueble=inmueble, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    anterior = DocumentoContrato.objects.create(contrato=primero, archivo=b'original')
    def subir(contrato):
        return jwt_client.post(reverse('api_documento_create'), {'contrato': contrato.pk, 'version_anterior': anterior.pk, 'archivo': SimpleUploadedFile('v2.pdf', b'%PDF-content', content_type='application/pdf')}, format='multipart')
    assert subir(otro).status_code == 400
    assert subir(primero).status_code == 201
    assert subir(primero).status_code == 400

@pytest.mark.django_db
def test_nueva_version_no_hereda_acceso_del_inquilino(client, jwt_client, user):
    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, Inquilino
    from apps.users.models import MembresiaCuenta
    account = user.membresias_cuenta.get().cuenta
    tenant = get_user_model().objects.create_user(username='tenant-v', password='password')
    MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    profile = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant', creado_por=user)
    inmueble = Inmueble.objects.create(cuenta=account, titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=profile, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    anterior = DocumentoContrato.objects.create(contrato=contrato, archivo=b'original', nombre='original.pdf')
    client.force_login(user)
    share = reverse('inmuebles:documento_compartir', kwargs={'pk': anterior.pk})
    assert client.post(share, {'compartido': '1', 'perfil_esperado': profile.pk, 'usuario_esperado': tenant.pk, 'generacion_esperada': contrato.generacion_identidad}).status_code == 302
    r = jwt_client.post(reverse('api_documento_create'), {'contrato': contrato.pk, 'version_anterior': anterior.pk, 'nombre': 'privado.pdf', 'archivo': SimpleUploadedFile('v2.pdf', b'%PDF-content', content_type='application/pdf')}, format='multipart')
    assert r.status_code == 201, r.data
    client.force_login(tenant)
    portal = client.get(reverse('inmuebles:portal_contratos'))
    assert b'original.pdf' in portal.content and b'privado.pdf' not in portal.content
    assert client.get(reverse('inmuebles:portal_descargar_documento', kwargs={'pk': anterior.pk})).status_code == 200
    assert client.get(reverse('inmuebles:portal_descargar_documento', kwargs={'pk': r.data['id']})).status_code in (403, 404)

@pytest.mark.django_db
def test_formulario_web_crea_edita_y_conserva_datos(client, user):
    from django.urls import reverse
    from apps.inmuebles.models import Inquilino
    account = user.membresias_cuenta.get().cuenta
    inmueble = Inmueble.objects.create(cuenta=account, titulo='Casa Web', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    perfil = Inquilino.objects.create(cuenta=account, nombre='Inquilino', creado_por=user)
    client.force_login(user)
    url = reverse('inmuebles:contrato_create', kwargs={'inmueble_pk': inmueble.pk})
    response = client.get(url)
    for name in ('destino', 'canales_comunicacion', 'estado_documental'):
        assert f'name="{name}"'.encode() in response.content
    data = {'tipo': 'alquiler', 'inquilino_registrado': perfil.pk, 'frecuencia_pago': 'semanal', 'fecha_inicio': '2027-01-01', 'monto': '100', 'moneda': 'USD', 'destino': 'Vivienda', 'canales_comunicacion': 'Correo', 'estado_documental': 'pendiente'}
    response = client.post(url, data)
    assert response.status_code == 302
    contrato = Contrato.objects.get(inmueble=inmueble)
    assert (contrato.destino, contrato.canales_comunicacion, contrato.estado_documental) == ('Vivienda', 'Correo', 'pendiente')
    edit_url = reverse('inmuebles:contrato_update', kwargs={'pk': contrato.pk})
    response = client.get(edit_url)
    assert b'value="Vivienda"' in response.content and b'Correo' in response.content
    data.update(destino='Comercial', canales_comunicacion='Teléfono', estado_documental='completo')
    assert client.post(edit_url, data).status_code == 302
    contrato.refresh_from_db()
    assert (contrato.destino, contrato.canales_comunicacion, contrato.estado_documental) == ('Comercial', 'Teléfono', 'completo')
    for field in ('destino', 'canales_comunicacion', 'estado_documental'):
        data.pop(field)
    assert client.post(edit_url, data).status_code == 302
    contrato.refresh_from_db()
    assert (contrato.destino, contrato.canales_comunicacion, contrato.estado_documental) == ('Comercial', 'Teléfono', 'completo')
    data.update(destino='', canales_comunicacion='', estado_documental='')
    assert client.post(edit_url, data).status_code == 302
    contrato.refresh_from_db()
    assert (contrato.destino, contrato.canales_comunicacion, contrato.estado_documental) == ('', '', '')


@pytest.mark.django_db
def test_selector_de_version_muestra_solo_ultimas(client, user):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato
    inmueble = Inmueble.objects.create(titulo='Casa selector', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    original = DocumentoContrato.objects.create(contrato=contrato, nombre='original.pdf', archivo=b'original')
    ultimo = DocumentoContrato.objects.create(contrato=contrato, nombre='ultimo.pdf', archivo=b'ultimo', version_anterior=original, numero_version=2)
    client.force_login(user)
    response = client.get(reverse('inmuebles:contrato_detail', kwargs={'pk': contrato.pk}))
    assert response.status_code == 200
    assert list(response.context['versiones_disponibles']) == [ultimo]
    html = response.content.decode().split('id="docVersion"', 1)[1].split('</select>', 1)[0]
    assert 'ultimo.pdf' in html and 'original.pdf' not in html


@pytest.mark.django_db
def test_version_anterior_de_otra_cuenta_rechazada(jwt_client, user):
    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato
    from apps.users.accounts import ensure_account_for_user
    other = get_user_model().objects.create_user(username='otra-cuenta', password='password')
    other_account = ensure_account_for_user(other)
    local = Inmueble.objects.create(titulo='Local', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    foreign = Inmueble.objects.create(cuenta=other_account, titulo='Ajeno', direccion='Calle', creado_por=other, latitud=0, longitud=0)
    propio = Contrato.objects.create(inmueble=local, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    ajeno = Contrato.objects.create(inmueble=foreign, tipo='venta', fecha_inicio='2020-01-01', monto=100, creado_por=other)
    documento = DocumentoContrato.objects.create(contrato=ajeno, archivo=b'privado')
    response = jwt_client.post(reverse('api_documento_create'), {'contrato': propio.pk, 'version_anterior': documento.pk, 'archivo': SimpleUploadedFile('v2.pdf', b'%PDF-content', content_type='application/pdf')}, format='multipart')
    assert response.status_code == 400
    assert not DocumentoContrato.objects.filter(contrato=propio).exists()

@pytest.mark.django_db(transaction=True)
def test_migracion_conserva_contrato_y_documento_historicos(user):
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    inmueble = Inmueble.objects.create(titulo='Histórico', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    old_target = ('inmuebles', '0023_documentocontrato_compartido_con_perfil_and_more')
    new_target = ('inmuebles', '0028_movimientogarantia_contrato_renovado_and_more')
    executor = MigrationExecutor(connection)
    try:
        executor.migrate([old_target])
        old_apps = executor.loader.project_state([old_target]).apps
        OldContrato = old_apps.get_model('inmuebles', 'Contrato')
        OldDocumento = old_apps.get_model('inmuebles', 'DocumentoContrato')
        contrato = OldContrato.objects.create(inmueble_id=inmueble.pk, tipo='alquiler', frecuencia_pago='diario', fecha_inicio='2000-01-01', monto='123.45', moneda='EUR', garantia='50.00', creado_por_id=user.pk)
        documento = OldDocumento.objects.create(contrato_id=contrato.pk, nombre='histórico.pdf', archivo=b'historico')
        executor = MigrationExecutor(connection)
        executor.migrate([new_target])
        new_apps = executor.loader.project_state([new_target]).apps
        NuevoContrato = new_apps.get_model('inmuebles', 'Contrato')
        NuevoDocumento = new_apps.get_model('inmuebles', 'DocumentoContrato')
        contrato_actual = NuevoContrato.objects.get(pk=contrato.pk)
        documento_actual = NuevoDocumento.objects.get(pk=documento.pk)
        assert (contrato_actual.frecuencia_pago, contrato_actual.moneda, str(contrato_actual.monto)) == ('diario', 'EUR', '123.45')
        assert contrato_actual.garantia == 50 and not contrato_actual.movimientos_garantia.exists()
        assert contrato_actual.fecha_entrega is None
        assert (contrato_actual.destino, contrato_actual.canales_comunicacion, contrato_actual.estado_documental) == ('', '', '')
        assert bytes(documento_actual.archivo) == b'historico'
        assert documento_actual.numero_version == 1 and documento_actual.version_anterior is None
        assert documento_actual.subido_por is None and not documento_actual.compartido_inquilino
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
