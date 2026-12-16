# FerroGestión — Diagnóstico técnico y ruta de desarrollo

Fecha: 15 de diciembre de 2026 · Base: commit `29a4fed` más los cambios sin commit descritos en §0.
Respaldo previo: etiqueta git `respaldo-antes-prompt-maestro` y archivo
`respaldos/proyecto-2026-12-15-1600-con-cambios-sin-commit.zip`. La carpeta `respaldos/` no se sube a git.

Este documento responde a la sección 32 del «Prompt maestro». El programa completo se estima en 8 a 12 meses de
trabajo. Aquí se distingue con cuidado lo que **ya funciona**, lo que **existe a medias** y lo que **falta**.

---

## 0. Estado de la carpeta al empezar

- **Trabajo de otra herramienta.** Antes de este diagnóstico, otra herramienta trabajaba el mismo prompt sobre la
  carpeta. Creó la etiqueta `respaldo-original` y dejó cambios sin commit en 10 archivos, más `web/drawer.js` y
  `tests/test_panel_y_busqueda.py`:
  - tablero de inicio;
  - búsqueda universal (Ctrl+K);
  - ficha lateral de carros y trenes;
  - nuevos permisos;
  - nueva lista de módulos.
- **Revisión.** Sus 130 pruebas pasan y la interfaz funciona.
  - Tenía un error visible: aparecía el texto «null» en el encabezado de las tablas. Ya está corregido.
  - Registró 7 módulos sin ninguna pantalla todavía: `pizarra`, `mantenimiento`, `documentos`, `logistica`,
    `capacitacion`, `conocimiento` y `simulacion`. No se muestran en el menú porque el menú oculta los módulos
    vacíos, pero están pendientes.

## 1. Funcionalidades existentes

El sistema registra 57 pantallas y 133 operaciones. Por área:

| Área | Qué hay |
|---|---|
| Patio / Mesa de Carros | Inventario en línea, vista gráfica por vía, arrastrar y soltar con simular / programar / confirmar, alta de carros, mal orden, carga y descarga, liberación, historial por carro, inspección con lista y fotos |
| Trenes / Camino | Trenes y consists, armado con iconos, formar desde una vía, despacho, recepción de intercambio, anulación, composición, hoja de emergencia |
| Básculas (**nuevo**) | Pesaje con folio, neto, sobrepeso, diferencia contra la guía, básculas y calibración, pendientes de pesaje |
| Intercambio / EDI | Lectura X12 (sobre ISA/GS/ST), validación de 417 y 418 según la guía CN 8030, acuse 997, duplicados, generación 417 y 418 en modo prueba (ISA15 = T) |
| Comercial | Guías / eBOL, patrones, pedidos de carros, tarifas, demoras y cargos |
| Intermodal | Entrada por puerta, inventario en tierra, documentación faltante |
| Personal | Personal, habilitaciones, descansos, tripulaciones y asignación a trenes |
| Materiales peligrosos | Datos ONU, clase y GRE; separación en el tren; bloqueo de despacho |
| Reportes | Matutino, maniobras, permanencia, intercambios, tráfico, toneladas-km, peligrosos, mal orden |
| Red | Mapa de la red Tren Maya con tablero por terminal |
| Seguridad | Usuarios y roles, bitácora con cadena de hash, respaldos y restauración, utilerías de corrección |
| Ayuda | Consejos por pantalla, asistente local, asistente con IA (Claude) opcional, menú por números |

## 2. Funcionalidades que operan correctamente

- Todo lo de la tabla anterior tiene pruebas automáticas: **136 pruebas pasan**.
- Además se revisó en el navegador, en computadora y en tamaño de teléfono, con una base de prueba:
  - patio gráfico y arrastre;
  - armado de trenes;
  - inspección con fotos;
  - báscula;
  - mapa;
  - historial;
  - menú por números.

## 3. Errores detectados

| Error | Estado |
|---|---|
| Texto «null» en el encabezado y el pie de las tablas (código nuevo de la otra herramienta) | Corregido |
| 7 módulos registrados sin pantallas | Pendiente: se llenan en las fases 2 a 4 |
| El servidor viejo de la usuaria no sirve los archivos nuevos hasta reiniciarlo | Operativo: siempre reiniciar tras actualizar |

## 4. Funcionalidades que requieren mejoras

- **EDI.** Solo valida 417 y 418. Faltan el 404, el 322 y el 214, el editor de tres paneles, los estados del
  §10 del prompt (pendiente de autorización, conciliado…) y la comparación de mensajes.
- ~~Tablero.~~ Hecho: 23 indicadores con 9 filtros, origen y hora de cada dato, y estado de sincronización.
- **Documentos.** Solo hay impresión y CSV. Faltan folios, versiones, firmas, PDF y Word, y plantillas
  institucionales (OD-14, solicitudes, confronta).
- ~~Locomotoras.~~ Hecho: catálogo, asignación a trenes y totales de toneladas, metros y HP/t.
- **Personalización.** El tema claro u oscuro y el tamaño de letra se guardan en el navegador, no en el usuario.
- **IA.** Ya está conectada, pero falta la base de conocimiento con documentos (RAG) y las citas de fuente.

## 5. Módulos del prompt frente a lo existente

| # | Módulo | Estado |
|---|---|---|
| 01 | Inicio y centro de control | Hecho (23 indicadores, 9 filtros, origen y hora del dato; sin historia de inventario por fecha) |
| 02 | Mesa de Carros | Mayormente hecho (falta OD-14 y solicitudes de equipo vacío como documento) |
| 03 | Operaciones de Patio | Hecho, con vista gráfica; falta el **editor** de patios (cambios de vía, espuelas) |
| 04 | Operaciones de Camino | Parcial (con locomotoras, tonelaje y longitud; faltan horarios y estaciones intermedias) |
| 05 | Básculas e Inspección | **Hecho en este incremento** (falta generar el ticket en PDF) |
| 06 | Intercambios | Parcial (recepción y entrega con 418; falta conciliación física contra electrónica) |
| 07 | Centro EDI | **Mayormente hecho** (editor de 3 paneles, autorización, conciliación, correcciones como copia, comparación; validación de contenido solo 417 y 418: faltan las guías de 404, 322 y 214) |
| 08 | Documentación | **Hecho** (folios, versiones, firmas internas, autollenado, plantillas importables; falta exportar a Word) |
| 09 | Distribución de equipo | Parcial (pedidos y asignación) |
| 10 | Logística y planeación | Falta (Gantt, CPM, calendario) |
| 11 | Mantenimiento | Parcial (mal orden, taller, estado de locomotoras); falta la salud del equipo |
| 12 | Personal y tripulaciones | Hecho (faltan llamados y confirmación de presentación) |
| 13 | Servicio al cliente | Falta |
| 14 | Comercial | Hecho (guías, tarifas, pedidos) |
| 15 | Finanzas | Parcial (demoras y cargos; sin facturación fiscal, que queda fuera de alcance) |
| 16 | Pizarras operativas | Hecho: 12 paneles, rotación, 1080p/4K, texto, actualización, área y colores |
| 17 | Seguridad operativa | Parcial (peligrosos, retenciones, inspección) |
| 18 | Autocapacitación | Parcial (simulador con 11 ejercicios que se revisan solos; faltan cursos, exámenes, grupos y QR) |
| 19 | Inteligencia artificial | Parcial (asistente; falta RAG) |
| 20 | Reportes y estadísticas | Parcial (sin gráficas ni definición de cada indicador) |
| 21 | Administración | Hecho (usuarios, catálogos, respaldos, bitácora) |

## 6. Tecnologías

- **Backend:** Python 3 solo con la biblioteca estándar (`http.server`, `sqlite3`). La única dependencia opcional
  es `anthropic`, para la IA.
- **Base de datos:** SQLite, un archivo por instalación. Las migraciones son aditivas (`CREATE TABLE IF NOT EXISTS`
  y `ALTER TABLE ADD COLUMN`).
- **Frontend:** JavaScript sin frameworks, SVG para dibujos, Pointer Events para arrastrar, PWA instalable en
  Android.
- **Pruebas:** pytest (`requirements-pruebas.txt`).

**Recomendación:** conservar este stack mientras sea un prototipo de una sola terminal.

- El paso a FastAPI + PostgreSQL + React (prompt, §24) solo se justifica con varios usuarios concurrentes en red
  institucional, o con integración real a RC2.
- Migrar antes multiplicaría el costo sin dar funciones nuevas. El código ya está separado en módulos que podrían
  portarse.

## 7. Riesgos

1. ~~Sin cifrado (HTTP).~~ Hecho: `--https` con certificado institucional (`FERRO_CERT`/`FERRO_KEY`) o propio. Un
   certificado propio muestra aviso en el navegador; para producción conviene uno de informática.
2. ~~Sesiones en memoria.~~ Hecho: sesiones en la base (solo la huella SHA-256 del token). Se cierran al cambiar la
   contraseña, desactivar a la persona o restaurar un respaldo. Las cookies son `HttpOnly`, `SameSite=Strict` y,
   con HTTPS, `Secure`.
3. **SQLite con un solo proceso.** No es para muchos usuarios simultáneos.
4. ~~Sin MFA.~~ Hecho: segundo factor TOTP opcional por persona, con códigos de respaldo y sin repetición de códigos.
   Falta poder exigirlo por puesto.
5. **Integraciones externas inexistentes.** RC2, Railinc, UMLER y TMS no tienen conexión porque no hay
   credenciales, documentación ni autorización. Por la regla 31 del prompt no se inventan; solo se puede importar y
   exportar archivos.
6. **IA sin crédito.** La cuenta de Anthropic no tiene saldo: el asistente con IA no responde hasta recargar.
7. **Identidad visual.**
   - La paleta del prompt (§3: verde #13322B, guinda #691C32, dorado #B38E5D) es distinta de los colores de
     Tren Maya que se eligieron antes.
   - Conviene ofrecerla como **tema adicional** sin quitar el actual, y no usar logotipos sin archivo y permiso.
8. **Documentos con apariencia oficial.** La Carta Porte o la OD-14 generadas aquí no tienen validez fiscal ni
   oficial. Deben llevar la leyenda correspondiente.

## 8. Modificaciones prioritarias (MVP del §28)

Ya cubierto: panel principal, usuarios, Mesa de Carros, inventario, patio gráfico, consulta de unidades,
movimientos, bitácora, reportes básicos y EDI básico con validación.

Pendiente del MVP:

1. ~~Administración documental: folios, plantillas, versiones y PDF.~~ Hecho.
2. ~~Centro EDI: editor de tres paneles con estados completos.~~ Hecho. Falta validar el contenido de 404, 322 y 214 (requiere sus guías).
3. ~~Filtros y frescura de datos del tablero.~~ Hecho.

## 9. Dependencias externas

| Para | Hace falta |
|---|---|
| Integración RC2, Railinc, UMLER, TMS | Credenciales, documentación técnica y autorización formal |
| Validación de 404, 322 y 214 | Guías de implementación de cada socio (versión y segmentos obligatorios) |
| FerroIA con RAG | Crédito en la cuenta de Anthropic y documentos **autorizados** (manuales, procedimientos) |
| Logo oficial | Archivo autorizado como `web/logo.png` |
| Mapas reales | Información geográfica autorizada |
| Exportar a PDF y Word desde el servidor | Una biblioteca adicional (hoy solo se imprime a PDF desde el navegador) |

## 10. Alcance implementable de inmediato (sin dependencias externas)

- Básculas e inspección (**hecho hoy**).
- Documentación con folios y plantillas imprimibles, con la leyenda «sin validez oficial» (**hecho**).
- Editor EDI de tres paneles y estados de procesamiento (**hecho**).
- Locomotoras como equipo, y peso y longitud del tren (**hecho**).
- Pizarras a pantalla completa con rotación (**hecho**).
- Autocapacitación con banco de preguntas y QR.
- Simulador con base separada (copia de demostración, nunca la base real) (**hecho**).
- Preferencias por usuario guardadas en la base.
- Tema institucional opcional.

---

## Ruta crítica (CPM)

Las duraciones son en semanas de una persona desarrolladora, con revisión de la usuaria. La ruta crítica se marca con ★.

| Id | Actividad | Duración | Depende de | Entregable | Criterio de aceptación |
|---|---|---|---|---|---|
| A ★ | Diagnóstico, respaldo y báscula | 1 | — | Este documento y el módulo Básculas | Pruebas verdes y revisión en el navegador |
| B ★ | Documentación ferroviaria (folios, plantillas, versiones, impresión) — **hecho** | 3 | A | Módulo Documentos | Folio único, historial de versiones, leyenda sin validez oficial |
| C ★ | Centro EDI: editor de 3 paneles y estados completos — **hecho** | 4 | A | Editor EDI | Original intacto; recepción, validación y autorización por separado |
| D | Lectura de 404, 322 y 214 | 3 | C y guías de socios | Validadores | Pasa archivos de ejemplo de cada socio |
| E | Locomotoras, peso y longitud del tren — **hecho** | 2 | A | Tren con locomotoras | El consist calcula toneladas y metros |
| F | Tablero con filtros y frescura — **hecho** | 2 | A | Centro de control | Cada indicador abre su detalle y muestra la hora del dato |
| G | Pizarras operativas — **hecho** (falta prueba física a 4 m) | 2 | F | Pizarras 1080p y 4K | Rotación y legibles a 4 m |
| H ★ | Simulador con base separada — **hecho** | 3 | B, C, E | Modo entrenamiento | Imposible escribir en la base real desde el simulador |
| I | Autocapacitación (cursos, exámenes, QR) | 4 | H | Módulo Capacitación | Resultados por persona y por grupo |
| J | FerroIA con documentos (RAG y citas) | 4 | Crédito y documentos autorizados | Base de conocimiento | Cada respuesta cita documento y página, o dice «no sé» |
| K | Logística: calendario, Gantt y CPM | 4 | E | Planeación | Plan y ejecución comparables |
| L | Preferencias por usuario y tema institucional | 1 | F | Personalización | Se conserva al entrar desde otro equipo |
| M ★ | Seguridad: HTTPS en red, sesiones persistentes, MFA opcional — **hecho** | 3 | H | Endurecimiento | Pruebas de seguridad aprobadas |
| N ★ | Pruebas integrales, manuales y piloto | 4 | Todas | Versión piloto | Validación operativa por la usuaria |

**Ruta crítica:** A → B → C → H → M → N, unas 18 semanas. El resto corre en paralelo cuando hay más de una
persona; con una sola persona, el total es de unas 41 semanas (≈ 10 meses), dentro del rango del prompt.
