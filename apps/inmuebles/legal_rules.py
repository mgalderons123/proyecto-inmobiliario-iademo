"""Informational legal context; no unreviewed rule determines compliance."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class AvisoLegal:
    estado: str
    fuente: str
    version: str
    razones: tuple[str, ...]
    bloquea: bool = False


FUENTE = 'https://asambleanacional.gob.ec/es/noticia/120876-ley-de-inquilinato-fue-aprobada-con-138-votos-en-el'


def evaluar_contrato(contrato):
    if contrato.tipo != 'alquiler':
        return []
    return [AvisoLegal(
        estado='propuesta', fuente=FUENTE, version='comunicado-asamblea-2026-12-02',
        razones=('Se informa sobre un texto aprobado cuyo contenido oficial y vigencia aún requieren verificación.',)
    ), AvisoLegal(
        estado='revision_requerida', fuente=FUENTE, version='comunicado-asamblea-2026-12-02',
        razones=('El comunicado informa de un texto aprobado; su vigencia, alcance, disposiciones transitorias y texto oficial requieren revisión jurídica.',
                 'No se calculan límites ni se infiere un canon mensual a partir de la frecuencia o moneda.')
    )]


def datos_faltantes(contrato):
    return [etiqueta for campo, etiqueta in (
        ('destino', 'Destino'), ('canales_comunicacion', 'Canales de comunicación'),
        ('estado_documental', 'Estado documental'),
    ) if not getattr(contrato, campo, None)]


def avisos_serializados(contrato):
    return [asdict(aviso) for aviso in evaluar_contrato(contrato)]
