from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from apps.inmuebles.models import Contrato, Inmueble

@pytest.mark.django_db
def test_garantia_historica_y_movimientos(user):
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, garantia=200, creado_por=user)
    assert saldo_garantia(contrato) == 0
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('200'), actor=user, referencia='recibo-1')
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('200'), actor=user, referencia='recibo-1')
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='deduccion', monto=Decimal('10'), actor=user, referencia='ded-1')
    registrar_movimiento(contrato, tipo='deduccion', monto=Decimal('50'), actor=user, referencia='ded-1', motivo='Daño', evidencia=b'foto')
    registrar_movimiento(contrato, tipo='devolucion', monto=Decimal('100'), actor=user, referencia='dev-1')
    assert saldo_garantia(contrato) == Decimal('50')
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='devolucion', monto=Decimal('51'), actor=user, referencia='dev-2')
    registrar_movimiento(contrato, tipo='devolucion', monto=Decimal('50'), actor=user, referencia='dev-2')
    assert saldo_garantia(contrato) == 0

@pytest.mark.django_db
def test_renovacion_exige_decision_y_traslada_solo_una_vez(user):
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.services import renovar_contrato, ContratoError
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('200'), actor=user, referencia='r')
    with pytest.raises(ContratoError):
        renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100)
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='trasladar', actor=user)
    assert saldo_garantia(contrato) == 0
    assert saldo_garantia(nuevo) == 200
    with pytest.raises(ContratoError):
        renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='trasladar', actor=user)

@pytest.mark.django_db
def test_gestion_web_restringida_y_fecha_entrega(client, user):
    from django.urls import reverse
    from django.contrib.auth import get_user_model
    from apps.users.models import MembresiaCuenta
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    url = reverse('inmuebles:garantia_gestion', kwargs={'pk': contrato.pk})
    client.force_login(user)
    assert client.post(url, {'accion': 'fecha_entrega', 'fecha_entrega': '2027-03-01'}).status_code == 302
    contrato.refresh_from_db()
    assert str(contrato.fecha_entrega) == '2027-03-01' and contrato.fecha_finalizacion is None
    assert client.post(url, {'accion': 'movimiento', 'tipo': 'recepcion', 'monto': '100', 'referencia': 'recibo-1'}).status_code == 302
    tenant = get_user_model().objects.create_user(username='no-admin', password='x')
    MembresiaCuenta.objects.create(cuenta=inmueble.cuenta, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    client.force_login(tenant)
    assert client.post(url, {'accion': 'movimiento', 'tipo': 'devolucion', 'monto': '1', 'referencia': 'fraude'}).status_code in (403, 404)
    assert contrato.movimientos_garantia.count() == 1

@pytest.mark.django_db
def test_contrato_trasladado_no_admite_nuevos_movimientos(user):
    from apps.inmuebles.services_garantias import registrar_movimiento
    from apps.inmuebles.services import renovar_contrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='1')
    renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='trasladar', actor=user)
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='2')

@pytest.mark.django_db
def test_evidencia_privada_solo_administrador(client, user):
    from django.urls import reverse
    from django.contrib.auth import get_user_model
    from apps.users.models import MembresiaCuenta
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='r')
    movimiento = registrar_movimiento(contrato, tipo='deduccion', monto=Decimal('5'), actor=user, referencia='d', motivo='Daño', evidencia=b'privado')
    url = reverse('inmuebles:garantia_evidencia', kwargs={'pk': movimiento.pk})
    tenant = get_user_model().objects.create_user(username='tenant-e', password='x')
    MembresiaCuenta.objects.create(cuenta=inmueble.cuenta, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    client.force_login(tenant)
    assert client.get(url).status_code in (403, 404)
    client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200 and response.content == b'privado'
    assert response['Content-Disposition'].startswith('attachment;')

@pytest.mark.django_db
def test_api_renovacion_traslada_saldo(jwt_client, user):
    from django.urls import reverse
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('25'), actor=user, referencia='r')
    data = {'fecha_inicio': '2027-01-01', 'monto': '100', 'garantia_accion': 'trasladar'}
    response = jwt_client.post(reverse('api_contrato_renovar', kwargs={'pk': contrato.pk}), data, format='json')
    assert response.status_code == 201, response.data
    assert saldo_garantia(contrato) == 0
    assert saldo_garantia(Contrato.objects.get(pk=response.data['id'])) == 25

@pytest.mark.django_db
def test_renovacion_liquida_devolucion_explicita(user):
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.services import renovar_contrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('25'), actor=user, referencia='r')
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='liquidar', actor=user)
    assert saldo_garantia(contrato) == saldo_garantia(nuevo) == 0
    assert contrato.movimientos_garantia.filter(tipo='devolucion', monto=25).exists()

@pytest.mark.django_db
def test_traslado_rechaza_moneda_distinta_sin_efectos(user):
    from apps.inmuebles.services import renovar_contrato, ContratoError
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, moneda='USD', creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='r')
    with pytest.raises(ContratoError):
        renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, moneda='EUR', garantia_accion='trasladar', actor=user)
    contrato.refresh_from_db()
    assert contrato.estado == 'activo' and inmueble.contratos.count() == 1
    assert saldo_garantia(contrato) == 10

@pytest.mark.django_db
def test_otra_cuenta_no_accede_ni_registra(client, user):
    from django.urls import reverse
    from django.contrib.auth import get_user_model
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='r')
    movimiento = registrar_movimiento(contrato, tipo='deduccion', monto=Decimal('5'), actor=user, referencia='d', motivo='Daño', evidencia=b'privado')
    other = get_user_model().objects.create_user(username='otra-cuenta', password='x')
    from apps.users.accounts import ensure_account_for_user
    ensure_account_for_user(other)
    client.force_login(other)
    url = reverse('inmuebles:garantia_gestion', kwargs={'pk': contrato.pk})
    assert client.get(url).status_code in (403, 404)
    assert client.post(url, {'accion': 'movimiento', 'tipo': 'devolucion', 'monto': '1', 'referencia': 'fraude'}).status_code in (403, 404)
    assert client.get(reverse('inmuebles:garantia_evidencia', kwargs={'pk': movimiento.pk})).status_code in (403, 404)
    assert contrato.movimientos_garantia.count() == 2

@pytest.mark.django_db
def test_monto_minimo_de_un_centavo_es_valido(user):
    from apps.inmuebles.models import MovimientoGarantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    movimiento = MovimientoGarantia(contrato=contrato, actor=user, tipo='recepcion', monto=Decimal('0.01'), referencia='centavo')
    movimiento.full_clean()

@pytest.mark.django_db
@pytest.mark.parametrize('metodo', ['get', 'post'])
def test_renovacion_web_exige_administrador_sin_depender_de_middleware(rf, user, metodo):
    from django.contrib.auth import get_user_model
    from django.http import Http404
    from apps.inmuebles.views import contrato_renovar
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.users.models import MembresiaCuenta
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='r')
    tenant = get_user_model().objects.create_user(username='inquilino-renueva', password='x')
    MembresiaCuenta.objects.create(cuenta=inmueble.cuenta, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    data = {'fecha_inicio': '2027-01-01', 'monto': '100', 'moneda': 'USD', 'garantia_accion': 'liquidar'}
    request = getattr(rf, metodo)('/inmuebles/contratos/1/renovar/', data)
    request.user = tenant
    request.cuenta = inmueble.cuenta
    with pytest.raises(Http404):
        contrato_renovar(request, contrato.pk)
    contrato.refresh_from_db()
    assert contrato.estado == 'activo' and inmueble.contratos.count() == 1
    assert saldo_garantia(contrato) == 10

@pytest.mark.django_db
def test_renovacion_web_administrador_puede_trasladar(client, user):
    from django.urls import reverse
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='r')
    client.force_login(user)
    url = reverse('inmuebles:contrato_renovar', kwargs={'pk': contrato.pk})
    assert client.get(url).status_code == 200
    response = client.post(url, {'fecha_inicio': '2027-01-01', 'monto': '100', 'moneda': 'USD', 'garantia_accion': 'trasladar'})
    assert response.status_code == 302
    nuevo = inmueble.contratos.exclude(pk=contrato.pk).get()
    assert saldo_garantia(contrato) == 0 and saldo_garantia(nuevo) == 10

@pytest.mark.django_db
def test_rechaza_recepcion_que_exceda_saldo_maximo(user):
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('9999999999.99'), actor=user, referencia='uno')
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('0.01'), actor=user, referencia='dos')
    assert saldo_garantia(contrato) == Decimal('9999999999.99')

@pytest.mark.django_db
@pytest.mark.parametrize('accion,prefijo,tipo', [('trasladar', 'traslado-a-', 'traslado_salida'), ('liquidar', 'liquidacion-renovacion-', 'devolucion')])
def test_renovacion_referencia_interna_no_colisiona_y_traza_contrato(user, accion, prefijo, tipo):
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.services import renovar_contrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia=prefijo + str(contrato.pk + 1))
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion=accion, actor=user)
    movimiento = contrato.movimientos_garantia.get(tipo=tipo)
    assert movimiento.contrato_renovado_id == nuevo.pk and movimiento.referencia is None
    assert saldo_garantia(contrato) == 0

@pytest.mark.django_db
def test_fallo_a_mitad_de_traslado_revierte_todo(user, monkeypatch):
    from apps.inmuebles.models import MovimientoGarantia
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.services import renovar_contrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto=Decimal('10'), actor=user, referencia='recibo')
    original = MovimientoGarantia.objects.create
    def crear(**kwargs):
        if kwargs.get('tipo') == 'traslado_entrada':
            raise RuntimeError('error simulado')
        return original(**kwargs)
    monkeypatch.setattr(MovimientoGarantia.objects, 'create', crear)
    with pytest.raises(RuntimeError):
        renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='trasladar', actor=user)
    contrato.refresh_from_db()
    assert contrato.estado == 'activo' and inmueble.contratos.count() == 1
    assert contrato.movimientos_garantia.count() == 1 and saldo_garantia(contrato) == 10

@pytest.mark.django_db
@pytest.mark.parametrize('interfaz', ['web', 'api'])
def test_saldo_historico_excesivo_muestra_error_sin_renovar(client, jwt_client, user, interfaz):
    from django.urls import reverse
    from apps.inmuebles.models import MovimientoGarantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    for ref in ('uno', 'dos'):
        MovimientoGarantia.objects.create(contrato=contrato, tipo='recepcion', monto=Decimal('6000000000'), referencia=ref, actor=user)
    data = {'fecha_inicio': '2027-01-01', 'monto': '100', 'moneda': 'USD', 'garantia_accion': 'trasladar'}
    if interfaz == 'web':
        client.force_login(user)
        response = client.post(reverse('inmuebles:contrato_renovar', kwargs={'pk': contrato.pk}), data)
        assert response.status_code == 200 and 'saldo excede'.encode() in response.content
    else:
        response = jwt_client.post(reverse('api_contrato_renovar', kwargs={'pk': contrato.pk}), data, format='json')
        assert response.status_code == 400 and 'saldo excede' in str(response.data)
    contrato.refresh_from_db()
    assert contrato.estado == 'activo' and inmueble.contratos.count() == 1

@pytest.mark.django_db
def test_renovacion_rechaza_saldo_historico_negativo(user):
    from apps.inmuebles.models import MovimientoGarantia
    from apps.inmuebles.services import renovar_contrato, ContratoError
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    MovimientoGarantia.objects.create(contrato=contrato, tipo='devolucion', monto=Decimal('10'), referencia='anterior', actor=user)
    with pytest.raises(ContratoError):
        renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion='trasladar', actor=user)
    contrato.refresh_from_db()
    assert contrato.estado == 'activo' and inmueble.contratos.count() == 1

@pytest.mark.django_db
@pytest.mark.parametrize('accion', ['liquidar', 'trasladar'])
def test_recepcion_rechazada_en_contrato_renovado(user, accion):
    from django.core.exceptions import ValidationError
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.services import renovar_contrato
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=user, referencia='inicial')
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, garantia_accion=accion, actor=user)
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=user, referencia='tardio')
    assert saldo_garantia(contrato) == 0
    assert saldo_garantia(nuevo) == (10 if accion == 'trasladar' else 0)

@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("historica", [False, True])
def test_postgres_recepcion_espera_renovacion(historica):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import connection, transaction, close_old_connections
    from django.core.exceptions import ValidationError
    from apps.inmuebles.services_garantias import registrar_movimiento
    from apps.inmuebles.services import renovar_contrato
    from apps.users.accounts import ensure_account_for_user
    from django.contrib.auth import get_user_model
    if connection.vendor != 'postgresql':
        pytest.skip('Requires PostgreSQL row locks')
    admin = get_user_model().objects.create_user(username='garantia-lock-admin')
    cuenta = ensure_account_for_user(admin)
    inmueble = Inmueble.objects.create(cuenta=cuenta, titulo='Casa', direccion='Calle', creado_por=admin)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=admin)
    started = Event()
    def attempt():
        close_old_connections()
        started.set()
        try:
            with pytest.raises(ValidationError):
                registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=admin, referencia='tardio', recepcion_historica=historica, fecha_recepcion_historica=__import__('datetime').date(2020, 2, 1) if historica else None, evidencia=b'recibo' if historica else None)
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=1) as executor:
        with transaction.atomic():
            Contrato.objects.select_for_update().get(pk=contrato.pk)
            future = executor.submit(attempt)
            assert started.wait(5)
            renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, actor=admin)
        future.result(timeout=10)
    assert not contrato.movimientos_garantia.exists()

@pytest.mark.django_db
def test_recepcion_historica_explicita_con_comprobante_y_fecha_permite_liquidar(client, user):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    from apps.inmuebles.services_garantias import saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', fecha_finalizacion='2021-01-01', estado='finalizado', monto=100, creado_por=user)
    url = reverse('inmuebles:garantia_gestion', kwargs={'pk': contrato.pk})
    client.force_login(user)
    data = {'accion': 'movimiento', 'tipo': 'recepcion', 'monto': '50', 'referencia': 'recibo-antiguo', 'recepcion_historica': 'on', 'fecha_recepcion_historica': '2020-02-01', 'evidencia': SimpleUploadedFile('recibo.pdf', b'comprobante')}
    assert client.post(url, data).status_code == 302
    movimiento = contrato.movimientos_garantia.get()
    assert str(movimiento.fecha_recepcion_historica) == '2020-02-01'
    assert bytes(movimiento.evidencia) == b'comprobante'
    assert saldo_garantia(contrato) == 50
    assert b'hist' in client.get(url).content
    assert client.post(url, {'accion': 'movimiento', 'tipo': 'devolucion', 'monto': '50', 'referencia': 'devuelto'}).status_code == 302
    assert saldo_garantia(contrato) == 0

@pytest.mark.django_db
def test_recepcion_historica_exige_datos_y_no_reabre_cierre(user):
    from datetime import date
    from django.core.exceptions import ValidationError
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', fecha_finalizacion='2021-01-01', estado='finalizado', monto=100, creado_por=user)
    base = dict(tipo='recepcion', monto='10', actor=user, referencia='hist', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'recibo')
    for overrides in ({'evidencia': None}, {'fecha_recepcion_historica': None}, {'fecha_recepcion_historica': date(2021, 2, 1)}, {'fecha_recepcion_historica': date(2019, 1, 1)}, {'recepcion_historica': False}):
        with pytest.raises(ValidationError):
            registrar_movimiento(contrato, **(base | overrides))
    registrar_movimiento(contrato, **base)
    registrar_movimiento(contrato, tipo='devolucion', monto='10', actor=user, referencia='dev')
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, **(base | {'referencia': 'segunda'}))

@pytest.mark.django_db
def test_recepcion_historica_no_reabre_renovacion_sin_saldo(user):
    from datetime import date
    from django.core.exceptions import ValidationError
    from apps.inmuebles.services import renovar_contrato
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, actor=user)
    contrato.refresh_from_db()
    assert contrato.renovado_por_id == nuevo.pk
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=user, referencia='hist', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'recibo')

@pytest.mark.django_db
@pytest.mark.parametrize('tipo', ['alquiler', 'venta'])
def test_otro_contrato_no_impide_captura_historica(user, tipo):
    from datetime import date
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    from apps.inmuebles.models import Inquilino
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0, tipo_alquiler=Inmueble.TipoAlquiler.POR_HABITACIONES, habitaciones=2)
    primero = Inquilino.objects.create(cuenta=inmueble.cuenta, nombre='Primero', creado_por=user)
    segundo = Inquilino.objects.create(cuenta=inmueble.cuenta, nombre='Segundo', creado_por=user)
    anterior = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=primero, tipo='alquiler', fecha_inicio='2020-01-01', fecha_finalizacion='2021-01-01', estado='finalizado', monto=100, creado_por=user)
    Contrato.objects.create(inmueble=inmueble, inquilino_registrado=segundo, tipo=tipo, fecha_inicio='2022-01-01', monto=100, creado_por=user)
    registrar_movimiento(anterior, tipo='recepcion', monto='10', actor=user, referencia='recibo', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'recibo')
    assert saldo_garantia(anterior) == 10

@pytest.mark.django_db
def test_continuidad_historica_desconocida_guarda_evidencia_sin_saldo(client, user):
    from datetime import date
    from django.urls import reverse
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', fecha_finalizacion='2021-01-01', estado='finalizado', continuidad_desconocida=True, monto=100, creado_por=user)
    movimiento = registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=user, referencia='recibo', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'recibo')
    assert movimiento.pendiente_revision and saldo_garantia(contrato) == 0
    with pytest.raises(ValidationError):
        registrar_movimiento(contrato, tipo='devolucion', monto='10', actor=user, referencia='devolucion')
    client.force_login(user)
    url = reverse('inmuebles:garantia_gestion', kwargs={'pk': contrato.pk})
    assert b'Pendiente de revisi' in client.get(url).content
    data = {'accion': 'aprobar_recepcion', 'movimiento': movimiento.pk}
    assert client.post(url, data).status_code == 200
    movimiento.refresh_from_db()
    assert movimiento.pendiente_revision and saldo_garantia(contrato) == 0
    data['confirma_revision'] = 'on'
    assert client.post(url, data).status_code == 302
    movimiento.refresh_from_db()
    assert not movimiento.pendiente_revision and movimiento.revisado_por == user and movimiento.revisado_en
    assert saldo_garantia(contrato) == 10
    assert client.post(url, data).status_code == 200
    assert saldo_garantia(contrato) == 10
    registrar_movimiento(contrato, tipo='devolucion', monto='10', actor=user, referencia='dev')
    assert saldo_garantia(contrato) == 0

@pytest.mark.django_db(transaction=True)
def test_postgres_aprobaciones_concurrentes_no_duplican_saldo():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date
    from threading import Barrier
    from django.contrib.auth import get_user_model
    from django.db import connection, close_old_connections
    from apps.users.accounts import ensure_account_for_user
    from apps.inmuebles.services_garantias import registrar_movimiento, aprobar_recepcion_historica, saldo_garantia
    if connection.vendor != 'postgresql':
        pytest.skip('Requires PostgreSQL row locks')
    admin = get_user_model().objects.create_user(username='historica-lock-admin')
    cuenta = ensure_account_for_user(admin)
    inmueble = Inmueble.objects.create(cuenta=cuenta, titulo='Casa', direccion='Calle', creado_por=admin)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', fecha_finalizacion='2021-01-01', estado='finalizado', continuidad_desconocida=True, monto=100, creado_por=admin)
    movimiento = registrar_movimiento(contrato, tipo='recepcion', monto='10', actor=admin, referencia='hist', recepcion_historica=True, fecha_recepcion_historica=date(2020, 2, 1), evidencia=b'recibo')
    barrier = Barrier(2)
    def aprobar():
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            try:
                aprobar_recepcion_historica(contrato=contrato, movimiento_id=movimiento.pk, actor=admin, confirma=True)
                return 'aprobado'
            except ValidationError:
                return 'rechazado'
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: aprobar(), range(2)))
    assert sorted(resultados) == ['aprobado', 'rechazado']
    assert saldo_garantia(contrato) == 10

@pytest.mark.django_db
def test_migracion_marca_continuidad_de_cierres_existentes(user):
    from importlib import import_module
    from types import SimpleNamespace
    from django.apps import apps
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    finalizado = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', estado='finalizado', monto=100, creado_por=user)
    activo = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2021-01-01', monto=100, creado_por=user)
    migracion = import_module('apps.inmuebles.migrations.0037_continuidad_garantia')
    migracion.marcar_continuidad_desconocida(apps, SimpleNamespace(connection=SimpleNamespace(alias='default')))
    finalizado.refresh_from_db()
    activo.refresh_from_db()
    assert finalizado.continuidad_desconocida
    assert activo.continuidad_desconocida
    activo.estado = 'finalizado'
    activo.fecha_finalizacion = '2022-01-01'
    activo.save(update_fields=['estado', 'fecha_finalizacion'])
    from datetime import date
    from apps.inmuebles.services_garantias import registrar_movimiento, saldo_garantia
    movimiento = registrar_movimiento(activo, tipo='recepcion', monto='10', actor=user, referencia='recibo', recepcion_historica=True, fecha_recepcion_historica=date(2021, 2, 1), evidencia=b'recibo')
    assert movimiento.pendiente_revision and saldo_garantia(activo) == 0

@pytest.mark.django_db
def test_guardado_obsoleto_no_borra_vinculo_de_renovacion(user):
    from apps.inmuebles.services import renovar_contrato
    from apps.inmuebles.services_garantias import registrar_movimiento
    inmueble = Inmueble.objects.create(titulo='Casa', direccion='Calle', creado_por=user, latitud=0, longitud=0)
    contrato = Contrato.objects.create(inmueble=inmueble, tipo='alquiler', fecha_inicio='2020-01-01', monto=100, creado_por=user)
    obsoleto = Contrato.objects.get(pk=contrato.pk)
    nuevo = renovar_contrato(contrato, fecha_inicio='2027-01-01', fecha_fin=None, monto=100, actor=user)
    obsoleto.save()
    obsoleto.refresh_from_db()
    assert obsoleto.renovado_por_id == nuevo.pk and obsoleto.estado == 'finalizado'
    with pytest.raises(ValidationError):
        registrar_movimiento(obsoleto, tipo='recepcion', monto='10', actor=user, referencia='tardio')
