# VFX Explorer 0.61.6-fast-beta — revisión puntual de ChatGPT

Te adjunto el source de **0.61.6-fast-beta**, construido sobre tu ZIP **0.61.5-fast-beta**, commit base `b9d85f3d55634325803277295f67455878bfe74f`. No está basado en 0.62.6 ni es un commit de GitHub todavía. La propuesta es integrarlo en `beta-0.61-fast` y mantener `main` en 0.61.3 hasta validar el EXE.

## Objetivo

Conservar la fluidez de la 0.61.3 y la mejora de scroll de tu 0.61.5. No volver a la arquitectura de 0.62.x: una sola etapa de carga por thumbnail, cuatro hilos por defecto, prioridad para la pantalla más reciente y sin SQLite para directorios. La corrección es deliberadamente pequeña. Debe funcionar con almacenamiento local, NAS y configuraciones mixtas, sin letras hardcodeadas.

Según tus benchmarks anteriores (Linux, NAS simulado con 40 ms de latencia), 0.61.5 llenaba la pantalla tras un scroll rápido en 0,5 s contra 4,3–4,7 s de 0.61.3 y 5,1 s de 0.62.6, con throughput de 45–47 thumbnails/s. Esos datos son de 0.61.5: no medí todavía 0.61.6 y no afirmo que esos tiempos se repitan en Windows.

## Cambios implementados

### 1. Race de generación en la cola de thumbnails (`imaging.py`)

En 0.61.5, `_PullThumbTask` guardaba su `epoch`, pero `_take_thumb(pool)` no lo comprobaba. Si Qt ya había despachado un runnable antiguo cuando se ejecutaba `cancel_pending()`, ese runnable podía arrancar después del cambio de carpeta, extraer un pedido nuevo y emitir el resultado con su epoch antiguo. `_done()` descartaba el resultado, dejando la miniatura nueva como pendiente sin tarea.

- `_PullThumbTask.run()` pasa `self.epoch` a `_take_thumb(pool, epoch)`.
- `_take_thumb()` comprueba la generación **dentro de `_want_lock`**, antes de tocar el heap o consumir el pedido.
- `cancel_pending()` incrementa `_epoch` y limpia `_want` y `_heaps` bajo ese mismo lock.
- `_want_thumb()` captura el epoch al encolar, bajo el lock, y lo pasa al nuevo runnable.
- Se mantiene el rechazo de resultados antiguos en `_done()`.

No se modifica el algoritmo de prioridades por pasada de pintado (40 ms), la cantidad de hilos, el formato de caché, ni se agrega una cola extra. Un trabajo que ya empezó puede terminar; no se destruyen hilos activos. No es una confirmación de que el crash nativo anterior se deba a este bug.

### 2. Precarga de decodificadores solo cuando corresponde (`mainwindow.py`, `storage.py`)

La 0.61.5 precalentaba un proceso por raíz lógica de red al arrancar, también para SMB local como T:. Ahora `_prewarm_network_decoders()` copia las rutas de configuración y pestañas desde el hilo principal, pero realiza `net_root()`, deduplicación y clasificación en el worker de precarga. Nuevo helper `storage.should_prewarm(root)`:

- Unidad física local: no hay precarga de proceso.
- UNC o mapeo SMB cuyo servidor coincide con un nombre local conocido por `local_names()`: no precarga.
- Raíz remota reconocida: mantiene la precarga a los 2,5 s del arranque.
- Mapeo desconocido, no disponible o no resoluble: no inicia un proceso anticipadamente; la primera lectura real decide.

Usa la información de mapeo actual (`_mapped_unc`), sin abrir archivos ni resolver shares para decidir la precarga. No se añade ninguna consulta por thumbnail. La detección puede consultar APIs de Windows en el worker; no prometo que esas APIs nunca contacten a un servidor. Se mantiene íntegra la comprobación de equivalencia física, permisos y fallback a aislamiento de `native_read_path()` en las lecturas reales. No cambia las rutas de tags ni de colecciones. Los alias locales que no estén en `local_names()` pueden seguir clasificándose como remotos; no se agrega DNS para resolverlos.

Mi caso: T: → `\\darthmaul\w\VFX_WANKA_T` → `W:\VFX_WANKA_T` debería omitir la precarga si el nombre se reconoce como local. E: es VFX Library en NAS 10 GbE y conserva la precarga cuando el mapeo está disponible. Verificar ambos en Windows. La precarga sigue siendo secuencial por raíces, como antes.

### 3. Reintentos obsoletos del árbol (`library_ui.py`)

En 0.61.5, una lectura exitosa limpiaba `_retries` pero no invalidaba necesariamente el `QTimer.singleShot` pendiente. Podía volver a consultar una carpeta ya recuperada. También podían programarse varios timers para la misma carpeta.

- `_retry_tickets` contiene un token único por ruta normalizada y timer vigente.
- `_retry_later()` no duplica un timer vigente. Mantiene backoff 2, 4, 8, 16, 30, 30, 30, 30 s (máximo ocho reintentos automáticos por ciclo).
- `_retry(path, ticket)` verifica la identidad antes de consultar el árbol o solicitar el listado. Un callback antiguo no consume un ciclo nuevo de la misma ruta.
- Una respuesta exitosa invalida el token y contador y marca el nodo como leído (`Qt.UserRole + 1`), evitando un escaneo redundante cuando `sync()` o `expand()` se ejecutan después de la recuperación.
- `reload()` invalida los timers anteriores. Si la ruta ya no existe en el árbol o dejó de cumplir el criterio anterior de expansión/placeholder, se limpia el estado pendiente. Al agotar intentos se retira el placeholder y se deja la opción de reabrir.

Los timers invalidados pueden llegar a dispararse como callbacks no-op; no vuelven a tocar el NAS. No se cancela una lectura de disco que ya está en curso. Se conserva la política de reintentar una carpeta expandida o con placeholder de carga. No se añadió polling periódico.

## Pruebas ejecutadas por ChatGPT en Linux

| Suite | Resultado |
|---|---|
| `python tests/test_fast_storage.py` | 17/17 OK |
| `python tests/test_media_process.py` | 1/1 OK |
| `python tests/test_media_transport.py` | 1/1 OK |
| Compilación sintáctica de los 38 archivos Python | OK |
| Parseo YAML de `.github/workflows/build.yml` | OK |
| `python tests/test_core.py` | No ejecutable: falta PySide6 |

**Total: 19 casos aprobados**, nueve de ellos agregados en esta revisión. El test previo de prioridad sigue presente, adaptado a la nueva firma. Los dos tests de procesos usan multiprocessing real con inicializador simulado; la transferencia usa NumPy y shared memory real. En este entorno no están instalados PySide6 ni OpenImageIO: las pruebas de cola ejecutaron los métodos y runnable extraídos del source con dobles, y las de timers/precarga ejecutaron los métodos reales con dobles deterministas. Con PySide6 instalado, los tests de cola usan `imaging.ThumbManager` y `_PullThumbTask` reales. Eso no reemplaza la prueba del QThreadPool/event loop real en el EXE.

Nuevos casos: runnable de generación antigua, misma clave reencolada, clasificación de mapeos remotos/locales/desconocidos, clasificación de precarga fuera del hilo de UI y deduplicación, éxito que invalida timer, timer viejo contra nuevo ciclo, ocho intentos con duplicados, reload/ruta eliminada y rama colapsada sin placeholder.

## Qué conservar y revisar antes de publicar

- No se cambió `media_process.py`, `viewer.py`, `pane.py`, `asyncdir.py`, `core.py`, el algoritmo de caché, el diseño, los umbrales de `nas_stress.py` ni el workflow de Claude. El workflow existente ya ejecuta el archivo de tests ampliado y los selftests/estrés en Windows.
- Mantener la cancelación global de thumbnails y la política del heap de 0.61.5 por ahora; son temas pendientes, no parte de esta corrección. Tampoco se agregó un scheduler de escaneos ni soporte de biblioteca offline persistente.
- Revisar el diff contra `b9d85f3`, correr la suite general, los tests nuevos, `--nas-selftest` y las cuatro corridas obligatorias de `--nas-stress`. Comprobar con un mapeo SMB local real que no se inicia un decoder de forma anticipada, y que las lecturas directas siguen funcionando. Simular que el árbol falla, se recupera antes del timer, y verificar que no haya un listado extra al vencer ese timer.
- Compilar EXE y medir A/B contra 0.61.3 y 0.61.5 en Windows con condiciones de caché iguales: primer thumbnail, pantalla completa, scroll rápido, throughput, latencia de UI y consumo. Incluir JPG, EXR y HDR, T: SMB local, E: NAS activo/dormido/desconectado y discos físicos. Alternar el orden de las pruebas y usar perfiles locales separados.
- Probar cambios de carpeta rápidos con lecturas pendientes, suspensión y reconexión. Si vuelve a cerrarse, conservar `VFXExplorer_data/crash.log` y el informe WER. No está demostrada la causa del crash nativo de Qt6Core de 0.62.2.

El criterio sigue siendo que la aplicación se sienta al menos tan rápida como 0.61.3. No introducir sobreingeniería ni demoras artificiales. No hice benchmarks nuevos, no compilé el EXE, no probé el NAS físico y no publiqué la rama. Mantener como beta hasta que esas pruebas pasen.
