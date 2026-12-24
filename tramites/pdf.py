"""Diseño de todos los PDF de SIDARC. Cada página lleva la marca de simulación; sin firmas ni sellos."""
import io
from functools import lru_cache

from django.utils.text import slugify
from xml.sax.saxutils import escape

from django.contrib.staticfiles import finders
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VINO = colors.HexColor("#4f001b")
ORO = colors.HexColor("#d9b67f")
ORO_HONDO = colors.HexColor("#8a6425")
CREMA = colors.HexColor("#fbf3ea")
HUESO = colors.HexColor("#fbf7f1")
LINEA = colors.HexColor("#e8dbcd")
TINTA = colors.HexColor("#2a0711")
TENUE = colors.HexColor("#6f5359")
MARCA = "SIMULACIÓN, SIN VALIDEZ OFICIAL"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
MARGEN = 18 * mm
CABEZA = 34 * mm


@lru_cache(maxsize=None)
def _fuentes():
    """Las mismas letras de la interfaz, incrustadas en el archivo."""
    for nombre, archivo in (("Lora", "lora-latin-500-normal"), ("Inter", "inter-latin-400-normal"),
                            ("InterSemi", "inter-latin-600-normal"), ("InterBold", "inter-latin-700-normal")):
        pdfmetrics.registerFont(TTFont(nombre, finders.find(f"fuentes/{archivo}.ttf")))
    pdfmetrics.registerFontFamily("Inter", normal="Inter", bold="InterBold", italic="Inter", boldItalic="InterBold")


def _estilo(nombre, fuente="Inter", tam=9.5, alto=None, color=TINTA, **extra):
    return ParagraphStyle(nombre, fontName=fuente, fontSize=tam, leading=alto or tam * 1.45, textColor=color, **extra)


TITULO = _estilo("titulo", "Lora", 23, 28, VINO)
TEXTO = _estilo("texto", tam=10, alto=16.5)
ROTULO = _estilo("rotulo", "InterSemi", 7.5, 10, TENUE)
DATO = _estilo("dato", "InterSemi", 9.5, 13)
SUB = _estilo("sub", "Lora", 12.5, 16, VINO)
CIFRA = _estilo("cifra", "Lora", 19, 23, VINO, alignment=TA_CENTER)
CIFRA_R = _estilo("cifra_r", "Inter", 7.5, 10, TENUE, alignment=TA_CENTER)
CELDA = _estilo("celda", tam=8.6, alto=11.5)
CELDA_N = _estilo("celda_n", tam=8.6, alto=11.5, alignment=TA_RIGHT)
CABECERA = _estilo("cabecera", "InterSemi", 7.5, 10, VINO)
CABECERA_N = _estilo("cabecera_n", "InterSemi", 7.5, 10, VINO, alignment=TA_RIGHT)
CLASE = _estilo("clase", "InterSemi", 7.8, 10)


def fecha_larga(fecha):
    return f"{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"


def nombre_archivo(*partes):
    """Nombre legible y sin caracteres raros: SIDARC-Historial-academico-MATRICULA.pdf"""
    primero, *resto = [str(x) for x in partes if x]
    return "-".join(["SIDARC", slugify(primero).capitalize(), *(slugify(x).upper() for x in resto)]) + ".pdf"


def semana_pdf(sesiones, detalle):
    """Bloque de horario semanal a partir de sesiones; `detalle(sesion)` es la segunda línea."""
    nombres = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    horas = sorted({(s.hora_inicio, s.hora_fin) for s in sesiones})
    filas = [(f"{a:%H:%M} {b:%H:%M}", [[(str(s.grupo.asignatura), detalle(s)) for s in sesiones
                                       if s.dia == n and (s.hora_inicio, s.hora_fin) == (a, b)]
                                      for n in range(6)]) for a, b in horas]
    return ("semana", nombres, filas)


def _p(texto, estilo):
    return Paragraph(escape("" if texto is None else str(texto)), estilo)


def _bordado(lienzo, x, y, ancho):
    """La cenefa de rombos que se usa en la interfaz."""
    paso = 4.2 * mm
    for n in range(int(ancho // paso)):
        cx = x + n * paso + paso / 2
        lado = 1.15 * mm if n % 2 == 0 else .6 * mm
        lienzo.setFillColor(ORO if n % 2 == 0 else VINO)
        camino = lienzo.beginPath()
        camino.moveTo(cx - lado, y)
        camino.lineTo(cx, y + lado)
        camino.lineTo(cx + lado, y)
        camino.lineTo(cx, y - lado)
        camino.close()
        lienzo.drawPath(camino, stroke=0, fill=1)


def _numerado(folio, fecha):
    """Encabezado, marca y pie; espera al final para saber el total de páginas."""

    class Lienzo(Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._paginas = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas)
            for estado in self._paginas:
                self.__dict__.update(estado)
                self._vestir(total)
                super().showPage()
            super().save()

        def _vestir(self, total):
            ancho, alto = self._pagesize
            self.saveState()
            # marca al agua: el emblema y la leyenda, muy tenues, encima de todo
            self.setFillAlpha(.028)
            lado = 105 * mm
            self.drawImage(finders.find("img/logo/emblema-guinda.png"), (ancho - lado) / 2, (alto - lado) / 2 - 8 * mm,
                           width=lado, height=lado, mask="auto", preserveAspectRatio=True)
            self.translate(ancho / 2, alto / 2 - 8 * mm)
            self.rotate(32)
            self.setFillColor(VINO)
            self.setFillAlpha(.042)
            self.setFont("InterBold", 30)
            self.drawCentredString(0, 0, MARCA)
            self.restoreState()

            self.saveState()
            self.setFillColor(VINO)
            self.rect(0, alto - CABEZA, ancho, CABEZA, stroke=0, fill=1)
            self.drawImage(finders.find("img/logo/emblema-claro.png"), MARGEN, alto - CABEZA + 6 * mm,
                           width=22 * mm, height=22 * mm, mask="auto", preserveAspectRatio=True)
            x = MARGEN + 27 * mm
            self.setFillColor(CREMA)
            self.setFont("Lora", 19)
            self.drawString(x, alto - 17 * mm, "SIDARC", charSpace=4)
            self.setFillColor(ORO)
            self.setFont("Inter", 7.5)
            self.drawString(x, alto - 23 * mm, "Sistema Integral Digital Académico Rosario Castellanos")
            self.setFont("InterSemi", 7.2)
            largo = self.stringWidth(MARCA, "InterSemi", 7.2) + 8 * mm
            self.setStrokeColor(ORO)
            self.setLineWidth(.7)
            self.roundRect(ancho - MARGEN - largo, alto - 20.5 * mm, largo, 7 * mm, 3.5 * mm, stroke=1, fill=0)
            self.drawCentredString(ancho - MARGEN - largo / 2, alto - 18 * mm, MARCA)
            _bordado(self, MARGEN, alto - CABEZA - 3.2 * mm, ancho - 2 * MARGEN)

            self.setStrokeColor(LINEA)
            self.setLineWidth(.6)
            self.line(MARGEN, 19 * mm, ancho - MARGEN, 19 * mm)
            self.setFillColor(TINTA)
            self.setFont("InterSemi", 7.5)
            self.drawString(MARGEN, 14 * mm, f"Folio {folio}")
            self.setFillColor(TENUE)
            self.setFont("Inter", 7.5)
            self.drawString(MARGEN, 10 * mm, "Propuesta estudiantil. No es un sistema oficial de la UNRC. Datos ficticios.")
            self.drawRightString(ancho - MARGEN, 14 * mm, f"Emitido el {fecha_larga(fecha)}")
            self.drawRightString(ancho - MARGEN, 10 * mm, f"Página {self._pageNumber} de {total}")
            self.restoreState()

    return Lienzo


def _ficha(datos, ancho, columnas=3):
    celdas = [[_p(rotulo, ROTULO), _p(valor, DATO)] for rotulo, valor in datos]
    celdas += [""] * (-len(celdas) % columnas)
    filas = [celdas[i:i + columnas] for i in range(0, len(celdas), columnas)]
    tabla = Table(filas, colWidths=[ancho / columnas] * columnas)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), HUESO), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEABOVE", (0, 0), (-1, 0), 1.4, ORO), ("LINEBELOW", (0, -1), (-1, -1), .6, LINEA),
        ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm), ("TOPPADDING", (0, 0), (-1, -1), 2.2 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2 * mm),
    ]))
    return tabla


def _cifras(pares, ancho):
    tabla = Table([[[_p(v, CIFRA), _p(e, CIFRA_R)] for v, e in pares]], colWidths=[ancho / len(pares)] * len(pares))
    tabla.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), .6, LINEA), ("LINEBEFORE", (1, 0), (-1, -1), .6, LINEA),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ]))
    return tabla


def _tabla(filas, anchos, numericas, ancho):
    """La primera fila es la cabecera; los anchos son proporciones."""
    datos = [[_p(c, (CABECERA_N if j in numericas else CABECERA) if i == 0 else (CELDA_N if j in numericas else CELDA))
              for j, c in enumerate(fila)] for i, fila in enumerate(filas)]
    tabla = Table(datos, colWidths=[ancho * a / sum(anchos) for a in anchos], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CREMA), ("LINEBELOW", (0, 0), (-1, 0), 1, VINO),
        ("LINEBELOW", (0, 1), (-1, -1), .4, LINEA), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.3 * mm),
    ]))
    return tabla


def _semana(dias, filas, ancho):
    """`filas` es [(hora, [[(materia, detalle), ...] por día])]."""
    hora = 18 * mm
    datos = [[""] + [_p(d, _estilo("dia", "Lora", 10, 13, VINO, alignment=TA_CENTER)) for d in dias]]
    estilos = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1, VINO),
               ("LINEBELOW", (0, 1), (-1, -1), .5, LINEA), ("LINEBEFORE", (1, 0), (-1, -1), 3, colors.white),
               ("TOPPADDING", (0, 1), (-1, -1), 2.5 * mm), ("BOTTOMPADDING", (0, 1), (-1, -1), 2.5 * mm)]
    for i, (etiqueta, celdas) in enumerate(filas, start=1):
        fila = [_p(etiqueta, CABECERA)]
        for j, clases in enumerate(celdas, start=1):
            bloque = []
            for materia, detalle in clases:
                bloque += [_p(materia, CLASE), _p(detalle, ROTULO)]
            fila.append(bloque or "")
            if clases:
                estilos.append(("BACKGROUND", (j, i), (j, i), CREMA))
        datos.append(fila)
    tabla = Table(datos, colWidths=[hora] + [(ancho - hora) / len(dias)] * len(dias), repeatRows=1)
    tabla.setStyle(TableStyle(estilos))
    return tabla


def generar(titulo, datos, bloques, folio, fecha, apaisado=False):
    """`datos` es [(rótulo, valor)]. `bloques` son tuplas:
    ("texto", párrafo), ("cifras", [(valor, etiqueta)]), ("tabla", subtítulo, filas, anchos, columnas numéricas),
    ("semana", días, filas)."""
    _fuentes()
    salida = io.BytesIO()
    hoja = landscape(letter) if apaisado else letter
    ancho = hoja[0] - 2 * MARGEN
    doc = SimpleDocTemplate(salida, pagesize=hoja, leftMargin=MARGEN - 6, rightMargin=MARGEN - 6,
                            topMargin=CABEZA + 11 * mm, bottomMargin=25 * mm,
                            title=f"{titulo} - SIMULACION SIN VALIDEZ OFICIAL", author="SIDARC (propuesta estudiantil)")
    cuerpo = [_p(titulo, TITULO), Spacer(1, 4 * mm)]
    if datos:
        cuerpo.append(_ficha(datos, ancho, 4 if apaisado else 3))
    for bloque in bloques:
        cuerpo.append(Spacer(1, 6 * mm))
        tipo = bloque[0]
        if tipo == "texto":
            cuerpo.append(_p(bloque[1], TEXTO))
        elif tipo == "cifras":
            cuerpo.append(_cifras(bloque[1], ancho))
        elif tipo == "semana":
            cuerpo.append(_semana(bloque[1], bloque[2], ancho))
        else:
            _, subtitulo, filas, anchos, numericas = bloque
            tabla = _tabla(filas, anchos, numericas, ancho)
            if not subtitulo:
                cuerpo.append(tabla)
            elif len(filas) <= 14:
                cuerpo.append(KeepTogether([_p(subtitulo, SUB), Spacer(1, 2 * mm), tabla]))
            else:
                cuerpo += [CondPageBreak(40 * mm), _p(subtitulo, SUB), Spacer(1, 2 * mm), tabla]
    doc.build(cuerpo, canvasmaker=_numerado(folio, fecha))
    return salida.getvalue()
