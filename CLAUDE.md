# SIDARC

**Sistema Integral Digital Académico Rosario Castellanos.** Sistema de administración escolar para la Universidad Nacional Rosario Castellanos (UNRC, México), en la línea del SAES del IPN y el SIAE de la UNAM.

Es una propuesta estudiantil que se quiere presentar a la universidad. Se construye desde cero; el antecedente es una maqueta llamada ALMA 1.4.

Lee `docs/INVESTIGACION_UNRC.md` antes de modelar datos o escribir reglas de negocio. Ahí están las sedes, turnos, plan de estudios, calendario y reglas reales, con su fuente.

## Cómo trabajar conmigo

- Háblame en español y explica las decisiones en palabras sencillas.
- Trabaja por fases. Al terminar cada una: corre las pruebas, dime cómo verla en el navegador y espera mi visto bueno.
- Si una regla de la universidad no está en la investigación, no la inventes: hazla configurable, márcala `POR CONFIRMAR` y avísame.
- No digas que algo funciona sin haberlo ejecutado.
- Nada de botones muertos: si una función no está lista, no la muestres.

## Tecnología

- Python 3.12 o posterior y Django 5.2 LTS, con plantillas de Django. Sin React ni otro framework de frontend.
- SQLite en desarrollo. No uses funciones exclusivas de SQLite, para poder pasar a PostgreSQL.
- CSS propio con variables y JavaScript solo donde haga falta. HTMX si evita recargar páginas.
- Faker (`es_MX`) para datos sintéticos y ReportLab para PDF (se instala fácil en Windows).
- Fuentes e iconos guardados en el proyecto, sin depender de CDN: la demo debe funcionar sin internet.
- Entorno: Windows y Visual Studio Code. Da los comandos para PowerShell.

## Roles

Un solo login. El sistema detecta el rol y manda a cada persona a su propio entorno.

| Rol | Ruta | Qué hace |
|---|---|---|
| Alumno | `/alumno/` | Inicio, horario, kárdex, calificaciones del semestre, reinscripción, movimientos escolares, documentos, perfil y datos de emergencia |
| Docente | `/docente/` | Inicio, mis grupos, listas, asistencia, captura de calificaciones, horario, avisos a sus grupos |
| Control escolar | `/escolar/` | Alumnos, docentes, grupos y cupos, periodos, resolución de movimientos, correcciones de calificación, reportes |

Los tres comparten componentes y diseño, pero cada uno tiene su menú, su página de inicio y un acento de color propio.

**Permisos, siempre validados en el servidor:**

- Un alumno solo ve lo suyo, aunque cambie el número en la URL.
- Un docente solo ve los grupos que imparte.
- Control escolar solo ve las unidades académicas que tiene asignadas.
- Los datos médicos los ven el propio alumno y el personal de control escolar con un permiso específico. Nunca los docentes.

## Modelo de datos (punto de partida)

- **Institución:** `UnidadAcademica`, `Turno` (por unidad, porque los horarios cambian según la sede), `Modalidad`, `Aula`
- **Oferta:** `Licenciatura`, `PlanEstudios`, `Asignatura` (UCA), `OfertaAcademica` (licenciatura + unidad + modalidad + turno)
- **Operación:** `Periodo` (2026-2, 2027-1), `EventoCalendario`, `Grupo`, `SesionHorario` (día, hora, presencial o en línea, aula)
- **Personas:** `Usuario` (modelo propio desde la primera migración), `Alumno`, `Docente`, `PersonalEscolar`
- **Trayectoria:** `InscripcionPeriodo`, `InscripcionAsignatura`, `Asistencia`, `Calificacion`, `CorreccionCalificacion`
- **Trámites:** `MovimientoEscolar`, `Documento`, `Aviso`
- **Control:** `Bitacora` (quién, cuándo, qué cambió, valor anterior, valor nuevo) y `ParametroAcademico`

El promedio, los créditos y el avance **se calculan** desde las calificaciones. Nunca se escriben a mano en una plantilla: en ALMA dos pantallas mostraban promedios distintos.

El avance se calcula como créditos acreditados entre créditos totales del plan, no por semestres.

## Flujo principal

Es lo que se va a demostrar y tiene que quedar impecable:

1. El alumno se reinscribe y obtiene su comprobante.
2. Aparece en la lista del docente.
3. El docente captura la calificación, primero como borrador, y luego cierra el acta.
4. La calificación aparece en el kárdex y el promedio se recalcula.
5. Si hubo un error, el docente solicita una corrección, control escolar la resuelve y queda en la bitácora.

## Datos sintéticos

- Comando `python manage.py sembrar_datos`, con semilla fija para que siempre genere lo mismo, y opción para borrar y regenerar.
- Tamaño inicial: 4 unidades académicas, 3 licenciaturas, unos 40 docentes y 600 alumnos en distintos semestres.
- Carga completo y con sus claves reales el plan de Ciencias de Datos para Negocios. Para las otras licenciaturas usa asignaturas marcadas como de ejemplo hasta tener sus planes.
- Coherencia obligatoria: ningún docente, grupo o aula con dos clases a la misma hora; nadie rebasa el cupo; las calificaciones pasadas corresponden a periodos cerrados; hay alumnos regulares, con adeudos, inactivos y en baja temporal.
- Nombres, CURP, correos, teléfonos y matrículas inventados. Correos con dominio `example.com`. La CURP debe ser visiblemente falsa.
- Tres cuentas de demostración, una por rol, descritas en el `README.md`.

## Diseño

**Problema a resolver:** ALMA se sentía plano porque todas las pantallas eran iguales y estáticas. SIDARC debe sentirse como un producto terminado.

- **Colores institucionales:** guinda `#9F2241`, dorado `#BC955C`, verde `#235B4E`. El guinda manda y el dorado acentúa. Agrega neutros cálidos y colores de estado que se distingan del guinda: un botón guinda no debe confundirse con un error.
- **Tipografía:** Patria para títulos si la conseguimos legalmente; si no, Noto Serif. Noto Sans para el texto.
- **Login:** a pantalla dividida, con la ilustración de Rosario pintando el mural (`rosario6.jpg` de ALMA) de un lado y el formulario sobre fondo sólido del otro. La ilustración no debe estorbar la lectura.
- **Navegación:** menú lateral en computadora, barra inferior en celular. Sin la foto de encabezado que ALMA repetía en cada pantalla.
- **Inicio del alumno:** responde "¿qué tengo hoy?": próxima clase, si es presencial o en línea, pendientes, fechas cercanas y avisos.
- **Inicio del docente:** clases del día, actas por cerrar y alumnos en riesgo por inasistencia.
- **Detalle propio:** patrones geométricos basados en flores y bordados, usados con medida en el login, los encabezados y los estados vacíos.
- Sin emojis como iconos, sin degradados genéricos y sin tarjetas idénticas repetidas.
- Diseña los estados vacío, cargando, error y éxito. Usa mensajes en pantalla, nunca `alert()`.
- Modo claro y oscuro. Diseño adaptable desde 360 px. Contraste AA, foco visible y uso completo con teclado.

**Imagotipo de la UNRC:** no lo deformes, no le cambies colores ni le pongas sombras. SIDARC lleva su propio logotipo tipográfico, para no hacerse pasar por un sistema oficial.

## Seguridad

- Contraseñas con el sistema de Django, nunca en texto plano ni en JavaScript.
- Formularios por POST con CSRF. En ALMA la contraseña terminaba en la URL.
- Límite de intentos de acceso, cierre de sesión por inactividad y mensaje de error que no revele si el usuario existe.
- `SECRET_KEY` y credenciales en `.env`, fuera de Git.
- Toda modificación de una calificación queda en la bitácora.

## Límites

- **Solo datos ficticios.** Nunca datos reales de alumnos o docentes, ni credenciales reales de la UNRC.
- No te conectes al sistema real de la universidad ni extraigas nada que requiera iniciar sesión.
- Pie de página en todas las pantallas: "Propuesta estudiantil. No es un sistema oficial de la UNRC".
- Todo PDF lleva la marca visible "SIMULACIÓN, SIN VALIDEZ OFICIAL", sin firmas, sellos ni hologramas que imiten los reales.

## De ALMA 1.4

Úsalo solo como referencia de qué módulos se pensaron. No copies su código.

- **Se rescata:** la ilustración `rosario6.jpg`, la idea de los módulos y el guinda.
- **No se copia:** cualquier otra imagen de la carpeta `login`, el CSV, el PDF de comprobante ni los pies de página, que decían "Universidad Nacional de Río Cuarto".

## Fases

1. **Cimientos:** proyecto, modelos, datos sintéticos, login con tres roles y la página de inicio de cada uno con datos reales de la base.
2. **Alumno:** horario, kárdex, calificaciones y perfil.
3. **Docente:** grupos, listas, asistencia, captura y cierre de actas.
4. **Control escolar:** alumnos, grupos, periodos y correcciones.
5. **Trámites:** reinscripción, movimientos escolares y PDF.
6. **Pulido:** accesibilidad, celular, pruebas de permisos y guion de la demo.

## Terminado significa

- Las pruebas pasan, incluidas las de permisos entre roles.
- Se revisó en 1366 px y en 390 px, en modo claro y oscuro, sin elementos encimados ni desplazamiento horizontal.
- Los números coinciden en todas las pantallas.
- No hay errores en la consola del navegador ni enlaces rotos.
