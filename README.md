# Tren Maya · Gestión de carga (prototipo; nombre interno: FerroGestión)

Sistema de administración ferroviaria de carga para la red de Tren Maya, construido con código propio a partir de los
requisitos de los documentos de referencia. **Es un prototipo para presentación, no un sistema oficial de Tren Maya.
Todos los datos de demostración son ficticios.**

## Cómo arrancarlo

Requiere Python 3.9 o posterior. **No hay que instalar paquetes.**

**En Mac:** doble clic en `Abrir FerroGestion.command`. Se abre una ventana de Terminal y el navegador.

- Si la Mac no tiene Python, aparece el instalador de Apple: presiona «Instalar» y vuelve a abrir el archivo.
- Si macOS dice que no puede verificar el archivo: en Ajustes del Sistema → Privacidad y seguridad, elige
  «Abrir de todos modos».

**En Windows o Linux:** `python3 iniciar.py --abrir` (en Windows suele ser `python`).

La dirección es http://127.0.0.1:8000 y, con el arranque normal, solo responde en este equipo. Para cerrar el programa, cierra la Terminal.

## Control de personal

Catálogo de personal, habilitaciones con vencimiento, descansos y asignación de tripulaciones a trenes en
formación o anticipados. No permite asignar a quien esté en descanso, sin habilitación vigente o ya en otro tren.
No calcula jornadas ni descansos mínimos, y no incluye asistencia ni nómina. Solo lo ven el Jefe de Patio y el
Administrador. Las personas de demostración son ficticias; antes de capturar datos reales hay que definir con el
área jurídica el aviso de privacidad y el resguardo de la base.

## Respaldos

Mientras el programa está abierto se hace una copia automática de la base cada 24 horas (y una al abrirlo, si la última
tiene más de un día). Se guardan las últimas 30 en la carpeta `respaldos`, junto a `ferro2.db`. En **Utilerías → Respaldos**
el Administrador puede hacer una copia en ese momento o restaurar una anterior; antes de restaurar se guarda una copia de
los datos actuales. Las copias quedan en la misma computadora: para protegerse de una falla del disco, copia la carpeta
`respaldos` a otro lugar de vez en cuando.

## Tablero de Inicio (centro de control)

La pantalla de Inicio muestra **23 indicadores**, en seis grupos:
- **Carros:** total, cargados, vacíos, disponibles, restringidos y en mantenimiento.
- **Trenes y locomotoras:** locomotoras disponibles, trenes activos, programados, recibidos y entregados, e
  intercambios.
- **Patios y servicio:** ocupación de patios, disponibilidad de vías, movimientos pendientes y solicitudes de servicio.
- **Seguridad:** incidencias y alertas de seguridad.
- **Mensajes EDI:** pendientes, procesados y rechazados.
- **Documentación y capacitación:** estado de la documentación y avance de la autocapacitación.

**Cada tarjeta:**
- abre su pantalla con los mismos filtros;
- dice de qué tabla sale y la hora del último registro;
- trae su definición al pasar el ratón.

Arriba se indica el periodo, la hora del cálculo, el origen (la base local) y el estado de sincronización. No hay
conexión con RC2, Railinc ni UMLER, y el tablero lo dice. El tablero se actualiza solo cada minuto.

**Filtros** («Filtrar tablero»; se recuerdan en ese equipo):
- fecha;
- turno (según el parámetro `turnos`; el de noche cruza la medianoche);
- estación;
- patio (tipo de vía);
- tipo de unidad;
- cliente;
- tren;
- estado operativo;
- usuario: solo Jefe de Patio y Administrador.

**Límites de los datos:**
- Los conteos de lo que hay **ahora** (carros, trenes activos, vías, pendientes) no usan la fecha ni el turno, porque
  la base no guarda su historia. Si un filtro activo no aplica a una tarjeta, la tarjeta dice «No usa: …» en vez de
  ignorarlo en silencio.
- **Incidencias operativas** = inspecciones con falla más pesajes con sobrepeso en el periodo. No hay otro registro
  de incidencias.
- **Avance de la autocapacitación** = ejercicios completados en el simulador. Lee las bases de práctica sin
  modificarlas, porque el módulo de cursos todavía no existe.

## Alertas en el Inicio

El Inicio muestra lo que requiere atención, según el puesto: habilitaciones vencidas o por vencer (Jefe de Patio y
Administrador), retenciones con más de 3 días, carros que pasaron sus días libres, movimientos programados sin confirmar
por más de 12 horas y, para el Administrador, si falta un respaldo reciente. Cada alerta lleva a la pantalla donde se atiende.

## Ayuda dentro del programa

- **Inicio:** tarjetas con las tareas más comunes, según el puesto, y el estado del patio.
- **Recorrido y consejos:** un recorrido la primera vez, y una ventana de consejos por sección (botón «Consejos»).
  La apertura automática se puede desactivar en la misma ventana.
- **Asistente (botón «¿Dudas?»):** responde cómo hacer algo, qué significa una palabra, dónde está un carro y
  cuántos hay. El asistente local no es IA generativa: busca en `app/ayuda_textos.py`, no envía nada fuera del equipo, no cambia datos
  ni autoriza movimientos, y si no sabe lo dice. Puede no entender algunas formas de preguntar. Si el Administrador
  activa el asistente de IA (ver abajo), «¿Dudas?» responde con IA.
- **Letra grande** y **modo oscuro**.

Los textos de ayuda se escribieron a partir de lo que hace este programa; conviene que los revise el personal
de operación antes de usarlos para capacitar.

## Asistente de IA (opcional, viene apagado)

Con él, el botón «¿Dudas?» responde con IA (Claude, de Anthropic): entiende preguntas con tus palabras, consulta carros,
trenes, guías, retenciones, terminales, clientes y reportes, y si quieres registrar algo deja **el formulario lleno para
que lo revises**; nada se registra hasta que presionas «Aceptar». Si no hay internet o cuenta, responde el asistente local.

**Qué sale de la computadora:** la pregunta y los datos de operación que la IA consulta se envían a Anthropic por
internet. Nunca se envían el control de personal, los usuarios, la bitácora, las utilerías, quién registró cada
movimiento ni los datos de contacto de los clientes. Cada pregunta queda en la bitácora (`ia_consulta`). Antes de usarlo
con datos reales, confírmalo con el área jurídica y de informática.

**Para activarlo:**

1. Instala el paquete (una vez): `python3 -m pip install anthropic`
2. Da a esta computadora una cuenta de Anthropic (cuenta de la Consola de desarrolladores, distinta de claude.ai), con
   saldo: inicia sesión con `ant auth login`, o crea una clave de API en https://platform.claude.com/keys/api-keys y
   guárdala en la variable `FERRO_ANTHROPIC_KEY` (solo la usa este programa). En la Terminal, sin que la clave quede en
   el historial:
   `read -s "k?Pega la clave: " && echo "export FERRO_ANTHROPIC_KEY='$k'" >> ~/.zshrc && unset k`
   Después cierra la Terminal y abre una nueva.
3. Abre FerroGestión y, como Administrador, en **Seguridad y bitácora** usa «Asistente de IA», marca la casilla y
   escribe el motivo. Vuelve a cargar la página. Para apagarlo, desmárcala.

Usa el modelo Claude Opus 5.5 con esfuerzo bajo (respuestas rápidas). El costo depende del uso; se cobra a la cuenta de
Anthropic. Se ajusta en `app/ia.py` (`MODELO`, `ESFUERZO`).

## Usarlo desde un teléfono Android

1. En la Mac, doble clic en `Abrir para telefono.command` (si FerroGestión ya está abierto, cierra antes esa ventana).
   Si macOS pregunta si Python puede aceptar conexiones entrantes, elige «Permitir».
2. En la Mac, entra con el usuario que usará el teléfono y cambia su contraseña (botón «Acceso»).
   Desde otro equipo no se acepta la contraseña inicial.
3. En el teléfono, conectado al mismo Wi-Fi, abre en Chrome la dirección que muestra la Terminal.
4. Menú ⋮ → «Agregar a la pantalla principal».

Así la conexión no va cifrada: úsalo solo en una red privada y con datos de prueba, o arranca con cifrado (abajo).
En una red institucional se necesita autorización del área de informática.

### Conexión cifrada (HTTPS)

```
python3 iniciar.py --red --https
```

- Si defines `FERRO_CERT` y `FERRO_KEY` (rutas a un certificado y su llave en formato PEM, por ejemplo los que
  entregue informática), usa esos.
- Si no, crea un **certificado propio** con el programa `openssl` del sistema y lo guarda en la carpeta
  `certificados` (no se sube a git; la llave queda solo legible para tu usuario). Se vuelve a crear solo si cambia
  la dirección de red.
- Un certificado propio cifra la conexión, pero el navegador no lo reconoce y muestra un aviso la primera vez. La
  Terminal imprime su **huella SHA-256**: compárala con la que muestra el navegador (candado → certificado) antes de
  aceptarlo.
- Con HTTPS la galleta de sesión lleva la marca `Secure`.

### Sesiones y segundo factor

- Las sesiones duran 8 horas y **siguen abiertas aunque se reinicie el programa**. En la base solo se guarda el
  resumen SHA-256 de cada token, no el token.
- Cambiar la contraseña cierra tus sesiones en otros equipos. Si el administrador te pone una contraseña nueva o te
  desactiva, se cierran todas.
- Restaurar un respaldo cierra todas las sesiones.
- **Segundo factor (opcional, por persona):** botón «Acceso» → «Activar segundo factor». Funciona con cualquier
  aplicación de autenticación estándar (TOTP, 6 dígitos cada 30 segundos) y no se conecta a internet. Se entregan
  8 códigos de respaldo de un solo uso. Cada código sirve una sola vez, y los intentos fallidos cuentan para el
  bloqueo de 5 minutos.
- **Administrador:** «Seguridad → Sesiones abiertas» muestra quién está dentro y desde dónde. En «Usuarios» puede
  cerrar las sesiones de una persona o quitarle el segundo factor si perdió el teléfono (queda en la bitácora). La carpeta `android` tiene el código de la app (sin compilar);
ver `android/LEEME.txt`.

Cada carpeta del programa tiene sus propios datos (`ferro2.db`). Para conservar lo capturado en una carpeta
anterior, copia ese archivo a la nueva antes de abrirla.

| Usuario | Puesto | Contraseña inicial |
|---|---|---|
| admin | Administrador | FerroDemo-2026 |
| patio | Jefe de Patio | FerroDemo-2026 |
| mesa | Mesa de Carros | FerroDemo-2026 |
| edi | Operador EDI | FerroDemo-2026 |
| comercial | Comercial | FerroDemo-2026 |
| rampa | Rampa intermodal | FerroDemo-2026 |
| consulta | Solo consulta | FerroDemo-2026 |

Esa contraseña es solo para la demostración. Antes de cualquier uso con datos reales, cámbiala y desactiva los
usuarios que no se usen. La base se guarda en `ferro2.db`; al borrarla se vuelven a crear los datos de demostración.

## Módulos

| Módulo | Qué hace |
|---|---|
| Patio | Vista gráfica por estación, inventario, movimientos simulado → programado → confirmado, mal orden, carga, descarga, liberación |
| Trenes e intercambio | Consists anticipados, recibo y entrega en intercambio, formación de trenes dejando fuera lo retenido |
| Guías y eBOL | Captura, patrones repetitivos, creación múltiple, verificación antes de emitir, aviso de doble facturación |
| Pedidos de carros | Pedidos, asignación de vacíos sanos, completar y cancelar |
| Retenciones | Colas por tipo; las de seguridad solo las libera quien puede confirmar en campo |
| Intermodal | Entrada y salida por puerta, inventario en tierra, rampa, desrampa, cola de documentación |
| Centro EDI | Validación X12, 417 y 418 contra las guías CN 8030, errores explicados, duplicados, 997, generación de 417 y 418 |
| Automatización | Tablas de reglas ordenadas (gana la primera que coincide) con prueba sin cambios |
| Demoras y cargos | Demora directa por colocación y liberación, cargos incidentales, relación preliminar |
| Tarifas | Expedientes con vigencia, revisiones, control de traslapes y consulta |
| Reportes | Informe matutino, lista de maniobras, ocupación, permanencia, intercambios, mal orden, peligrosos, tráfico |
| Catálogos | Alta, cambio, baja e importación CSV de estaciones, vías, clientes, STCC, ferrocarriles y demás |
| Utilerías | Correcciones y depuraciones con motivo obligatorio y vista previa en las masivas |
| Seguridad | Usuarios, puestos, contraseñas y bitácora encadenada |

Toda tabla se puede buscar, imprimir y exportar a CSV para Excel.

## Red de Tren Maya: tramos, terminales y clientes

En **Catálogos → Tramos y ramales**, el botón «Cargar tramos y terminales de Tren Maya» agrega los tramos 1 a 7, los ramales
Poxilá – Progreso y Poxilá – Mérida, y las cinco terminales de carga anunciadas: Palenque (enlace con la Línea FA del
Interoceánico), Poxilá, Progreso (combustibles y carga portuaria), Cancún y Chetumal. No toca lo que ya exista con el
mismo código. Se tomó de comunicados públicos del Gobierno de México y de Proyectos México (2025-2026): los kilómetros,
municipios y qué tramos llevan carga son preliminares y deben confirmarse con el área de operación. Después hay que
agregar las vías de cada terminal en la pestaña «Vías». Para empezar sin esos datos, el botón «Agregar vías de ejemplo a
las terminales de Tren Maya» (en «Vías», o desde el patio de una terminal vacía) crea vías marcadas «(ejemplo)» solo en
las terminales que no tienen ninguna: Poxilá 7, Cancún 2, Palenque 1, Progreso 2 y Chetumal 1. No son la distribución
real de los patios; ajústalas o quítalas cuando operación dé las medidas.

- **Estaciones y terminales:** tipo (terminal de carga, intermodal, de combustibles, patio, taller, conexión, puerto),
  tramo, kilómetro, municipio, qué maneja y si está en operación.
- **Clientes:** RFC (se valida), sector (combustibles, construcción, agroindustria, hotelería y turismo, comercio,
  manufactura, logística, gobierno), contacto, teléfono y correo. El CIF se conserva para EDI.
- **Vías:** nuevos tipos «Descarga de combustibles» y «Patio de contenedores».

Una base **nueva** ya empieza con esta red: las 5 terminales (Poxilá primero), los 9 tramos, vías de ejemplo en Poxilá,
Progreso, Cancún, Palenque y Chetumal, y carros ficticios en Poxilá. Las claves FSAC y SPLC de las terminales son
ficticias. Una base de una versión anterior se actualiza sola al abrir el programa, sin perder lo capturado, y
conserva sus estaciones; ahí la red se agrega con el botón.

## Publicarlo en internet (Render)

`publicar.py` arranca la versión para internet y `render.yaml` describe el servicio en Render:

1. Sube el código a un repositorio de GitHub (la base `*.db`, los respaldos y los certificados no se suben).
2. En Render: **New → Blueprint**, elige el repositorio y, cuando lo pida, escribe `FERRO_CLAVE_ADMIN` (mínimo 12
   caracteres; es la contraseña de «admin»). Guárdala en tu gestor de contraseñas: no se imprime en ningún lado.
3. Render crea el sitio en `https://<nombre>.onrender.com` con un disco de 1 GB para la base (plan Starter, de pago).

Cómo se comporta la versión pública:
- Empieza con una base **nueva con datos ficticios**; tu `ferro2.db` se queda en tu equipo.
- Solo «admin» puede entrar al principio. Los demás usuarios demo tienen contraseñas al azar: ponles una en
  Seguridad → «Restablecer contraseña» antes de compartir el sitio.
- Lleva marca neutral (`FERRO_MARCA=neutral`): «FerroGestión», sin el logo ni los colores de Tren Maya, con el aviso
  de que no es un sistema oficial. Las terminales de Tren Maya siguen como datos de ejemplo.
- Render pone el HTTPS; el programa solo acepta su propio nombre de sitio, manda la galleta con `Secure` y la
  cabecera HSTS. La IA queda apagada si no defines `FERRO_ANTHROPIC_KEY` en el servicio.
- Con datos reales hace falta autorización del área de informática y revisar la seguridad antes de abrirlo.

## Colores y logo

- **Colores:** están todos en `web/marca.css` (modo claro y modo oscuro). Hoy tienen valores provisionales; para
  usar los oficiales de Tren Maya, cambia solo los códigos de ese archivo y vuelve a cargar la página.
- **Logo:** coloca el archivo como `web/logo.png` (fondo transparente, unos 400 px de ancho) y vuelve a cargar la
  página. Aparece en la pantalla de entrada y arriba del menú. Si no existe, se muestra solo el nombre. Úsalo solo
  con autorización de Tren Maya.
- La pantalla de entrada siempre dice que es un prototipo con datos ficticios.

## Locomotoras y totales del tren

**Catálogo:** «Camino e intercambios → Locomotoras» (opciones `3.9` a `3.11`). Cada locomotora tiene:
- iniciales, número y modelo;
- potencia (HP), peso y longitud;
- estación donde está;
- estado: en servicio, en taller o fuera de servicio.

Las bases nuevas traen tres locomotoras **ficticias** de demostración (FDEM 2001 a 2003).

**Asignar a un tren:** en «Trenes y consists», el botón «Locomotora» del tren, o desde la ficha lateral del tren.
- Solo aparecen las que están en servicio y libres.
- Debe estar en la estación donde se forma el tren.
- Una locomotora no puede ir en dos trenes activos.
- Solo hay una líder por tren; las demás van como auxiliar o de empuje.
- Si una locomotora va en un tren, primero hay que quitarla antes de mandarla a taller.
- Al despachar el tren, sus locomotoras salen con él. Al recibir un tren, quedan en la estación de recibo.

**Totales:** la «Composición» de un tren (con su número), su ficha lateral y el consist en Documentación muestran:
- carros y locomotoras;
- **metros**;
- **toneladas brutas**: tara de cada carro, más la carga (peso de la guía o, si no lo hay, el último pesaje), más las
  locomotoras;
- **HP por tonelada**.

Si falta un dato (tara, longitud o peso de la carga), el total lleva un `*` y el aviso dice qué carro lo tiene
incompleto. El programa no inventa el dato.

**Límites:** la longitud y el tonelaje máximos se revisan solo si el administrador los captura en «Límites de longitud y
tonelaje» (opción `3.12`), porque cada ferrocarril fija los suyos. Si se dejan vacíos, no se revisan.

## Lista de carros, resumen, portapapeles y recorrido de trenes

**En «Patio y Mesa de Carros»:**
- **Lista de carros:** todos los datos de cada carro en línea: tipo, vía, posición, estado, mercancía, peso, guía,
  consignatario, destino, retenciones, estadía, último movimiento y tren.
  - «Columnas…» elige qué se ve; se recuerda en ese equipo.
  - Se ordena tocando el encabezado.
  - Se marcan carros, se exportan a CSV o se pasan al portapapeles.
- **Resumen:** cifras de toda la red, de una estación o de una vía (se eligen en el árbol), y una gráfica de anillo o
  barras agrupada por estado, tipo, mercancía, destino, consignatario, vía, estadía o tren.
  - Toca una parte para ver esos carros en la lista o pasarlos al portapapeles.
  - La gráfica usa 8 colores en orden fijo; lo demás se junta en «Otros», y «sin dato» o «vacío» van en gris.
- **Vista gráfica:** además de estado, destino, peligrosos y estadía, colorea por mercancía, tipo o consignatario.

**Portapapeles (📋 arriba):** junta carros de cualquier pantalla y de la ficha del carro. Desde ahí se ven en la lista,
se exportan o se arma un tren con ellos. Se guarda en el navegador de ese equipo, por usuario. Los carros que salen de
la línea se quitan solos.

**Recorrido (en «Camino e intercambios»):** cada tren sobre su recorrido por estaciones, con la hora programada contra
la hora real de llegada y salida, el atraso y dónde va.
- El recorrido se captura con el botón «Recorrido» del tren: las estaciones en orden, la hora de salida, la velocidad
  media y la espera por estación.
- Las horas programadas salen de Catálogos → Distancias. Si falta una distancia, la hora queda vacía y el programa lo
  dice.
- Las horas reales se anotan con «Registrar paso». No hay conexión con un sistema de despacho, y anotar un paso no
  autoriza la circulación.
- La tolerancia de atraso es el parámetro `tolerancia_atraso_min` (15 minutos si no se captura).

## Modelos de carro y documentación por tipo

En «Patio y Mesa de Carros» → **Modelos de carro** hay 9 modelos de referencia tomados de las presentaciones de
capacitación de la Coordinación General de Operación Ferroviaria de Carga:

| Tipo | Modelos |
|---|---|
| Góndola | Ferromex y FreightCar America |
| Tolva | Cementera y granelera |
| Furgón | 50 y 60 |
| Carrotanque | DOT-117J100W |
| Plataforma | Articulada de 3 y de 5 módulos |

Son **datos de referencia**: la placa y el estencilado de cada carro mandan.

**Alta de carro:** al elegir el modelo se llenan el tipo, el AAR, la longitud, la tara y la capacidad, resaltados para
revisarlos. Lo que la persona escribe nunca se sustituye. Si el modelo no trae algún dato (las plataformas no traen
largo ni tara), se pide.

**Ficha del carro:** muestra el modelo y la guía de su tipo: qué transporta, variantes, carga y descarga,
componentes, qué revisar al inspeccionar y estencilado (por ejemplo, cómo se lee la marca DOT 117 J 100 W).

**Mantenimiento de los modelos:** el administrador crea, edita y quita modelos. Un modelo que usa algún carro se
retira en vez de borrarse. Los modelos de referencia se cargan una sola vez: si se borran no vuelven.

## Pizarras operativas (monitores)

En «Pizarras operativas» (opciones `7.12` a `7.14`) hay pizarras guardadas para los monitores de oficina y patio. Las
bases traen dos: «Operación general» (los 12 paneles) y «Trenes e intercambios».

**Para ponerla en un monitor:**
1. En la computadora del monitor, entra con un usuario de «Consulta».
2. Presiona «Abrir en pantalla».
3. Presiona «Pantalla completa» (o la tecla `F`).

La pizarra cambia de pantalla y se actualiza sola, y pide que el monitor no se apague. La sesión dura 8 horas; al
terminar, la pizarra lo dice en grande.

**Paneles:**
- trenes programados, recibidos (24 h) y pendientes (en formación o con la hora estimada vencida);
- ocupación de patios;
- actividades del turno;
- movimientos programados sin confirmar;
- pendientes de inspección;
- pendientes de pesaje (con el mismo criterio que Básculas);
- intercambios pendientes por ferrocarril;
- alertas operativas (según el puesto de quien abre la pizarra);
- mensajes EDI;
- indicadores de cumplimiento.

**Configuración** (botón «Configurar», solo el administrador):
- paneles;
- área: una terminal o toda la red;
- paneles a la vez (1, 2, 3, 4 o 6);
- segundos por pantalla;
- tamaño de texto;
- resolución: ajustar a la pantalla, 1920 × 1080 o 3840 × 2160;
- cada cuánto se actualiza (15 a 3600 s);
- colores: institucionales con fondo oscuro, fondo claro o alto contraste.

En el monitor, `A−`/`A+`, las flechas y la barra espaciadora (pausa) cambian solo esa pantalla. Los controles se
esconden solos a los 3 segundos.

**Reglas:**
- La pizarra solo lee: no cambia datos, no autoriza movimientos ni circulación, y lo dice en el pie.
- Si un panel tiene más filas de las que caben, muestra «y N más».
- Si se corta la conexión, los datos anteriores quedan atenuados y arriba sale «SIN CONEXIÓN · datos de las HH:MM».
- Cuando no hay registros, los indicadores dicen «sin datos»: no se estiman.
- «Indicadores de cumplimiento» (opción `7.13`) muestra la definición, fórmula, tabla y periodo de cada uno.
- Los turnos para «Actividades del turno» salen del parámetro `turnos` (por defecto `06:00,14:00,22:00`).
- Desde esta versión se guarda la hora real en que se recibe o despacha cada tren. Los trenes anteriores no la
  tienen, y eso se indica.

## Simulador (modo práctica)

El botón **🎓 Practicar** de la barra de arriba cambia **tu sesión** a una base de práctica que es solo tuya. Mientras
estés en práctica, se ve una franja amarilla y el nombre dice «PRÁCTICA».

**Cómo se mantiene separada de la base real:**
- La base de práctica es `simulacion/<base>-<usuario>.db` y se crea con los **datos ficticios de demostración**;
  nunca es una copia de la base real.
- El servidor elige la base en cada petición según la sesión, así que lo que haces en práctica no puede escribir en
  la real. Las demás personas siguen trabajando en la real.
- En la bitácora real solo queda que entraste, saliste o reiniciaste la práctica.
- **Seguridad** y **Utilerías** (usuarios, bitácora, respaldos, restauración) no se usan en práctica. Para cambiar
  tu contraseña, sal de la práctica.
- El programa solo usa o borra un archivo de esa carpeta si lleva la marca de base de práctica.
- La carpeta `simulacion/` no se sube a git.

**Ejercicios de práctica** (menú «Simulador»): son 11, y cada uno se hace en tres pasos.
1. Presiona «Empezar».
2. Haz lo que indica, en la pantalla que corresponda.
3. Presiona «Comprobar». El sistema revisa lo que registraste **después** de empezar.

Cubren:
- mover un carro;
- formar un tren de salida;
- recibir un tren de intercambio;
- atender un 418 con errores;
- enviar un 418 con autorización;
- detectar un sobrepeso;
- poner una restricción;
- inspeccionar un carro;
- recibir el turno;
- entregar el turno;
- reportar una incidencia.

La lista muestra el avance y el número de intentos.

**Simular la llegada de un tren (418):** un socio ficticio envía un consist con 3 carros nuevos, si quieres con errores
(un carro repetido y el conteo de segmentos mal). Llega al Centro EDI de tu práctica como cualquier mensaje.

**Reiniciar práctica:** borra tu base de práctica y crea una nueva con los datos iniciales.

## Centro EDI: editor de tres paneles

Al abrir un mensaje en **Centro EDI → Entrantes y salientes** se ven tres partes lado a lado (en pantallas angostas,
una debajo de otra):

1. **Original:** el texto exacto, tal como llegó o se generó. **Nunca se modifica.**
2. **Interpretación:** cada segmento con su nombre en español y sus elementos con valor y significado. Si el
   programa no conoce el nombre de un elemento, lo muestra como «Elemento NN»; no inventa significados.
   - La información de autorización y seguridad del ISA (ISA02 e ISA04) se oculta en esta parte.
3. **Observaciones:**
   - errores y avisos del validador, con su sugerencia;
   - una explicación corta del mensaje;
   - el estado en sus tres planos: técnico, funcional y operativo;
   - el historial de quién lo autorizó, envió y concilió.

Al tocar un segmento o una observación, se marca en las tres partes.

**Flujo de un saliente**

1. Se genera y queda «pendiente de autorización».
2. **Otra persona** lo autoriza. En la demostración, el administrador puede autorizar el suyo.
3. Se envía por el canal autorizado y se marca como enviado, con el folio.
4. Llega el acuse 997 del socio.
5. Se **concilia con lo físico**: «coincide» o «hay discrepancias», con una nota.

El 997 es aceptación funcional: el programa nunca lo toma como prueba de que el tren o el carro se entregó.

**Mensajes entrantes:** los 417 y 418 que se aplican quedan «pendientes de conciliación» hasta confirmar lo físico.

**Correcciones:** «Crear corrección» guarda una **copia nueva** ligada al original, con el motivo.

- **Saliente corregido:** vuelve a pedir autorización; el anterior queda como «reemplazado».
- **Entrante corregido:** queda como borrador para pedir el reenvío al socio y **no se aplica** al inventario.

**Comparar:** «Comparar con otro mensaje» muestra los segmentos que cambiaron, elemento por elemento, y los equipos
que solo vienen en uno de los dos. Una corrección se compara con su original automáticamente.

**Otras opciones:**
- La lista filtra pendientes por autorizar, por enviar, por conciliar y con errores.
- Se puede descargar el original o la interpretación en CSV.
- Los tipos sin guía de implementación cargada (404, 322, 214…) se leen y se interpretan, pero solo se valida su
  sobre; el programa lo avisa.
- Con FerroIA activa, «Explicar con FerroIA» manda el número de mensaje y las observaciones, no el texto con
  nombres ni direcciones.

## Documentación ferroviaria

**Documentación → Nuevo documento** (opción `8.13`). Primero se elige el tipo:

- consist, documentación de intercambio, lista de trabajo de patio;
- inventario de estación, inicio o cierre de turno;
- ticket de báscula, reporte de inspección, incidencia;
- solicitudes: equipo vacío, servicio, confronta, verificación, diversos.

Si el tipo lo admite, al escribir una referencia se **llena solo** con los datos del sistema. La referencia puede ser:
número de tren (`#3`), folio de ticket (`BAS-POX-1-00001`), número de inspección o código de estación (`POX`).

Cada documento recibe un folio por tipo y año (`CONSIST-2026-00001`) y pasa por estos estados:

- **Borrador:** se edita; cada vez que se guarda queda una versión con quién, cuándo y por qué.
- **Emitido:** ya no se edita. Otras personas lo pueden **firmar de revisado**; es una constancia interna, no una
  firma electrónica legal.
- **Reabierto:** para corregir un emitido hay que reabrirlo con un motivo. Las firmas anteriores quedan en el
  historial.
- **Cancelado:** el documento no se borra; queda visible con su historial y el folio no se reutiliza.

«Imprimir / guardar PDF» usa la impresión del navegador.

Los formatos que trae el sistema son **formatos internos de demostración**, no los oficiales (OD-14, Carta Porte…).
Todos los documentos llevan la leyenda «sin validez oficial ni fiscal». Para usar el formato institucional, el
administrador lo importa en «Importar plantilla institucional» (opción `8.16`), un campo por línea:

```
Estación | texto
Fecha | fecha
Trabajos | tabla: Equipo, Vía, Trabajo
Observaciones | area
```

Si se importa otra vez con el mismo código se crea una versión nueva de la plantilla. Los documentos ya hechos
conservan la estructura con la que se crearon.

## Básculas

**Básculas → Registrar pesaje** (opción `4.7`): se elige el carro y la báscula y se captura el peso bruto. La tara
se toma del carro si se deja vacía. El sistema:

- calcula el neto;
- revisa el sobrepeso contra el límite del carro (tara + capacidad);
- compara el neto con el peso de la guía (tolerancia del 3 %, parámetro `tolerancia_peso_pct`);
- genera un ticket con folio (`BAS-POX-1-00001`) que aparece en el historial del carro.

Si hay sobrepeso, el carro queda con **inspección pendiente**, pero la báscula no lo retiene ni lo mueve: Patio
decide qué hacer. Con la calibración vencida se puede pesar, pero el ticket sale «no válido para cobro».

También hay pestañas para «Pendientes de pesaje» (carros cargados sin pesar desde su llegada) y para «Básculas y
calibración». Las bases nuevas traen una báscula de demostración en Poxilá; en una base existente, el
administrador la da de alta y registra su calibración.

## Arrastrar carros y armar trenes

- **Patio → Vista gráfica:** arrastra un carro (con el ratón o con el dedo) a otra vía. Al soltarlo se elige:
  - **Simular:** solo revisa si cabe.
  - **Programar:** queda pendiente de confirmar.
  - **Ya se movió: confirmar:** registra el movimiento confirmado y el inventario cambia en ese momento. Solo aparece
    para quien tiene permiso de confirmar.
- **Trenes e intercambio → Armar tren** (opción `1.18`): los carros de la estación aparecen como iconos por vía.
  - Se arrastran al consist en el orden en que irán, del frente a la cola, o se tocan para agregarlos al final.
  - Dentro del consist se reordenan arrastrando.
  - Los que no pueden salir (mal orden, retención que impide salida o ya en otro tren) se ven con ⛔ y no se pueden
    agregar.
  - Al formar, el servidor revisa todo de nuevo: misma estación, sin bloqueos y la separación de materiales
    peligrosos. Luego se abre la composición del tren.
- «Formar tren de salida desde una vía» sigue disponible para tomar una vía completa.

## Menú por números

Arriba del menú de la izquierda hay tres atajos:

- **Opción:** escribe «submenú.opción» y presiona Enter. Por ejemplo, `1.6` es Inventario en línea, `1.7` es Historial
  de un carro y `4.1` es Inspeccionar un carro.
- **Buscar carro:** escribe la inicial y el número y abre su historial.
- **☰ Menú por números:** abre un panel con todas las opciones agrupadas por sección (Operaciones, Informes/consultas,
  Facturación, Configuración, Otro). Incluye un «Historial del menú» con las últimas 8 opciones usadas.

Cada puesto ve solo las opciones a las que tiene acceso. Los submenús son: 1 Operaciones ferroviarias,
2 Intermodales, 3 Gestión de trenes, 4 Mantenimiento de carros, 5 Mensajes EDI, 6 Tripulaciones, 7 Informes,
8 Documentos y cobros, 9 Catálogos y usuarios, 10 Utilerías. La lista está en `web/opciones.js`.

## Inspección desde el teléfono

**Patio → Inspeccionar un carro** (también desde la vista gráfica: toca el carro → «Inspeccionar») abre una lista de
revisión con botones grandes: frenos y mangueras, ruedas y ejes, enganches, estructura, puertas y válvulas, sellos,
placas de peligrosos y fugas. En cada punto se toca Bien, Falla o No aplica, y se pueden tomar hasta 3 fotos con la
cámara: el teléfono las reduce antes de enviarlas y se guardan dentro de la base, así que viajan en los respaldos.
Si algún punto tiene falla hay que describirla, y el carro queda en **mal orden** con su retención hasta que se
repare. Sin fallas, se quita la «inspección pendiente». **Patio → Inspecciones** lista todas, con sus fotos en
miniatura (al tocarlas se ven en grande); las fotos solo se ven con sesión iniciada. Para usarlo en el teléfono, ver
«Usarlo desde un teléfono Android».

## Toneladas-kilómetro

**Reportes → Toneladas-kilómetro** multiplica las toneladas de cada guía cargada (no anulada ni en borrador) por los
kilómetros por vía entre su origen y su destino. Se agrupa por cliente que paga, por origen y destino, por mercancía,
por mes o guía por guía, con rango de fechas, y muestra la participación de cada grupo. Las distancias están en
**Catálogos → Distancias**: basta capturar las de estaciones vecinas, porque el programa suma por la ruta más corta
(Progreso – Cancún = Progreso – Poxilá + Poxilá – Cancún). Una base nueva ya trae las distancias entre terminales; en
una base anterior se cargan con el botón «Cargar distancias entre terminales de Tren Maya». **Solo Poxilá – Progreso
(48.7 km) es un dato publicado; las demás son aproximadas** y deben confirmarse con el área de operación. Las guías
de una ruta sin distancia se cuentan aparte en «Sin distancia capturada».

## Historial de un carro

En **Patio → Historial de un carro** se escribe la inicial y el número (por ejemplo DEMO 1003) y aparece todo lo que
le ha pasado, del hecho más reciente al más antiguo: movimientos (incluidos los programados y simulados, marcados
así), cargas y descargas, colocaciones y liberaciones del cliente, mal orden e inspecciones, retenciones y su
liberación, trenes en los que viajó, guías y cargos. Arriba se ve dónde está ahora, su estado, sus retenciones
activas y cuántos días lleva en la red. También se llega desde la vista gráfica (toca un carro → «Ver su historial»)
y desde el asistente («¿Dónde está DEMO 1003?» → «Ver su historial»). La pestaña que antes se llamaba «Movimientos e
historial» ahora se llama «Movimientos».

## Mapa de la red

**Mapa de la red** (primera sección del menú) muestra un esquema de los tramos y las 5 terminales. Cada terminal tiene
una tarjeta con sus carros, cuántos van cargados, los problemas (retenidos, mal orden, peligrosos; en naranja si hay
retenidos o mal orden) y una barra con la ocupación de sus vías. Al tocarla se abre su patio. Debajo, una tabla con
los mismos números más la permanencia promedio (días desde que llegaron los carros que hoy están ahí) y los carros en
demora; se puede exportar e imprimir. El esquema es aproximado, no a escala. Una estación que no es de la red de
Tren Maya aparece solo en la tabla. Está en `app/red.py`.

## Materiales peligrosos

- **Catálogo de mercancías:** las peligrosas llevan número ONU, nombre de envío, clase de riesgo, riesgo secundario,
  grupo de embalaje y la guía GRE (Guía de Respuesta en Caso de Emergencia). Sin esos datos no se guardan, y una guía
  con una mercancía peligrosa incompleta no se puede emitir.
- **Al formar un tren:** el programa avisa si dos carros peligrosos que no deben ir juntos quedaron contiguos (por ejemplo
  gasolina, clase 3, junto a peróxido, clase 5.1) y si un carro peligroso va junto a la locomotora. Con carros
  incompatibles contiguos el tren **no se puede despachar**: hay que poner un carro sin peligrosos entre ellos.
- **Hoja de emergencia** (Trenes e intercambio): por tren, la posición de cada carro peligroso con su número ONU, clase,
  guía GRE, peso y remitente, lista para imprimir y entregar a la tripulación.
- Los datos de demostración traen gasolina (UN1203), diésel (UN1202), gas LP (UN1075) y peróxido de hidrógeno (UN2014).

La tabla de separación es **simplificada**: no sustituye la NOM ni el reglamento de transporte de materiales
peligrosos aplicables, y debe revisarse con el área de seguridad antes de usarse en operación. Está en
`app/peligrosos.py`.

## Cargar datos reales

- **Catálogos:** en cada pestaña de Catálogos usa «Importar CSV». El primer renglón lleva los nombres de columna.
  Orden sugerido: tramos, estaciones, clientes, vías, ferrocarriles, mercancías. En estaciones, la columna `tramo` lleva el código del tramo (por ejemplo T4). Si un renglón falla, no se importa nada.
- **Códigos de condición de envío:** desde tu copia del directorio:
  `python3 herramientas/importar_condiciones.py directorio.docx`

## Qué se tomó de cada documento

| Documento | Incorporado | Pendiente |
|---|---|---|
| Customer Service | Guías, patrones, colas de retención, pedidos de carros | Rastreo de flota y bajo demanda, detalle de peligrosos, multicarro |
| System Maintenance | Catálogos, vías, puestos, colas, reglas de demora | Perfil completo del ferrocarril, correo, grupos, sincronización de kilómetros |
| Advanced Automation | Tablas de reglas por orden, entrante, intercambio, movimiento, distribución | Lectores AEI, 419/420, auto-movimientos y horarios, itinerarios |
| Reporting | Inventario, maniobras, matutino, estación, intercambios, permanencia | Toneladas-km, car hire, formatos de extracción por ferrocarril, envío programado |
| Utilities & EDI | Correcciones, depuraciones, registro de borrados, reproceso, acuses | Reenvío automático y reportes 824 |
| eBOL | Captura, patrones, verificación, incompletos | Envío 404 y portal para clientes |
| Intermodal | Inventario en tierra, rampa, colas de documentación | Transbordo entre plataformas, avisos, certificado de intercambio |
| Glossary | Términos usados en pantallas y reglas | — |
| Guías EDI 417 y 418 | Validación y generación | Certificación con cada socio |
| REN (usuario y certificación) | Expedientes de tarifa con estados y revisiones | Distribución EDI 460 y certificación Railinc |
| Shipment Conditions | Importador y uso en tarifas | Lógica de grupos y restricciones complejas |

De los cuatro manuales grandes (Customer Service, System Maintenance, Advanced Automation y Reporting) se revisaron
el índice y las secciones principales, no las páginas completas. Conviene que un usuario de RC2 recorra cada módulo y
anote lo que falte.

## Diferencias encontradas en las guías EDI

Confírmalas con el socio antes de certificar:

- El ejemplo 417 declara `SE*31` y contiene 27 segmentos. El 418 declara `SE*40` y contiene 36.
- El ejemplo 418 trae una fecha de 9 dígitos (`202308620`).
- La tabla 417 pide FSAC de 1 a 5 caracteres y su ejemplo usa 6.
- El ejemplo completo 417 lleva un separador de más antes del tipo de carro (queda en N725 en vez de N724).
- La guía 418 solo documenta el estado de equipo `W` (vacío con flete). El programa usa `L` y `E` para cargado y
  vacío y lo marca como aviso.

## Límites importantes

- **No transmite nada.** Los EDI salientes son archivos de prueba (ISA15 = T). No hay conexión VAN, FTP ni AS2.
- No genera 404, 410, 424, 426 ni 824: faltan sus guías de implementación.
- No incluye car hire ni TRAIN II, factura fiscal ni lectores AEI. El asistente de IA es opcional y viene apagado.
- No sustituye señalización, enclavamientos ni las autorizaciones de circulación y maniobra.
- Es un prototipo: usa SQLite y un solo servidor. Tiene HTTPS opcional, sesiones guardadas y segundo factor, pero
  faltan PostgreSQL y una revisión de seguridad independiente antes de producción. El diseño objetivo sigue siendo React, FastAPI y PostgreSQL/PostGIS.

## Antes de usarlo institucionalmente

Los manuales TMS traen derechos reservados de GE Transportation y condiciones de licencia y confidencialidad; el
directorio de condiciones y la documentación REN son de Railinc, y las guías 417/418 son de CN. Este programa tiene
código, pantallas y textos propios y no copia sus manuales, pero el área jurídica debe confirmar que pueden usarse
como referencia para construir un sustituto.

## Pruebas

Solo para desarrollo. La primera vez crea un entorno aparte con pytest:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-pruebas.txt
```

Después, para correrlas:

```
.venv/bin/python -m pytest
```
