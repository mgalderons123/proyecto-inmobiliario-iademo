from django.contrib import admin

from .models import Contrato, Cuota, DocumentoContrato, FotoInmueble, Inmueble, Inquilino, Pago, Propietario


class FotoInmuebleInline(admin.TabularInline):
    model = FotoInmueble
    extra = 1


@admin.register(Inquilino)
class InquilinoAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        obj._audit_actor = request.user
        super().save_model(request, obj, form, change)

    list_display = ["nombre", "documento", "email", "telefono", "creado_por"]
    search_fields = ["nombre", "documento", "email"]


@admin.register(Propietario)
class PropietarioAdmin(admin.ModelAdmin):
    list_display = ["nombre", "documento", "email", "telefono", "creado_por"]
    search_fields = ["nombre", "documento", "email"]


@admin.register(Inmueble)
class InmuebleAdmin(admin.ModelAdmin):
    list_display = ["titulo", "tipo", "estado", "propietario", "precio", "creado_por", "created_at"]
    list_filter = ["tipo", "estado", "creado_por"]
    search_fields = ["titulo", "direccion"]
    inlines = [FotoInmuebleInline]


class DocumentoContratoInline(admin.TabularInline):
    model = DocumentoContrato
    extra = 0
    readonly_fields = ["archivo", "nombre", "version_anterior", "numero_version", "subido_por", "content_type", "size", "fecha_subida", "compartido_inquilino", "compartido_con_perfil", "compartido_con_usuario"]

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        obj._audit_actor = request.user
        super().save_model(request, obj, form, change)

    list_display = ["inmueble", "tipo", "estado", "inquilino_nombre", "fecha_inicio", "monto"]
    list_filter = ["tipo", "estado"]
    search_fields = ["inmueble__titulo", "inquilino_nombre"]
    inlines = [DocumentoContratoInline]


@admin.register(DocumentoContrato)
class DocumentoContratoAdmin(admin.ModelAdmin):
    readonly_fields = ["contrato", "archivo", "nombre", "content_type", "size", "version_anterior", "numero_version", "subido_por", "compartido_inquilino", "compartido_con_perfil", "compartido_con_usuario"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ["contrato", "nombre", "fecha_subida"]
    list_filter = ["contrato__tipo"]
    search_fields = ["nombre", "contrato__inmueble__titulo"]


@admin.register(Cuota)
class CuotaAdmin(admin.ModelAdmin):
    list_display = ["descripcion", "contrato", "fecha_vencimiento", "monto", "monto_multa", "estado", "fecha_pago"]
    list_filter = ["estado", "contrato__tipo"]
    search_fields = ["descripcion", "contrato__inmueble__titulo"]
    readonly_fields = ["total"]


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ["cuota", "monto", "fecha_pago", "metodo_pago", "creado_por", "created_at"]
    list_filter = ["metodo_pago", "fecha_pago"]
    search_fields = ["cuota__descripcion", "comprobante"]
