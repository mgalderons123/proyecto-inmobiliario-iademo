# CasaRent: gestión integral del arriendo — plan de implementación

> Para quien implemente: usar la metodología `executing-plans` o `subagent-driven-development` para ejecutar y revisar cada tarea. Las casillas indican trabajo pendiente.

**Objetivo:** permitir que administradores e inquilinos documenten el ciclo del arriendo y preparar CasaRent para las reglas legales aplicables.

**Arquitectura:** extender el dominio Django existente, separando garantías, actas e incidencias en módulos enfocados. Los permisos se apoyarán en la cuenta y el vínculo verificado entre usuario e inquilino. Las reglas legales se evaluarán por versión y ámbito, manteniendo separadas las propuestas de las reglas vigentes confirmadas.

**Tecnología:** Django, Django REST Framework, PostgreSQL, templates Django y pytest existentes.

**Diseño aprobado:** [2026-12-10-casarent-inquilinato-design.md](../specs/2026-12-10-casarent-inquilinato-design.md).

## Restricciones generales

- Conservar contratos y saldos históricos; no imponerles automáticamente nuevas reglas.
- No aplicar reglas de alquiler a ventas ni autorizaciones de venta.
- Identificar el alcance y la vigencia a partir de fuentes oficiales y revisión jurídica; hasta entonces, ofrecer información sin bloquear por la reforma propuesta.
- El inquilino solo ve y modifica información autorizada de su propio contrato; los documentos y evidencias son privados.
- Las confirmaciones y comunicaciones registradas no se presentan como firma electrónica certificada ni como notificación legal válida.
- Utilizar `./scripts/verify-changed.py -- <pytest args>`; inspeccionar cambios, llamadas y pruebas antes de verificar. Ejecutar la suite completa cuando cambien modelos, permisos o infraestructura compartida y antes de integración o despliegue.
- Las fechas, importes, excepciones, ámbitos y disposiciones transitorias de una regla solo se activan tras validación jurídica del texto oficial aplicable.

## Casos críticos para revisión

1. Un inquilino autenticado intenta acceder a un contrato o documento de otro inquilino de la misma cuenta: acceso denegado (tareas 2, 3, 5 y 6).
2. Una renovación traslada una garantía ya registrada: el saldo consolidado no se duplica (tarea 4).
3. Un contrato antiguo, de venta, o con ámbito indeterminado no recibe un bloqueo de la reforma propuesta (tareas 1 y 3).
4. El inmueble se entrega después de la terminación: la fecha de entrega se conserva separada y no se inventa un vencimiento legal (tareas 4 y 7).
5. Un acta cambia después de una confirmación: la confirmación anterior permanece vinculada a la versión anterior y no confirma la nueva (tarea 5).

## Mapa de archivos previsto

- `apps/inmuebles/models.py` y `apps/inmuebles/migrations/`: contratos existentes y migraciones compatibles; incorporar nuevos modelos siguiendo los patrones existentes.
- `apps/inmuebles/services.py`: adaptar creación, renovación y terminación; delegar operaciones nuevas a módulos enfocados `services_garantias.py`, `services_actas.py` y `services_incidencias.py`.
- `apps/inmuebles/legal_rules.py`: evaluación de reglas y resultado informativo/versionado, sin reglas propuestas activadas como obligatorias.
- `apps/inmuebles/forms.py`, `views.py`, `urls.py` y `templates/inmuebles/`: gestión administrativa y portal del inquilino.
- `apps/inmuebles/serializers.py`, `views_api.py`, `urls_api.py`: adaptar o incorporar API únicamente donde exista paridad de funcionalidad y se apliquen los mismos permisos.
- `tests/test_account_isolation.py` y nuevos `tests/test_reglas_arriendo.py`, `tests/test_garantias.py`, `tests/test_actas_arriendo.py`, `tests/test_incidencias_arriendo.py`, `tests/test_cierre_arriendo.py`: cobertura por dominio y aislamiento.
- `docs/legal/`: matriz de fuentes, alcance y revisión legal; sin datos personales ni documentos privados.

Los nombres de archivos nuevos se pueden ajustar al patrón real de importación después de inspeccionar llamadas y pruebas, manteniendo las responsabilidades separadas.

## Tarea 1 — Fuentes y matriz normativa

**Entrega:** matriz verificable que separa legislación vigente, proyecto aprobado y disposiciones aún inciertas.

**Archivos:** crear `docs/legal/matriz-inquilinato.md`; consultar el PDF suministrado, fuentes oficiales y el diseño aprobado.

- [ ] Localizar el texto íntegro aprobado por la Asamblea, su trámite posterior y, si existe, su publicación y fecha de vigencia; registrar enlaces, fecha de consulta y versión.
- [ ] Comparar por artículo el PDF de primer debate con el texto posterior y la norma vigente: contratos y firma, duración, garantías, inventario, reparaciones, canon, registro, terminación, mediación, transición y ámbito.
- [ ] Para cada disposición registrar condición, sujetos, fechas, excepciones, acción de producto y evidencia; marcar como pendiente cualquier punto sin fuente primaria o interpretación jurídica.
- [ ] Solicitar revisión jurídica antes de activar cualquier validación obligatoria o plazo. La implementación de capacidades genéricas puede avanzar sin esa aprobación.
- [ ] Comprobar que ningún punto incierto se redacte como ley vigente.

## Tarea 2 — Autorización y acceso del inquilino

**Entrega:** acceso a contrato y documentos compartidos limitado al inquilino vinculado y a miembros autorizados de la cuenta.

**Archivos:** inspeccionar `apps/users/accounts.py`, `apps/inmuebles/views.py`, `views_api.py`, `serializers.py`, rutas del portal y `tests/test_account_isolation.py`; ampliar las rutas necesarias y pruebas.

- [ ] Identificar los permisos existentes, cómo se vincula el usuario al inquilino y los métodos web/API de descarga. No asumir que pertenecer a una cuenta autoriza a leer todos los contratos.
- [ ] Añadir pruebas de acceso propio, acceso a otro inquilino en la misma cuenta, acceso entre cuentas, usuario sin vínculo y descarga de documento privado; esperar denegación en los cuatro últimos casos.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_account_isolation.py -q` y comprobar que las pruebas nuevas detectan las brechas antes de corregirlas.
- [ ] Centralizar la comprobación de acceso en una función compartida por vistas web y API; distinguir lectura del inquilino, acciones del inquilino y administración.
- [ ] Repetir las pruebas; ejecutar la suite completa por tratarse de permisos compartidos.

## Tarea 3 — Datos del contrato y reglas trazables

**Entrega:** información contractual ampliada, documentos versionados y avisos jurídicos correctamente identificados.

**Archivos:** `models.py`, migración, `forms.py`, `services.py`, `legal_rules.py`, vistas, portal, API existente y `tests/test_reglas_arriendo.py`.

- [ ] Añadir pruebas de contrato histórico, venta, fecha y ámbito desconocidos, frecuencia no mensual y regla propuesta: ninguno activa bloqueos legales propuestos; los avisos identifican su fuente y estado.
- [ ] Incorporar destino, canales y estado documental sin alterar datos existentes; conservar documentos y versiones con sus permisos.
- [ ] Definir el resultado de evaluación con estado `vigente`, `propuesta` o `revision_requerida`, fuente, versión y razones. No deducir un canon mensual a partir de pagos diarios, semanales o moneda distinta sin criterio jurídico aprobado.
- [ ] Presentar información faltante al administrador y documentos autorizados al inquilino. Mantener la distinción entre lectura y firma.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_reglas_arriendo.py tests/test_inmuebles.py tests/test_account_isolation.py -q`; después ejecutar la suite completa por la migración de modelos.

## Tarea 4 — Garantías, devolución y renovación

**Entrega:** historial íntegro de una garantía, sus deducciones, devolución y traslado entre renovaciones.

**Archivos:** `models.py`, migración, `services_garantias.py`, `services.py`, vistas, formularios, plantillas y `tests/test_garantias.py`.

- [ ] Probar recepción, deducción con motivo y evidencia, devolución parcial y total, saldo negativo rechazado, registro duplicado y acceso indebido. Probar renovación con saldo trasladado una sola vez y contrato histórico con garantía sin movimientos.
- [ ] Crear movimientos auditables vinculados al contrato y calcular el saldo a partir de ellos; conservar el campo histórico sin interpretarlo automáticamente como dinero recibido.
- [ ] En renovación permitir traslado explícito y atómico o liquidación; impedir que un mismo saldo se cuente dos veces. No hacer pagos bancarios.
- [ ] Guardar fecha efectiva de entrega independientemente de la terminación; mostrar recordatorio solo si la regla y el método de cómputo han sido confirmados. En otro caso mostrar revisión requerida.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_garantias.py tests/test_inmuebles.py tests/test_account_isolation.py -q`; después ejecutar la suite completa.

## Tarea 5 — Actas e inventario

**Entrega:** actas de entrega y devolución con evidencia, versiones y participación de ambas partes.

**Archivos:** `models.py`, migración, `services_actas.py`, formularios, vistas administrativas y de portal, plantillas y `tests/test_actas_arriendo.py`.

- [ ] Probar actas de entrada y salida, inventario vacío y amoblado, fotografías privadas, observación del inquilino, desacuerdo y confirmación por versión; probar la denegación entre inquilinos.
- [ ] Guardar fecha, estado y observaciones, bienes con cantidad y estado, evidencias y versiones inmutables. Registrar actor, fecha y versión al confirmar; una modificación genera nueva versión sin trasladar confirmaciones.
- [ ] Permitir al administrador preparar el acta y al inquilino consultarla, comentar y confirmar su participación. Mostrar expresamente que la confirmación no es firma certificada.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_actas_arriendo.py tests/test_account_isolation.py -q`; después ejecutar la suite completa.

## Tarea 6 — Incidencias y reparaciones

**Entrega:** seguimiento compartido de incidencias con evidencias e historial.

**Archivos:** `models.py`, migración, `services_incidencias.py`, formularios, vistas, plantillas y `tests/test_incidencias_arriendo.py`.

- [ ] Probar creación por inquilino y administrador, comentarios, cambios de estado, adjuntos privados y rechazo de acceso cruzado.
- [ ] Registrar descripción, fechas, responsable propuesto, estado y eventos; conservar historial y permitir que el inquilino consulte y comente sus propias incidencias.
- [ ] Mostrar que el responsable registrado es una propuesta administrativa y no una decisión legal automática.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_incidencias_arriendo.py tests/test_account_isolation.py -q`; después ejecutar la suite completa.

## Tarea 7 — Terminación, comunicaciones y controversias

**Entrega:** cierre documentado que muestra pendientes sin resolverlos automáticamente.

**Archivos:** `models.py`, migración, `services.py`, vistas de contrato y portal, plantillas y `tests/test_cierre_arriendo.py`.

- [ ] Probar terminación y entrega en fechas diferentes, causa alegada, comunicación registrada sin atribuirle efecto legal, saldo de garantía pendiente y controversia con o sin mediación.
- [ ] Guardar causa alegada, fecha, comunicaciones, evidencias e hitos de controversia. No exigir mediación previa ni determinar automáticamente validez del desahucio.
- [ ] Mostrar al administrador y al inquilino sus pendientes autorizados: acta, entrega, garantía y documentos; no liquidar automáticamente ni ocultar desacuerdos.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_cierre_arriendo.py tests/test_garantias.py tests/test_actas_arriendo.py -q`; después ejecutar la suite completa.

## Tarea 8 — Integración y entrega

**Entrega:** flujo de extremo a extremo verificable y preparación para despliegue.

- [ ] Añadir a `tests/test_flujo_completo.py` un recorrido con administrador e inquilino: contrato, garantía, acta, incidencia, entrega y devolución; verificar aislamiento y que el flujo antiguo siga funcionando.
- [ ] Inspeccionar migraciones, llamadas, permisos, documentos privados y cambios web/API; confirmar que no se guardaron credenciales ni respuestas autenticadas en cachés.
- [ ] Ejecutar `./scripts/verify-changed.py -- tests/test_flujo_completo.py tests/test_account_isolation.py -q` y luego `./scripts/verify-changed.py -- -q`.
- [ ] Antes de activar reglas legales o desplegar, revisar texto oficial, fecha de vigencia, criterio jurídico, compatibilidad de datos y resultado de la suite completa. Comparar la landing de desarrollo y QA con `./scripts/compare-envs.py` si se va a integrar o desplegar.

## Dependencias y entregas

La tarea 1 puede avanzar en paralelo a la 2. La tarea 3 depende de 2; la 4 depende de 3; las tareas 5 y 6 dependen de 2 y 3; la 7 depende de 4 y 5; la 8 integra todas. Cada tarea funcional se revisa y verifica antes de iniciar su dependiente. Las decisiones jurídicas pendientes bloquean la activación de reglas específicas, no el desarrollo de registros y flujos genéricos.
