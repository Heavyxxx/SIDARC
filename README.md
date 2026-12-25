# SIDARC

Sistema Integral Digital Académico Rosario Castellanos.

**Propuesta estudiantil. No es un sistema oficial de la UNRC.** Todos los datos son ficticios.

## Abrirlo desde cero (PowerShell)

Requisitos: Python 3.12 o posterior y Git.

```powershell
cd "$env:USERPROFILE\OneDrive\Escritorio\SIDARC"

# Entorno virtual fuera de OneDrive
py -3.13 -m venv "$env:LOCALAPPDATA\SIDARC\venv"
$py = "$env:LOCALAPPDATA\SIDARC\venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt

# Solo si no existe .env: crearlo y poner una clave propia en SECRET_KEY
if (-not (Test-Path .env)) { Copy-Item .env.example .env; notepad .env }

& $py manage.py migrate
& $py manage.py sembrar_datos --reiniciar   # borra la base y la regenera
& $py manage.py runserver
```

Abre <http://127.0.0.1:8000/>. Se detiene con `Ctrl+C`.

## Cuentas de demostración

Contraseña de las tres: `Sidarc-Demo-2027` (o la de `DEMO_PASSWORD` en `.env`).

| Rol | Correo | Qué muestra |
|---|---|---|
| Alumno | `alumno@example.com` | Ciencias de Datos para Negocios, Gustavo A. Madero, 4.º semestre; debe una materia, para mostrar recursamiento y extraordinario |
| Docente | `docente@example.com` | Grupos en Gustavo A. Madero |
| Control escolar | `escolar@example.com` | Gustavo A. Madero y Licenciaturas a Distancia; puede editar parámetros |

En el login hay **entrada rápida** sin contraseña a las tres. Se controla con `ACCESO_DEMO`: en tu equipo viene activa; publicado, solo si vale `1`. Con `0` se quitan la entrada rápida y los botones para rellenar o reiniciar calificaciones.

Las demás cuentas sintéticas no tienen contraseña utilizable.

## Qué se puede hacer

- **Alumno:** inicio, horario, calificaciones del semestre, kárdex, mapa del plan, documentos en PDF y perfil con datos de emergencia.
- **Inscripciones por fechas:** reinscripción con recursamiento y comprobante, extraordinarios, cursos intersemestrales e inglés. Cada una se abre solo en su periodo.
- **Movimientos escolares:** el alumno pide cambio de grupo, turno, unidad académica, modalidad o carrera, recursamiento total, baja temporal, reincorporación o baja definitiva; control escolar aprueba o rechaza y el cambio llega a la reinscripción. Los grupos de destino son ficticios y se siembran para los semestres 4 y 5.
- **Docente:** grupos, listas, asistencia, calificaciones (a mano, pegadas o desde un archivo de Excel o CSV), actas, correcciones y las listas del periodo siguiente.
- **Control escolar:** además de sus apartados, abre y cierra las convocatorias de sus unidades.
- **Calificación final sin decimales:** desde .6 sube y con .5 o menos baja (editable en Parámetros).
- **Docente:** grupos, listas, asistencia, captura y cierre de actas, actas en PDF, seguimiento, correcciones, horario, calendario, avisos y perfil.
- **Control escolar:** alumnos y expedientes, docentes, grupos y cupos, solicitudes, correcciones, calendario, avisos, reportes, bitácora y parámetros.

## Publicarlo en internet (GitHub y Render)

El proyecto ya trae lo necesario: `render.yaml`, `build.sh`, `.python-version`, gunicorn y WhiteNoise.

**1. Subirlo a GitHub.** Crea en GitHub un repositorio vacío (sin README ni .gitignore) y ejecuta, con tu usuario:

```powershell
git remote add origin https://github.com/TU-USUARIO/sidarc.git
git push -u origin main
```

Usa `git push`, no arrastres la carpeta a la página de GitHub: así se subiría tu `.env`.

**2. Crear el sitio en Render.** Entra a <https://dashboard.render.com>, elige **New > Blueprint** (no "Web Service"), conecta el repositorio y confirma. Render lee `render.yaml`, genera la clave secreta y construye todo. No hay que escribir variables.

Cuando termine, la dirección `https://….onrender.com` se abre desde cualquier celular o computadora.

Si prefieres crearlo como **Web Service** a mano: lenguaje Python 3, Build Command `bash build.sh`, Start Command `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120`, y las variables que aparecen en `render.yaml` (en `SECRET_KEY` usa **Generate**).

### Lo que hay que saber del plan gratis

- Tras 15 minutos sin visitas se apaga; la siguiente tarda alrededor de un minuto. Antes de presentar, ábrelo unos minutos antes.
- Al apagarse, reiniciarse o volver a publicar, **los datos regresan a como se construyeron**: lo que capturaste en línea se borra. Para una demo conviene; para uso real haría falta una base PostgreSQL.
- Con `ACCESO_DEMO=1`, quien tenga el enlace puede entrar con cualquier rol, también control escolar. Todos los datos son ficticios. Para cerrarlo, pon `0` en Render > Environment y cambia `DEMO_PASSWORD`, porque la de este archivo es pública (surte efecto al volver a construir).
- Para publicar un cambio: `git push`. Render reconstruye solo.

## Guion rápido para la demo

0. Entra como alumno, abre **Inscripciones**, confirma la reinscripción y descarga el comprobante. Como docente, en **Mis grupos > Próximo periodo** (GAM-501) ya aparece.
1. Entra como docente, abre **Mis grupos > GAM-401 > Calificaciones**.
2. Descarga la plantilla de Excel, llénala y súbela (o teclea), guarda y cierra el acta.
3. Entra como alumno: la calificación ya está en **Calificaciones** y en el **Kárdex**, con el promedio recalculado.
4. Como docente, pide una corrección; como control escolar, apruébala en **Correcciones**.

Para dejar todo como al principio: `manage.py sembrar_datos --reiniciar`.

## Pruebas y verificación

```powershell
$py = "$env:LOCALAPPDATA\SIDARC\venv\Scripts\python.exe"
& $py manage.py test pruebas
& $py manage.py verificar_datos
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `config/` | Configuración y rutas |
| `cuentas/` | Usuario propio, perfiles, acceso y permisos |
| `institucion/` | Unidades, turnos, aulas, parámetros, bitácora, sembrado |
| `oferta/` | Licenciaturas, planes, periodos, grupos, horarios |
| `trayectoria/` | Inscripciones, asistencia, calificaciones, promedio y avance |
| `tramites/` | Movimientos, documentos, avisos |
| `alumno/`, `docente/`, `escolar/` | Los tres entornos |
| `plantillas/`, `estaticos/` | Diseño, fuentes (licencia OFL) e ilustración |
| `pruebas/` | Pruebas |
| `docs/`, `referencia/` | Investigación e imagen de referencia |

La base queda en `%LOCALAPPDATA%\SIDARC\db.sqlite3` cuando el proyecto está en OneDrive.

## Datos y supuestos

- La demo usa una fecha simulada (`FECHA_SIMULADA`, 16 de diciembre de 2026) porque hoy es receso y no habría clases que mostrar. Déjala vacía para usar la fecha real.
- Solo el plan de Ciencias de Datos para Negocios es real. Los de Tecnologías de la Información y Mercadotecnia son de ejemplo.
- Es supuesto de la demo: qué carreras y turnos hay en cada unidad, las fechas de 2023 a 2025 y el fin de 2027-1.
- En híbrida el docente captura la final, o su evaluación (70%) y el problema prototípico (30%); a distancia son tres módulos.
- Menos de 80% de asistencia registrada impide acreditar (se puede desactivar en Parámetros). Ver `docs/INVESTIGACION_UNRC.md`, sección 11.
- Lo POR CONFIRMAR de evaluación se edita en Control escolar > Parámetros.
- No usa Patria: los títulos van en Lora y el texto en Inter.
