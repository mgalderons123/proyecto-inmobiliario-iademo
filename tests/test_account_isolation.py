import pytest
from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.inmuebles.models import Contrato, Cuota, Inmueble, Pago, Propietario
from apps.users.models import Cuenta, MembresiaCuenta


User = get_user_model()


def _share_data(doc):
    profile = doc.contrato.inquilino_registrado
    return {"compartido": "1", "perfil_esperado": str(profile.pk), "usuario_esperado": str(profile.user_id), "generacion_esperada": str(doc.contrato.generacion_identidad)}


@pytest.fixture
def isolated_accounts(user):
    account_a = user.membresias_cuenta.get().cuenta
    other = User.objects.create_user(username="other-admin", password="testpass123")
    account_b = Cuenta.objects.create(nombre="Cuenta B")
    MembresiaCuenta.objects.create(
        cuenta=account_b,
        user=other,
        rol=MembresiaCuenta.Roles.PROPIETARIO,
    )
    inmueble_a = Inmueble.objects.create(
        cuenta=account_a,
        titulo="Visible A",
        direccion="Calle A",
        creado_por=user,
    )
    inmueble_b = Inmueble.objects.create(
        cuenta=account_b,
        titulo="Oculto B",
        direccion="Calle B",
        creado_por=other,
    )
    propietario_b = Propietario.objects.create(
        cuenta=account_b,
        nombre="Propietario B",
        creado_por=other,
    )
    return account_a, account_b, inmueble_a, inmueble_b, propietario_b


@pytest.mark.django_db
def test_api_list_only_returns_active_account(jwt_client, isolated_accounts):
    _, _, inmueble_a, _, _ = isolated_accounts

    response = jwt_client.get("/api/v1/inmuebles/")

    assert response.status_code == 200
    assert [item["id"] for item in response.data] == [inmueble_a.id]


@pytest.mark.django_db
def test_api_foreign_account_object_returns_404(jwt_client, isolated_accounts):
    _, _, _, inmueble_b, _ = isolated_accounts

    response = jwt_client.get(f"/api/v1/inmuebles/{inmueble_b.pk}/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_api_rejects_foreign_relation(jwt_client, isolated_accounts):
    _, _, _, _, propietario_b = isolated_accounts

    response = jwt_client.post(
        "/api/v1/inmuebles/",
        {
            "titulo": "Intento cruzado",
            "direccion": "Calle C",
            "tipo": Inmueble.Tipo.CASA,
            "propietario": propietario_b.pk,
        },
        format="json",
    )

    assert response.status_code == 400
    assert "propietario" in response.data


@pytest.mark.django_db
def test_api_rejects_unrelated_account_header(user, isolated_accounts):
    _, account_b, _, _, _ = isolated_accounts
    client = APIClient()
    token = RefreshToken.for_user(user).access_token
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_ACCOUNT_ID=str(account_b.pk),
    )

    response = client.get("/api/v1/inmuebles/")

    assert response.status_code == 403


@pytest.mark.django_db
def test_private_receipt_download_does_not_cross_accounts(auth_client, isolated_accounts):
    _, _, _, inmueble_b, _ = isolated_accounts
    contrato = Contrato.objects.create(
        inmueble=inmueble_b,
        tipo=Contrato.Tipo.ALQUILER,
        fecha_inicio=date.today(),
        monto=Decimal("100.00"),
        creado_por=inmueble_b.creado_por,
    )
    cuota = Cuota.objects.create(
        contrato=contrato,
        numero=1,
        fecha_vencimiento=date.today(),
        monto=Decimal("100.00"),
    )
    pago = Pago.objects.create(
        cuota=cuota,
        monto=Decimal("100.00"),
        fecha_pago=date.today(),
        archivo_comprobante=SimpleUploadedFile(
            "comprobante.pdf", b"%PDF-private", content_type="application/pdf"
        ),
    )

    response = auth_client.get(f"/inmuebles/mi-portal/pagos/{pago.pk}/comprobante/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_portal_document_download_requires_linked_tenant(client, user, isolated_accounts):
    from apps.inmuebles.models import DocumentoContrato, Inquilino

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username="tenant-document", password="testpass123")
    MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    linked = Inquilino.objects.create(cuenta=account, user=tenant, nombre="Tenant", creado_por=user)
    own = Contrato.objects.create(inmueble=inmueble, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user, inquilino_registrado=linked)
    other = Contrato.objects.create(inmueble=inmueble, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    own_doc = DocumentoContrato.objects.create(contrato=own, archivo=b"own", nombre="own.pdf")
    other_doc = DocumentoContrato.objects.create(contrato=other, archivo=b"private", nombre="private.pdf")
    client.force_login(tenant)

    assert client.get(f"/inmuebles/mi-portal/documentos/{own_doc.pk}/descargar/").status_code in (403, 404)
    assert client.get(f"/inmuebles/mi-portal/documentos/{other_doc.pk}/descargar/").status_code in (403, 404)


@pytest.mark.django_db
def test_portal_contracts_restricts_account_and_verified_link(client, user, isolated_accounts):
    from apps.inmuebles.models import Inquilino

    account, _, inmueble, foreign_inmueble, _ = isolated_accounts
    tenant = User.objects.create_user(username="tenant-contracts", password="testpass123")
    MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    linked = Inquilino.objects.create(cuenta=account, user=tenant, nombre="Tenant", creado_por=user)
    def contract(property_, **kwargs):
        return Contrato.objects.create(inmueble=property_, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user, **kwargs)
    own = contract(inmueble, inquilino_registrado=linked)
    other = contract(inmueble)
    foreign = contract(foreign_inmueble, inquilino=tenant)
    unverified = contract(inmueble, inquilino=tenant)
    client.force_login(tenant)
    response = client.get('/inmuebles/mi-portal/contratos/')
    assert response.status_code == 200
    assert list(response.context['contratos']) == [own]
    for obj in (other, foreign, unverified):
        assert client.get(f'/inmuebles/mi-portal/contratos/{obj.pk}/cuotas/').status_code in (403, 404)


@pytest.mark.django_db
def test_unlinked_member_cannot_download_document(client, user, isolated_accounts):
    from apps.inmuebles.models import DocumentoContrato

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username='tenant-unlinked', password='testpass123')
    MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino=tenant, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contrato, archivo=b'private', nombre='private.pdf')
    client.force_login(tenant)
    assert client.get(f'/inmuebles/mi-portal/documentos/{doc.pk}/descargar/').status_code in (403, 404)


@pytest.mark.django_db
def test_contract_access_requires_active_membership(user, isolated_accounts):
    from apps.inmuebles.models import Inquilino
    from apps.inmuebles.permissions import can_access_contract

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username='inactive-tenant', password='testpass123')
    membership = MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    linked = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=linked, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    assert can_access_contract(tenant, account, contrato)
    membership.activa = False
    membership.save(update_fields=['activa'])
    assert not can_access_contract(tenant, account, contrato)


@pytest.mark.django_db(transaction=True)
def test_linked_tenant_cannot_access_other_account_or_other_tenant_receipt(client, user, isolated_accounts):
    from apps.inmuebles.models import Inquilino

    account, account_b, inmueble, foreign_inmueble, _ = isolated_accounts
    tenant = User.objects.create_user(username='tenant-multiple', password='testpass123')
    for cuenta in (account, account_b):
        MembresiaCuenta.objects.create(cuenta=cuenta, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    linked_a = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant A', creado_por=user)
    linked_b = Inquilino.objects.create(cuenta=account_b, user=tenant, nombre='Tenant B', creado_por=user)
    def contract(property_, linked):
        return Contrato.objects.create(inmueble=property_, inquilino_registrado=linked, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    own = contract(inmueble, linked_a)
    foreign = contract(foreign_inmueble, linked_b)
    other = contract(inmueble, None)
    def payment(contrato):
        cuota = Cuota.objects.create(contrato=contrato, numero=1, fecha_vencimiento=date.today(), monto=100)
        return Pago.objects.create(cuota=cuota, monto=100, fecha_pago=date.today(), archivo_comprobante=SimpleUploadedFile('receipt.pdf', b'%PDF-test', content_type='application/pdf'))
    own_pago, other_pago, foreign_pago = map(payment, (own, other, foreign))
    client.force_login(tenant)
    response = client.get(f'/inmuebles/mi-portal/pagos/{own_pago.pk}/comprobante/')
    assert response.status_code == 200
    response.close()
    for pago in (other_pago, foreign_pago):
        assert client.get(f'/inmuebles/mi-portal/pagos/{pago.pk}/comprobante/').status_code in (403, 404)
        assert client.get(f'/inmuebles/mi-portal/pagos/{pago.pk}/').status_code in (403, 404)
        assert client.get(f'/inmuebles/mi-portal/cuotas/{pago.cuota_id}/pagar/').status_code in (403, 404)


@pytest.mark.django_db
def test_document_sharing_is_explicit_and_scoped(client, user, isolated_accounts):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, Inquilino

    account, _, inmueble, foreign_inmueble, _ = isolated_accounts
    tenant = User.objects.create_user(username='tenant-shared', password='testpass123')
    MembresiaCuenta.objects.create(cuenta=account, user=tenant, rol=MembresiaCuenta.Roles.INQUILINO)
    linked = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant', creado_por=user)
    def contract(property_, linked=None):
        return Contrato.objects.create(inmueble=property_, inquilino_registrado=linked, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    own = contract(inmueble, linked)
    other_user = User.objects.create_user(username='other-shared', password='testpass123')
    other_profile = Inquilino.objects.create(cuenta=account, user=other_user, nombre='Other', creado_por=user)
    other = contract(inmueble, other_profile)
    foreign = contract(foreign_inmueble)
    internal = DocumentoContrato.objects.create(contrato=own, archivo=b'internal', nombre='internal.pdf')
    shared = DocumentoContrato.objects.create(contrato=own, archivo=b'shared', nombre='shared.pdf')
    other_doc = DocumentoContrato.objects.create(contrato=other, archivo=b'other', nombre='other.pdf')
    foreign_doc = DocumentoContrato.objects.create(contrato=foreign, archivo=b'foreign', nombre='foreign.pdf')
    client.force_login(user)
    assert client.get(reverse('inmuebles:descargar_documento', kwargs={'pk': internal.pk})).status_code == 200
    assert client.get(reverse('inmuebles:descargar_documento', kwargs={'pk': foreign_doc.pk})).status_code == 404
    foreign_share = reverse('inmuebles:documento_compartir', kwargs={'pk': foreign_doc.pk})
    assert client.post(foreign_share, {'compartido': '1'}).status_code == 404
    assert client.get(reverse('inmuebles:documento_compartir', kwargs={'pk': shared.pk})).status_code == 405
    for doc in (shared, other_doc):
        url = reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk})
        assert client.post(url, _share_data(doc)).status_code == 302
    client.force_login(tenant)
    def download(doc):
        return client.get(reverse('inmuebles:portal_descargar_documento', kwargs={'pk': doc.pk}))
    response = client.get(reverse('inmuebles:portal_contratos'))
    assert b'shared.pdf' in response.content and b'internal.pdf' not in response.content
    assert download(shared).status_code == 200
    assert download(internal).status_code in (403, 404)
    assert download(other_doc).status_code in (403, 404)
    assert download(foreign_doc).status_code in (403, 404)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': internal.pk}), {'compartido': '1'}).status_code == 403
    cuota = Cuota.objects.create(contrato=other, numero=1, fecha_vencimiento=date.today(), monto=100)
    assert client.post(reverse('inmuebles:portal_pago_subir', kwargs={'cuota_pk': cuota.pk}), {}).status_code in (403, 404)
    assert client.get(reverse('api_contrato_detail', kwargs={'pk': own.pk})).status_code in (403, 404)
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': shared.pk}), {'compartido': '0'}).status_code == 302
    client.force_login(tenant)
    assert download(shared).status_code in (403, 404)


@pytest.mark.django_db
def test_shared_document_does_not_follow_changed_tenant_identity(client, user, isolated_accounts):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, Inquilino

    account, _, inmueble, _, _ = isolated_accounts
    first = User.objects.create_user(username='share-first', password='testpass123')
    second = User.objects.create_user(username='share-second', password='testpass123')
    first_profile = Inquilino.objects.create(cuenta=account, user=first, nombre='First', creado_por=user)
    second_profile = Inquilino.objects.create(cuenta=account, user=second, nombre='Second', creado_por=user)
    contract = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=first_profile, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contract, archivo=b'private', nombre='private.pdf')
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), _share_data(doc)).status_code == 302
    client.force_login(first)
    url = reverse('inmuebles:portal_descargar_documento', kwargs={'pk': doc.pk})
    assert client.get(url).status_code == 200
    stale_request = _share_data(doc)
    contract.inquilino_registrado = second_profile
    contract.save(update_fields=['inquilino_registrado'])
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), stale_request).status_code == 409
    client.force_login(second)
    assert client.get(url).status_code in (403, 404)
    assert b'private.pdf' not in client.get(reverse('inmuebles:portal_contratos')).content
    contract.inquilino_registrado = first_profile
    contract.save(update_fields=['inquilino_registrado'])
    client.force_login(first)
    assert client.get(url).status_code in (403, 404)
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), _share_data(doc)).status_code == 302
    client.force_login(second)
    second_profile.user = None
    second_profile.save(update_fields=["user"])
    first_profile.user = second
    first_profile.save(update_fields=['user'])
    assert client.get(url).status_code in (403, 404)
    assert b'private.pdf' not in client.get(reverse('inmuebles:portal_contratos')).content
    first_profile.user = None
    first_profile.save(update_fields=['user'])
    first_profile.user = first
    first_profile.save(update_fields=['user'])
    client.force_login(first)
    assert client.get(url).status_code in (403, 404)
    from apps.inmuebles.models import EventoDocumentoContrato
    assert EventoDocumentoContrato.objects.filter(documento=doc, accion='revocar').count() == 2


@pytest.mark.django_db
def test_document_actions_are_recorded(client, user, isolated_accounts):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, EventoDocumentoContrato, Inquilino

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username='audit-tenant', password='testpass123')
    profile = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Audit', creado_por=user)
    contract = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=profile, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contract, archivo=b'doc', nombre='doc.pdf')
    client.force_login(user)
    share = reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk})
    assert client.post(share, _share_data(doc)).status_code == 302
    client.force_login(tenant)
    assert client.get(reverse('inmuebles:portal_descargar_documento', kwargs={'pk': doc.pk})).status_code == 200
    client.force_login(user)
    assert client.post(share, {'compartido': '0'}).status_code == 302
    events = list(EventoDocumentoContrato.objects.filter(documento=doc).order_by('pk'))
    assert [event.accion for event in events] == ['compartir', 'descargar', 'revocar']
    assert [event.actor_id for event in events] == [user.pk, tenant.pk, user.pk]
    assert all(event.destinatario_id == tenant.pk and event.perfil_id == profile.pk for event in events)


@pytest.mark.django_db
def test_unlink_records_administrator_as_revocation_actor(client, user, isolated_accounts):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, EventoDocumentoContrato, Inquilino

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username='unlink-audit', password='testpass123')
    profile = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant', creado_por=user)
    contract = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=profile, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contract, archivo=b'doc', nombre='doc.pdf')
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), _share_data(doc)).status_code == 302
    assert client.post(reverse('inmuebles:inquilino_unlink_user', kwargs={'pk': profile.pk})).status_code == 302
    assert EventoDocumentoContrato.objects.filter(documento=doc, accion='revocar', actor=user).exists()


@pytest.mark.django_db
def test_deleting_linked_profile_revokes_and_audits_document(client, user, isolated_accounts):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, EventoDocumentoContrato, Inquilino

    account, _, inmueble, _, _ = isolated_accounts
    tenant = User.objects.create_user(username='delete-tenant', password='testpass123')
    profile = Inquilino.objects.create(cuenta=account, user=tenant, nombre='Tenant', creado_por=user)
    contract = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=profile, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contract, archivo=b'doc', nombre='doc.pdf')
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), _share_data(doc)).status_code == 302
    profile.delete()
    doc.refresh_from_db()
    assert not doc.compartido_inquilino
    assert EventoDocumentoContrato.objects.filter(documento=doc, accion='revocar', destinatario=tenant).exists()


@pytest.mark.django_db(transaction=True)
def test_postgres_concurrent_share_rejects_changed_recipient():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import connection, transaction, close_old_connections
    from django.test import Client
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, Inquilino
    from apps.users.accounts import ensure_account_for_user

    if connection.vendor != 'postgresql':
        pytest.skip('Requires PostgreSQL row locks')
    admin = User.objects.create_user(username='lock-admin', password='testpass123')
    account = ensure_account_for_user(admin)
    property_ = Inmueble.objects.create(cuenta=account, titulo='Casa', direccion='Calle', creado_por=admin)
    first = User.objects.create_user(username='lock-first', password='testpass123')
    second = User.objects.create_user(username='lock-second', password='testpass123')
    first_profile = Inquilino.objects.create(cuenta=account, user=first, nombre='First', creado_por=admin)
    second_profile = Inquilino.objects.create(cuenta=account, user=second, nombre='Second', creado_por=admin)
    contract = Contrato.objects.create(inmueble=property_, inquilino_registrado=first_profile, tipo=Contrato.Tipo.ALQUILER, fecha_inicio=date.today(), monto=100, creado_por=admin)
    doc = DocumentoContrato.objects.create(contrato=contract, archivo=b'doc', nombre='doc.pdf')
    stale_data = _share_data(doc)
    started = Event()
    def share():
        close_old_connections()
        client = Client()
        client.force_login(admin)
        started.set()
        try:
            return client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), stale_data).status_code
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=1) as executor:
        with transaction.atomic():
            Cuenta.objects.select_for_update().get(pk=account.pk)
            future = executor.submit(share)
            assert started.wait(5)
            contract.inquilino_registrado = second_profile
            contract.save(update_fields=['inquilino_registrado'])
        assert future.result(timeout=10) == 409
    doc.refresh_from_db()
    assert not doc.compartido_inquilino


@pytest.mark.django_db
def test_django_admin_forms_cannot_modify_sharing_fields(user):
    from django.contrib import admin
    from django.test import RequestFactory
    from apps.inmuebles.admin import DocumentoContratoAdmin, DocumentoContratoInline
    from apps.inmuebles.models import DocumentoContrato

    user.is_staff = user.is_superuser = True
    user.save(update_fields=['is_staff', 'is_superuser'])
    request = RequestFactory().get('/')
    request.user = user
    document_admin = DocumentoContratoAdmin(DocumentoContrato, admin.site)
    inline = DocumentoContratoInline(Contrato, admin.site)
    protected = {'compartido_inquilino', 'compartido_con_usuario', 'compartido_con_perfil'}
    assert protected.isdisjoint(document_admin.get_form(request).base_fields)
    assert protected.isdisjoint(inline.get_formset(request).form.base_fields)

@pytest.mark.django_db
def test_documento_compartir_rechaza_formulario_aba(client, user):
    from django.urls import reverse
    from apps.inmuebles.models import DocumentoContrato, Inquilino
    cuenta = user.membresias_cuenta.get().cuenta
    inmueble = Inmueble.objects.create(cuenta=cuenta, titulo='Casa', direccion='Calle', creado_por=user)
    a = User.objects.create_user(username='share-aba-a')
    b = User.objects.create_user(username='share-aba-b')
    pa = Inquilino.objects.create(cuenta=cuenta, user=a, nombre='A', creado_por=user)
    pb = Inquilino.objects.create(cuenta=cuenta, user=b, nombre='B', creado_por=user)
    contrato = Contrato.objects.create(inmueble=inmueble, inquilino_registrado=pa, tipo='alquiler', fecha_inicio=date.today(), monto=100, creado_por=user)
    doc = DocumentoContrato.objects.create(contrato=contrato, archivo=b'doc', nombre='doc.pdf')
    data = _share_data(doc)
    contrato.inquilino_registrado = pb
    contrato.save(update_fields=['inquilino_registrado'])
    contrato.inquilino_registrado = pa
    contrato.save(update_fields=['inquilino_registrado'])
    client.force_login(user)
    assert client.post(reverse('inmuebles:documento_compartir', kwargs={'pk': doc.pk}), data).status_code == 409
    doc.refresh_from_db()
    assert not doc.compartido_inquilino
