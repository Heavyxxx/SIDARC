"""Lee calificaciones desde Excel (.xlsx) o CSV. Solo interpreta: nada se guarda hasta que el docente lo pida."""
import csv
import io
import re
import unicodedata
import zipfile

from django.core.exceptions import ValidationError
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

MAX_BYTES = 1024 * 1024
MAX_FILAS = 500
MAX_COLUMNAS = 30


def normalizar(texto):
    """'Evaluación del docente (70%)' -> 'evaluacion del docente'."""
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"\(.*?\)|[^a-z0-9 ]", " ", texto).split())


def _celda(valor):
    if valor is None:
        return ""
    if isinstance(valor, float):
        valor = f"{valor:.2f}".rstrip("0").rstrip(".")
    return str(valor).strip()


def _de_excel(datos):
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > 20 * MAX_BYTES:
                raise ValidationError("El archivo es demasiado grande por dentro.")
        libro = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
        hoja = libro.worksheets[0]
        filas = [[_celda(c) for c in fila]
                 for fila in hoja.iter_rows(max_row=MAX_FILAS, max_col=MAX_COLUMNAS, values_only=True)]
        libro.close()
    except ValidationError:
        raise
    except Exception:  # un archivo dañado puede fallar de muchas maneras
        raise ValidationError("No pude abrir ese Excel. Guárdalo como .xlsx o como CSV e inténtalo otra vez.")
    return filas


def _de_csv(datos):
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = datos.decode("latin-1")  # así exporta Excel en muchas computadoras
    if "\0" in texto:
        raise ValidationError("Ese archivo no parece un CSV.")
    primera = next((r for r in texto.splitlines() if r.strip()), "")
    separador = max(",;\t", key=primera.count)
    try:
        return [[c.strip() for c in fila[:MAX_COLUMNAS]]
                for _, fila in zip(range(MAX_FILAS), csv.reader(io.StringIO(texto), delimiter=separador))]
    except csv.Error:
        raise ValidationError("No pude leer ese CSV.")


def leer(archivo):
    nombre = archivo.name.lower()
    if not nombre.endswith((".xlsx", ".csv", ".txt")):
        raise ValidationError("Sube un archivo de Excel (.xlsx) o CSV. Si es .xls, guárdalo como .xlsx.")
    if archivo.size > MAX_BYTES:
        raise ValidationError("El archivo pesa más de 1 MB.")
    datos = archivo.read()
    filas = _de_excel(datos) if nombre.endswith(".xlsx") else _de_csv(datos)
    filas = [f for f in filas if any(f)]
    if not filas:
        raise ValidationError("El archivo está vacío.")
    return filas


def _alias(rubro, unico):
    n = normalizar(rubro.nombre)
    if unico:
        return {n, "final", "calificacion", "cal final", "promedio", "promedio final"}
    if n.startswith("modulo"):
        return {n, f"m{n[-1]}", f"mod {n[-1]}", f"mod{n[-1]}"}
    if "prototipico" in n:
        return {n, "pp", "prototipico", "problema", "proyecto"}
    return {n, "evaluacion", "evaluacion docente", "docente", "et"}


def interpretar(filas, personas, rubros):
    """`personas` es [(id de inscripción, matrícula, nombre completo)].
    Devuelve ({id: (valores por rubro, np)}, renglones sin alumno, explicación de las columnas)."""
    columnas, col_np, col_matricula, col_nombre, inicio = {}, None, None, None, 0
    for n, fila in enumerate(filas[:10]):  # la cabecera puede venir después de un título
        nombres = [normalizar(c) for c in fila]
        halladas = {}
        for r in rubros:
            validos = _alias(r, len(rubros) == 1)
            j = next((j for j, c in enumerate(nombres) if c in validos and j not in halladas.values()), None)
            if j is not None:
                halladas[r.pk] = j
        clave = next((j for j, c in enumerate(nombres) if c in ("matricula", "boleta", "no de control")), None)
        persona = next((j for j, c in enumerate(nombres) if c in ("nombre", "alumno", "nombre del alumno")), None)
        if halladas or clave is not None:
            columnas, col_matricula, col_nombre, inicio = halladas, clave, persona, n + 1
            col_np = next((j for j, c in enumerate(nombres) if c in ("np", "no presento")), None)
            break
    if inicio and columnas and len(columnas) != len(rubros):
        faltan = ", ".join(r.nombre for r in rubros if r.pk not in columnas)
        raise ValidationError(f"Al archivo le falta la columna: {faltan}. Usa la plantilla para no fallar.")

    por_matricula = {m.upper(): i for i, m, _ in personas}
    por_nombre = {}
    for i, _, nombre in personas:
        llave = " ".join(sorted(normalizar(nombre).split()))
        por_nombre[llave] = None if llave in por_nombre else i  # homónimos: mejor no adivinar

    leidas, sueltas, en_blanco = {}, [], 0
    for numero, fila in enumerate(filas[inicio:], start=inicio + 1):
        def en(j):
            return fila[j].strip() if j is not None and j < len(fila) else ""

        j_clave = next((j for j, c in enumerate(fila) if c.strip().upper() in por_matricula), col_matricula)
        inscripcion = por_matricula.get(en(j_clave).upper())
        if inscripcion is None and not en(col_matricula):
            candidatos = [en(col_nombre)] if col_nombre is not None else fila
            for texto in candidatos:
                inscripcion = por_nombre.get(" ".join(sorted(normalizar(texto).split())))
                if inscripcion:
                    break
        if inscripcion is None:
            sueltas.append(f"Renglón {numero}: {' · '.join(c for c in fila if c)[:70]}")
            continue
        if columnas:
            valores = {pk: en(j) for pk, j in columnas.items()}
        else:  # sin cabecera: los números que siguen a la matrícula, en orden
            resto = [c.strip() for c in fila[(j_clave or 0) + 1:]
                     if re.fullmatch(r"\s*(\d+([.,]\d+)?|NP)\s*", c, re.IGNORECASE)]
            valores = {r.pk: (resto[k] if k < len(resto) else "") for k, r in enumerate(rubros)}
        np = en(col_np).lower() in ("x", "si", "sí", "np", "1") or any(v.upper() == "NP" for v in valores.values())
        if not np and not any(valores.values()):
            en_blanco += 1
            continue  # renglón sin calificación: no toca lo que ya hay
        if inscripcion in leidas:
            sueltas.append(f"Renglón {numero}: alumno repetido, usé el último")
        leidas[inscripcion] = ({pk: "" if np else v.replace(",", ".") for pk, v in valores.items()}, np)
    if not leidas and en_blanco:  # el archivo está bien: solo falta llenarlo
        columnas_texto = " y ".join(f"«{r.nombre}»" for r in rubros) if len(rubros) < 3 else "de cada módulo"
        raise ValidationError(f"Encontré a {en_blanco} alumnos, pero sin calificaciones. "
                              f"Llena {'la columna' if len(rubros) == 1 else 'las columnas'} {columnas_texto}.",
                              code="vacio")
    return leidas, sueltas


def _seguro(texto):
    return f"'{texto}" if str(texto)[:1] in "=+-@" else texto


def plantilla(grupo, rubros, filas, maximo):
    """Excel listo para llenar. `filas` es [(matrícula, nombre, [valores], np)]."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Calificaciones"
    cabecera = ["Matrícula", "Nombre"] + [r.nombre for r in rubros] + ["NP"]
    hoja.append(cabecera)
    for matricula, nombre, valores, np in filas:
        hoja.append([matricula, _seguro(nombre)] + [float(v) if v else None for v in valores] + ["X" if np else None])
    raya = Border(bottom=Side(style="thin", color="E8DBCD"))
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FBF3EA")
        celda.fill = PatternFill("solid", fgColor="4F001B")
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    hoja.row_dimensions[1].height = 30
    for fila in hoja.iter_rows(min_row=2):
        for j, celda in enumerate(fila):
            celda.border = raya
            if j >= 2:
                celda.alignment = Alignment(horizontal="center")
                celda.fill = PatternFill("solid", fgColor="FBF3EA")
    hoja.column_dimensions["A"].width = 18
    hoja.column_dimensions["B"].width = 38
    for j in range(len(rubros) + 1):
        hoja.column_dimensions["CDEFGH"[j]].width = 8 if j == len(rubros) else 22
    hoja.freeze_panes = "C2"
    if filas:
        regla = DataValidation(type="decimal", operator="between", formula1="0", formula2=str(maximo), allow_blank=True)
        regla.error, regla.errorTitle = f"Escribe un número de 0 a {maximo}.", "Calificación fuera de escala"
        regla.showErrorMessage = True
        hoja.add_data_validation(regla)
        regla.add(f"C2:{'CDEFGH'[len(rubros) - 1]}{len(filas) + 1}")
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
