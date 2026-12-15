# CasaRent: gestión del arriendo y reforma de inquilinato

Estado: aprobado por el usuario. Fecha de análisis: 10 de diciembre de 2026.

## Objetivo

Ayudar a administradores, propietarios e inquilinos a gestionar y documentar el ciclo completo de un arriendo en Ecuador, y preparar la aplicación para las obligaciones aplicables de la reforma. El usuario eligió gestión completa por fases e indicó que el inquilino también participará.

## Alcance y criterios

- Conservar el funcionamiento y la información de los contratos existentes; no inferir automáticamente su régimen legal ni modificar sus condiciones.
- Aplicar reglas legales únicamente a las relaciones y fechas alcanzadas por el texto vigente, incluidas sus excepciones y disposiciones transitorias, tras revisión jurídica.
- Identificar como propuestas las reglas pendientes. Antes de su vigencia se ofrecen avisos informativos, no bloqueos presentados como obligaciones vigentes.
- Documentar evidencias y acciones sin afirmar que la aplicación garantiza cumplimiento, una notificación legal válida o una firma electrónica válida.
- Ventas y autorizaciones de venta no reciben automáticamente reglas de alquiler. El alcance de inmuebles y subarriendos se confirma con el texto oficial.

## Alternativas

1. Adaptación esencial de los formularios y alertas: menor inversión, pero seguimiento limitado a lo largo del arriendo.
2. Gestión completa por fases: contratos, garantías, entrega, reparaciones y cierre con participación del inquilino. Elegida por el usuario por cubrir todo el ciclo; se entregará incrementalmente.

## Base jurídica y decisiones pendientes

El PDF proporcionado es el informe para primer debate de 21 de marzo de 2026, artículos 3, 6 a 9, páginas 50–55. La Asamblea informó que aprobó un texto posterior el 2 de diciembre de 2026: https://asambleanacional.gob.ec/es/noticia/120876-ley-de-inquilinato-fue-aprobada-con-138-votos-en-el. El comunicado menciona contratos escritos, límite de garantía de dos cánones, devolución en 15 días e inventario para inmuebles amoblados. No se ha comprobado la publicación ni obtenido aquí el articulado oficial íntegro aprobado. Es indispensable obtenerlo y contrastar la norma vigente, vigencia, excepciones, reglas transitorias, cómputo de plazos, registro, duración y jurisdicción con asesoría legal ecuatoriana antes de convertir propuestas en bloqueos o plazos definitivos.

No asumir que la mediación previa es obligatoria por aparecer en el informe de marzo: el comunicado posterior habla de promoverla. No equiparar aceptación en la aplicación con firma electrónica ni entrega de comunicación con notificación legal. Las reglas, fuentes y fecha de vigencia se versionarán y serán trazables; se conservará el contexto aplicado a cada contrato.

## Diseño funcional

### Contratos y documentos

El administrador registra partes, inmueble, destino, condiciones, fechas, canon, frecuencia, garantía, canales de comunicación y estado de la documentación. Adjunta contratos y documentos, con versiones y permisos. La aplicación señala información faltante y la fuente de las reglas; la obligatoriedad depende del régimen confirmado. El inquilino vinculado consulta sus contratos y documentos autorizados. Un contrato físico subido no implica firma electrónica y una confirmación de lectura no sustituye firma.

### Garantías y cierre

Registrar recepción, movimientos, deducciones justificadas con evidencia, devoluciones y saldo; no confundir garantía con pagos de alquiler. Mantener fecha de terminación y fecha de entrega por separado. Avisar sobre fechas de devolución según la regla aplicable confirmada, sin ejecutar pagos automáticamente. En renovación, permitir registrar traslado o liquidación de la garantía vinculada a ambos contratos, evitando duplicar saldos. La eventual comparación contra un canon mensual requiere criterio legal y reglas explícitas para periodicidades no mensuales y moneda; si faltan datos, mostrar revisión requerida.

### Entrega, recepción e inventario

Crear actas de entrega y devolución asociadas al contrato con fechas, estado del inmueble, observaciones, fotos y, cuando corresponda, bienes, cantidades y estado. Las partes pueden consultar, registrar observaciones y confirmar su participación; conservar versiones, autor y fecha. Un desacuerdo queda visible y no se transforma en aceptación. El inventario para amoblados se marcará exigible solo tras validar alcance y vigencia.

### Reparaciones y habitabilidad

El inquilino y el administrador pueden registrar incidencias con descripción, fecha y evidencia. El administrador registra responsable propuesto, seguimiento y resolución; el inquilino consulta el progreso y agrega comentarios. La asignación es una gestión documentada, no una determinación legal automática. Conservar historial y documentación pertinente.

### Terminación, comunicaciones y controversias

Registrar causa alegada, fechas, comunicaciones y documentos, sin determinar automáticamente que existe causal o desahucio válido. Permitir registrar controversias y, si las partes lo utilizan, hitos y documentos de mediación; no imponer un procedimiento no confirmado. Mostrar pendientes de entrega, garantía y documentos al cerrar, sin cerrar saldos automáticamente.

### Acceso y privacidad

Administradores autorizados gestionan datos dentro de su cuenta. Cada inquilino autenticado accede exclusivamente a sus propios contratos y a lo explícitamente compartido con él; no accede a información de otros inquilinos o cuentas. El vínculo de identidad debe verificarse antes de habilitar el portal. Los documentos y evidencias mantienen controles de acceso, registro de acciones y almacenamiento privado. Las confirmaciones registran autor, fecha, versión y contenido aceptado, sin atribuirles efectos legales no verificados.

## Orden de entrega

1. Obtener y verificar fuentes oficiales y mapear disposiciones por régimen; revisar la aplicación completa y las rutas web y API. Diseñar compatibilidad de datos y permisos.
2. Completar contratos y documentación; incorporar reglas versionadas y avisos, y el acceso correspondiente del inquilino.
3. Incorporar movimientos y liquidación de garantías, continuidad en renovación y recordatorios sujetos a reglas verificadas.
4. Incorporar actas e inventario con participación de ambas partes.
5. Incorporar incidencias, reparaciones y seguimiento.
6. Completar terminación, comunicaciones y controversias; integrar pendientes y reportes.

El orden es una propuesta técnica; cada fase se podrá entregar de forma utilizable. El plan detallará dependencias, migraciones, pruebas y criterios de aceptación después de aprobar este diseño.

## Verificación

Comprobar aislamiento entre cuentas y entre inquilinos, autorización de documentos y evidencias, integridad de garantías y renovaciones, separación de fechas, historial, reglas por tipo y régimen, y compatibilidad con contratos anteriores. Probar rutas web y API aplicables, además de migraciones y regresiones; ejecutar el conjunto completo cuando cambien modelos, permisos o infraestructura compartida, siguiendo AGENTS.md. Las reglas jurídicas activas requieren revisión del texto oficial y validación profesional previa a su activación.

## Fuera de alcance por ahora

Firma electrónica certificada, pagos o devoluciones bancarias automáticas, presentación ante notaría o entidades públicas, asesoría jurídica automatizada y declaración de cumplimiento legal. Estas capacidades requerirían una decisión y diseño específicos.
