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
| Alumno | `alumno@example.com` | Ciencias de Datos para Negocios, Gustavo A. Madero, 4.º semestre |
| Docente | `docente@example.com` | Grupos en Gustavo A. Madero |
| Control escolar | `escolar@example.com` | Gustavo A. Madero y Licenciaturas a Distancia; puede editar parámetros |

En el login hay **entrada rápida** sin contraseña a las tres. Solo existe con `DEBUG=1` y se quita con `ACCESO_DEMO=0` en `.env`.

Las demás cuentas sintéticas no tienen contraseña utilizable.

## Qué se puede hacer

- **Alumno:** inicio, horario semanal, calificaciones del semestre, kárdex, mapa del plan y perfil con datos de emergencia.
- **Docente:** grupos, lista (descargable para Excel), asistencia, captura y cierre de actas, solicitud de correcciones, horario y avisos.
- **Control escolar:** resumen de sus unidades, resolución de correcciones y parámetros académicos.

## Guion rápido para la demo

1. Entra como docente, abre **Mis grupos > GAM-401 > Calificaciones**.
2. Pega una columna desde Excel (o teclea), guarda y cierra el acta.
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
- No usa Patria: los títulos van en Noto Serif.
