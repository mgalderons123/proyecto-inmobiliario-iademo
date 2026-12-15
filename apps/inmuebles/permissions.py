"""Account-scoped contract permissions shared by web and API."""
from django.db.models import Q

from apps.users.accounts import user_can_administer
from apps.users.models import MembresiaCuenta


def contract_access_filter(user, account, *, action="read"):
    if not user or not user.is_authenticated or not account or not account.activa:
        return Q(pk__in=[])
    scoped = Q(inmueble__cuenta=account)
    if action == "admin":
        return scoped if user_can_administer(user, account) else Q(pk__in=[])
    if action not in ("read", "tenant_action"):
        return Q(pk__in=[])
    if not MembresiaCuenta.objects.filter(user=user, cuenta=account, activa=True).exists():
        return Q(pk__in=[])
    return scoped & Q(inquilino_registrado__user=user, inquilino_registrado__cuenta=account)


def can_access_contract(user, account, contract, *, action="read"):
    from .models import Contrato
    if action == "read" and user_can_administer(user, account):
        action = "admin"
    return Contrato.objects.filter(contract_access_filter(user, account, action=action), pk=contract.pk).exists()
