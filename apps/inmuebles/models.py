from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction

from apps.core.currencies import CURRENCY_CHOICES
from apps.core.storage import PrivateMediaStorage

from .fields import EncryptedField, normalizar_nombre


class Inquilino(models.Model):
    cuenta = models.ForeignKey(
        "users.Cuenta", on_delete=models.PROTECT, related_name="inquilinos"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfiles_inquilino",
    )
    nombre = EncryptedField()
    nombre_busqueda = models.CharField(max_length=200, db_index=True, blank=True, default="")
    email = EncryptedField(blank=True, default="")
    telefono = EncryptedField(blank=True, default="")
    documento = EncryptedField(verbose_name="Documento (DNI/RUC/Cédula)", blank=True, default="")
    direccion = EncryptedField(blank=True, default="")
    notas = models.TextField(blank=True, default="")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="inquilinos")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre_busqueda"]
        constraints = [
            models.UniqueConstraint(
                fields=["cuenta", "user"],
                condition=models.Q(user__isnull=False),
                name="unique_tenant_user_per_account",
            )
        ]

    @transaction.atomic
    def save(self, *args, **kwargs):
        from apps.users.models import Cuenta
        if self.cuenta_id:
            Cuenta.objects.select_for_update().get(pk=self.cuenta_id)
        update_fields = kwargs.get("update_fields")
        previous_user = None
        changed = False
        if self.pk and (update_fields is None or "user" in update_fields or "user_id" in update_fields):
            previous_user = type(self).objects.select_for_update().filter(pk=self.pk).values_list("user_id", flat=True).first()
            changed = previous_user != self.user_id
        if not self.cuenta_id and self.creado_por_id:
            from apps.users.accounts import ensure_account_for_user

            self.cuenta = ensure_account_for_user(self.creado_por)
        self.nombre_busqueda = normalizar_nombre(self.nombre)
        super().save(*args, **kwargs)
        if changed:
            Contrato.objects.filter(inquilino_registrado_id=self.pk).update(generacion_identidad=models.F('generacion_identidad') + 1)
            _revocar_documentos(DocumentoContrato.objects.filter(compartido_con_perfil_id=self.pk), actor=getattr(self, "_audit_actor", None))
            VersionActa.objects.filter(destinatario_perfil_id=self.pk, acceso_activo=True).update(acceso_activo=False)
            IncidenciaArriendo.objects.filter(destinatario_perfil_id=self.pk, acceso_activo=True).update(acceso_activo=False)
        if self.user_id and self.cuenta_id:
            from apps.users.models import MembresiaCuenta

            MembresiaCuenta.objects.get_or_create(
                cuenta_id=self.cuenta_id,
                user_id=self.user_id,
                defaults={"rol": MembresiaCuenta.Roles.INQUILINO, "activa": True},
            )

    def __str__(self):
        return self.nombre


class Propietario(models.Model):
    cuenta = models.ForeignKey(
        "users.Cuenta", on_delete=models.PROTECT, related_name="propietarios"
    )
    nombre = EncryptedField()
    nombre_busqueda = models.CharField(max_length=200, db_index=True, blank=True, default="")
    email = EncryptedField(blank=True, default="")
    telefono = EncryptedField(blank=True, default="")
    documento = EncryptedField(verbose_name="Documento (DNI/RUC/Cédula)", blank=True, default="")
    direccion = EncryptedField(blank=True, default="")
    notas = models.TextField(blank=True, default="")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="propietarios")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre_busqueda"]

    def save(self, *args, **kwargs):
        if not self.cuenta_id and self.creado_por_id:
            from apps.users.accounts import ensure_account_for_user

            self.cuenta = ensure_account_for_user(self.creado_por)
        self.nombre_busqueda = normalizar_nombre(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Inmueble(models.Model):
    cuenta = models.ForeignKey(
        "users.Cuenta", on_delete=models.PROTECT, related_name="inmuebles"
    )

    class Tipo(models.TextChoices):
        CASA = "casa", "Casa"
        DEPARTAMENTO = "dpto", "Departamento"
        TERRENO = "terreno", "Terreno"
        LOCAL = "local", "Local"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        DISPONIBLE = "disponible", "Disponible"
        NO_DISPONIBLE = "no_disponible", "No disponible"
        ALQUILADO = "alquilado", "Alquilado"
        VENDIDO = "vendido", "Vendido"
        RESERVADO = "reservado", "Reservado"

    class TipoAlquiler(models.TextChoices):
        COMPLETA = "completa", "Completa"
        POR_HABITACIONES = "por_habitaciones", "Por habitaciones"
        POR_LOCAL = "por_local", "Por Local"

    titulo = models.CharField(max_length=200)
    direccion = models.TextField()
    descripcion = models.TextField(blank=True, default="")
    precio = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    moneda = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="USD")
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.OTRO)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.DISPONIBLE)
    propietario = models.ForeignKey(Propietario, on_delete=models.SET_NULL, null=True, blank=True, related_name="inmuebles")
    superficie = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    habitaciones = models.PositiveIntegerField(null=True, blank=True)
    banos = models.PositiveIntegerField(null=True, blank=True)
    tipo_alquiler = models.CharField(
        max_length=20, choices=TipoAlquiler.choices, default=TipoAlquiler.COMPLETA,
        verbose_name="Tipo de alquiler",
    )
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    direccion_normalizada = models.TextField(blank=True, default="")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="inmuebles")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.cuenta_id and self.creado_por_id:
            from apps.users.accounts import ensure_account_for_user

            self.cuenta = ensure_account_for_user(self.creado_por)
        if self.propietario_id and self.cuenta_id != self.propietario.cuenta_id:
            raise ValueError("El propietario y el inmueble deben pertenecer a la misma cuenta.")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titulo


class FotoInmueble(models.Model):
    inmueble = models.ForeignKey(Inmueble, on_delete=models.CASCADE, related_name="fotos")
    imagen = models.ImageField(upload_to="inmuebles/%Y/%m/")
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["orden"]

    def __str__(self):
        return f"Foto {self.orden} de {self.inmueble.titulo}"


class Contrato(models.Model):
    class Tipo(models.TextChoices):
        ALQUILER = "alquiler", "Alquiler"
        VENTA = "venta", "Venta"
        AUTORIZACION_VENTA = "autorizacion_venta", "Autorización de Venta"

    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        FINALIZADO = "finalizado", "Finalizado"
        RESCINDIDO = "rescindido", "Rescindido"

    class FrecuenciaPago(models.TextChoices):
        DIARIO = "diario", "Diario"
        SEMANAL = "semanal", "Semanal"
        MENSUAL = "mensual", "Mensual"
        TRIMESTRAL = "trimestral", "Trimestral"
        SEMESTRAL = "semestral", "Semestral"
        ANUAL = "anual", "Anual"

    inmueble = models.ForeignKey(Inmueble, on_delete=models.CASCADE, related_name="contratos")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.ACTIVO)
    inquilino = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="contratos")
    inquilino_registrado = models.ForeignKey(Inquilino, on_delete=models.SET_NULL, null=True, blank=True, related_name="contratos")
    generacion_identidad = models.PositiveBigIntegerField(default=0, editable=False)
    inquilino_nombre = EncryptedField(blank=True, default="")
    inquilino_email = EncryptedField(blank=True, default="")
    inquilino_telefono = EncryptedField(blank=True, default="")
    frecuencia_pago = models.CharField(max_length=15, choices=FrecuenciaPago.choices, default=FrecuenciaPago.MENSUAL)
    duracion_anos = models.PositiveIntegerField(null=True, blank=True)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    moneda = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="USD")
    comision = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    garantia = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    destino = models.CharField(max_length=200, blank=True, default="")
    canales_comunicacion = models.TextField(blank=True, default="")
    estado_documental = models.CharField(max_length=20, choices=[("", "Sin registrar"), ("pendiente", "Pendiente"), ("en_revision", "En revisión"), ("completo", "Completo")], blank=True, default="")
    fecha_finalizacion = models.DateField(null=True, blank=True)
    renovado_por = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="renovacion_de", editable=False)
    continuidad_desconocida = models.BooleanField(default=False, editable=False)
    fecha_entrega = models.DateField(null=True, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="contratos_creados")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @transaction.atomic
    def save(self, *args, **kwargs):
        from apps.users.models import Cuenta
        Cuenta.objects.select_for_update().get(pk=self.inmueble.cuenta_id)
        update_fields = kwargs.get("update_fields")
        changed = False
        previous = type(self).objects.select_for_update().filter(pk=self.pk).values("inquilino_registrado_id", "generacion_identidad", "renovado_por_id", "continuidad_desconocida", "estado", "fecha_finalizacion").first() if self.pk else None
        if previous:
            if not getattr(self, "_actualizar_continuidad", False):
                self.renovado_por_id = previous["renovado_por_id"]
                self.continuidad_desconocida = previous["continuidad_desconocida"]
                if previous["renovado_por_id"]:
                    self.estado = previous["estado"]
                    self.fecha_finalizacion = previous["fecha_finalizacion"]
            if update_fields is None or "inquilino_registrado" in update_fields or "inquilino_registrado_id" in update_fields:
                changed = previous["inquilino_registrado_id"] != self.inquilino_registrado_id
                self.generacion_identidad = previous["generacion_identidad"] + int(changed)
                if changed and update_fields is not None:
                    kwargs["update_fields"] = set(update_fields) | {"generacion_identidad"}
        super().save(*args, **kwargs)
        if changed:
            _revocar_documentos(DocumentoContrato.objects.filter(contrato_id=self.pk), actor=getattr(self, "_audit_actor", None))
            VersionActa.objects.filter(acta__contrato_id=self.pk, acceso_activo=True).update(acceso_activo=False)
            IncidenciaArriendo.objects.filter(contrato_id=self.pk, acceso_activo=True).update(acceso_activo=False)

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.inmueble.titulo}"


class DocumentoContrato(models.Model):
    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE, related_name="documentos")
    archivo = models.BinaryField(editable=True)
    version_anterior = models.OneToOneField("self", null=True, blank=True, on_delete=models.RESTRICT, related_name="version_siguiente")
    numero_version = models.PositiveIntegerField(default=1)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="documentos_contrato_subidos")
    compartido_inquilino = models.BooleanField(default=False)
    compartido_con_perfil = models.ForeignKey("Inquilino", null=True, blank=True, on_delete=models.SET_NULL, related_name="documentos_compartidos")
    compartido_con_usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="documentos_compartidos")
    nombre = models.CharField(max_length=200, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_subida"]

    def __str__(self):
        return self.nombre or f"Documento {self.pk}"


class EventoDocumentoContrato(models.Model):
    class Accion(models.TextChoices):
        COMPARTIR = "compartir", "Compartir"
        REVOCAR = "revocar", "Revocar"
        DESCARGAR = "descargar", "Descargar"

    documento = models.ForeignKey(DocumentoContrato, null=True, on_delete=models.SET_NULL, related_name="eventos")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="eventos_documentos")
    destinatario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="eventos_documentos_recibidos")
    perfil = models.ForeignKey(Inquilino, null=True, on_delete=models.SET_NULL, related_name="eventos_documentos")
    accion = models.CharField(max_length=12, choices=Accion.choices)
    fecha = models.DateTimeField(auto_now_add=True)


def _revocar_documentos(queryset, *, actor=None):
    docs = list(queryset.select_for_update().filter(compartido_inquilino=True))
    EventoDocumentoContrato.objects.bulk_create([
        EventoDocumentoContrato(documento=doc, actor=actor, destinatario_id=doc.compartido_con_usuario_id, perfil_id=doc.compartido_con_perfil_id, accion=EventoDocumentoContrato.Accion.REVOCAR)
        for doc in docs
    ])
    if docs:
        DocumentoContrato.objects.filter(pk__in=[doc.pk for doc in docs]).update(
            compartido_inquilino=False, compartido_con_perfil=None, compartido_con_usuario=None
        )


class Cuota(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        VENCIDO = "vencido", "Vencido"
        PAGADO = "pagado", "Pagado"
        PARCIAL = "parcial", "Parcial"

    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE, related_name="cuotas")
    numero = models.PositiveIntegerField()
    descripcion = models.CharField(max_length=200, blank=True, default="")
    fecha_vencimiento = models.DateField()
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    monto_multa = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_pago = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha_vencimiento", "numero"]
        unique_together = [("contrato", "numero")]

    @property
    def total(self):
        return self.monto + self.monto_multa

    @property
    def moneda(self):
        return self.contrato.moneda

    def __str__(self):
        return f"{self.descripcion or 'Cuota ' + str(self.numero)} - {self.contrato.inmueble.titulo}"


class Pago(models.Model):
    class Metodo(models.TextChoices):
        EFECTIVO = "efectivo", "Efectivo"
        TRANSFERENCIA = "transferencia", "Transferencia"
        CHEQUE = "cheque", "Cheque"
        DEPOSITO = "deposito", "Depósito"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADO = "aprobado", "Aprobado"
        RECHAZADO = "rechazado", "Rechazado"

    cuota = models.ForeignKey(Cuota, on_delete=models.CASCADE, related_name="pagos")
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    fecha_pago = models.DateField()
    metodo_pago = models.CharField(max_length=20, choices=Metodo.choices, default=Metodo.EFECTIVO)
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.PENDIENTE)
    archivo_comprobante = models.FileField(
        upload_to="comprobantes/%Y/%m/", storage=PrivateMediaStorage(), blank=True
    )
    comprobante = models.CharField(max_length=100, blank=True, default="")
    motivo_rechazo = models.TextField(blank=True, default="")
    observaciones = models.TextField(blank=True, default="")
    fecha_aprobacion = models.DateField(null=True, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="pagos")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_pago", "-created_at"]

    def __str__(self):
        return f"Pago {self.moneda} {self.monto} - {self.cuota} ({self.get_estado_display()})"

    @property
    def moneda(self):
        return self.cuota.contrato.moneda


class Recibo(models.Model):
    pago = models.OneToOneField(Pago, on_delete=models.CASCADE, related_name="recibo")
    codigo = models.CharField(max_length=20, unique=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en"]

    def __str__(self):
        return f"Recibo {self.codigo}"


class MovimientoGarantia(models.Model):
    class Tipo(models.TextChoices):
        RECEPCION = 'recepcion', 'Recepción'
        DEDUCCION = 'deduccion', 'Deducción'
        DEVOLUCION = 'devolucion', 'Devolución'
        TRASLADO_SALIDA = 'traslado_salida', 'Traslado de salida'
        TRASLADO_ENTRADA = 'traslado_entrada', 'Traslado de entrada'

    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='movimientos_garantia')
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    referencia = models.CharField(max_length=100, null=True, blank=True)
    contrato_renovado = models.ForeignKey(Contrato, null=True, blank=True, on_delete=models.PROTECT, related_name="movimientos_renovacion_garantia")
    motivo = models.TextField(blank=True)
    evidencia = models.BinaryField(null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='movimientos_garantia')
    creado = models.DateTimeField(auto_now_add=True)
    fecha_recepcion_historica = models.DateField(null=True, blank=True)
    pendiente_revision = models.BooleanField(default=False, editable=False)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="recepciones_historicas_revisadas", editable=False)
    revisado_en = models.DateTimeField(null=True, blank=True, editable=False)
    traslado = models.OneToOneField('self', null=True, blank=True, on_delete=models.PROTECT, related_name='contrapartida')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['contrato', 'referencia'], name='garantia_referencia_unica')]
        ordering = ['creado', 'pk']


class ActaArriendo(models.Model):
    class Tipo(models.TextChoices):
        ENTREGA = 'entrega', 'Entrega'
        DEVOLUCION = 'devolucion', 'Devolución'

    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='actas')
    tipo = models.CharField(max_length=12, choices=Tipo.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['contrato', 'tipo'], name='acta_tipo_unico')]


class VersionActa(models.Model):
    acta = models.ForeignKey(ActaArriendo, on_delete=models.PROTECT, related_name='versiones')
    numero = models.PositiveIntegerField()
    destinatario_perfil = models.ForeignKey(Inquilino, null=True, on_delete=models.SET_NULL, related_name='versiones_acta_recibidas')
    destinatario_usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='versiones_acta_recibidas')
    acceso_activo = models.BooleanField(default=False)
    fecha = models.DateField()
    estado_inmueble = models.TextField()
    observaciones = models.TextField(blank=True)
    bienes = models.JSONField(default=list)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='versiones_acta')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-numero']
        constraints = [models.UniqueConstraint(fields=['acta', 'numero'], name='acta_version_unica')]

    def save(self, *args, **kwargs):
        if self.pk and not self._state.adding:
            raise ValueError('Las versiones de acta son inmutables.')
        super().save(*args, **kwargs)


class ParticipacionActa(models.Model):
    version = models.ForeignKey(VersionActa, on_delete=models.PROTECT, related_name='participaciones')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='participaciones_acta')
    rol = models.CharField(max_length=20, choices=[('administrador', 'Administrador'), ('inquilino', 'Inquilino')])
    observacion = models.TextField(blank=True)
    desacuerdo = models.BooleanField(default=False)
    confirma = models.BooleanField(default=False)
    creado = models.DateTimeField(auto_now_add=True)


class EvidenciaActa(models.Model):
    version = models.ForeignKey(VersionActa, on_delete=models.PROTECT, related_name='evidencias')
    archivo = models.BinaryField(null=True, blank=True)
    original = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='copias')
    content_type = models.CharField(max_length=100)

    def save(self, *args, **kwargs):
        if self.pk and not self._state.adding:
            raise ValueError('Las evidencias son inmutables.')
        super().save(*args, **kwargs)


class IncidenciaArriendo(models.Model):
    class Estado(models.TextChoices):
        ABIERTA = 'abierta', 'Abierta'
        EN_PROCESO = 'en_proceso', 'En proceso'
        RESUELTA = 'resuelta', 'Resuelta'
        CERRADA = 'cerrada', 'Cerrada'

    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='incidencias')
    destinatario_perfil = models.ForeignKey(Inquilino, null=True, on_delete=models.SET_NULL, related_name='incidencias_recibidas')
    destinatario_usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='incidencias_recibidas')
    acceso_activo = models.BooleanField(default=False)
    descripcion = models.TextField()
    fecha_incidencia = models.DateField()
    responsable_propuesto = models.CharField(max_length=200, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ABIERTA)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='incidencias_creadas')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creado', '-pk']


class HistorialIncidenciaQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError('El historial de incidencias es inmutable.')

    def delete(self):
        raise ValueError('El historial de incidencias es inmutable.')


class EventoIncidencia(models.Model):
    objects = HistorialIncidenciaQuerySet.as_manager()

    incidencia = models.ForeignKey(IncidenciaArriendo, on_delete=models.PROTECT, related_name='eventos')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='eventos_incidencia')
    tipo = models.CharField(max_length=20, choices=[('creacion', 'Creación'), ('comentario', 'Comentario'), ('estado', 'Cambio de estado'), ('responsable', 'Responsable propuesto')])
    detalle = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['creado', 'pk']

    def save(self, *args, **kwargs):
        if self.pk and not self._state.adding:
            raise ValueError('Los eventos son inmutables.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Los eventos son inmutables.')


class EvidenciaIncidencia(models.Model):
    objects = HistorialIncidenciaQuerySet.as_manager()

    evento = models.ForeignKey(EventoIncidencia, on_delete=models.PROTECT, related_name='evidencias')
    archivo = models.BinaryField()
    content_type = models.CharField(max_length=100)
    nombre = models.CharField(max_length=200)

    def save(self, *args, **kwargs):
        if self.pk and not self._state.adding:
            raise ValueError('Las evidencias son inmutables.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Las evidencias son inmutables.')


class EventoCierre(models.Model):
    """Registro informativo de cierre, dirigido a la identidad vigente al crearlo."""
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='eventos_cierre')
    tipo = models.CharField(max_length=20, choices=[('causa', 'Causa alegada'), ('comunicacion', 'Comunicación'), ('controversia', 'Controversia'), ('mediacion', 'Hito de mediación')])
    fecha = models.DateField()
    detalle = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='eventos_cierre')
    destinatario_perfil = models.ForeignKey(Inquilino, null=True, on_delete=models.SET_NULL, related_name='eventos_cierre_recibidos')
    destinatario_usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='eventos_cierre_recibidos')
    generacion_identidad = models.PositiveBigIntegerField()
    compartido = models.BooleanField(default=False)
    evidencia = models.BinaryField(null=True, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['fecha', 'pk']


class ResumenCierreCompartido(models.Model):
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='resumenes_compartidos')
    destinatario_perfil = models.ForeignKey(Inquilino, on_delete=models.PROTECT)
    destinatario_usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='resumenes_cierre_recibidos')
    generacion_identidad = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='resumenes_cierre_compartidos')
    activo = models.BooleanField(default=True)
    fecha_fin = models.DateField(null=True, blank=True)
    fecha_finalizacion = models.DateField(null=True, blank=True)
    fecha_entrega = models.DateField(null=True, blank=True)
    estado_documental = models.CharField(max_length=20, blank=True)
    saldo = models.DecimalField(max_digits=12, decimal_places=2)
    movimientos = models.BooleanField(default=False)
    garantia_pendiente = models.BooleanField(default=False)
    moneda = models.CharField(max_length=3)
    creado = models.DateTimeField(auto_now_add=True)

    def get_estado_documental_display(self):
        return dict(Contrato._meta.get_field('estado_documental').choices).get(self.estado_documental, '')
