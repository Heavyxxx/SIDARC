"""PDF de los documentos que se descargan al momento. Todos llevan la marca de simulación."""
import io
from xml.sax.saxutils import escape

from django.contrib.staticfiles import finders
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VINO = colors.HexColor("#4f001b")
ORO = colors.HexColor("#d9b67f")
MARCA = "SIMULACIÓN, SIN VALIDEZ OFICIAL"

TITULO = ParagraphStyle("t", fontName="Times-Roman", fontSize=20, leading=24, textColor=VINO, spaceAfter=10)
TEXTO = ParagraphStyle("p", fontName="Helvetica", fontSize=10.5, leading=16)
CELDA = ParagraphStyle("c", fontName="Helvetica", fontSize=8.5, leading=11)


def _pagina(folio, fecha):
    def dibujar(lienzo, doc):
        ancho, alto = letter
        lienzo.saveState()
        lienzo.setFillColor(colors.Color(.31, 0, .11, alpha=.07))
        lienzo.translate(ancho / 2, alto / 2)
        lienzo.rotate(52)
        lienzo.setFont("Helvetica-Bold", 34)
        lienzo.drawCentredString(0, 0, MARCA)
        lienzo.restoreState()
        lienzo.saveState()
        logo = finders.find("img/logo/logo-guinda.png")
        lienzo.drawImage(logo, 20 * mm, alto - 36 * mm, width=20 * mm, height=22 * mm, mask="auto")
        lienzo.setFillColor(VINO)
        lienzo.setFont("Helvetica-Bold", 9)
        lienzo.drawRightString(ancho - 20 * mm, alto - 20 * mm, MARCA)
        lienzo.setFont("Helvetica", 8.5)
        lienzo.drawRightString(ancho - 20 * mm, alto - 26 * mm, f"Folio {folio} · Emitido el {fecha:%d/%m/%Y}")
        lienzo.setStrokeColor(ORO)
        lienzo.line(20 * mm, alto - 40 * mm, ancho - 20 * mm, alto - 40 * mm)
        lienzo.line(20 * mm, 20 * mm, ancho - 20 * mm, 20 * mm)
        lienzo.setFont("Helvetica", 7.5)
        lienzo.drawString(20 * mm, 15 * mm, "Propuesta estudiantil. No es un sistema oficial de la UNRC. Datos ficticios.")
        lienzo.drawRightString(ancho - 20 * mm, 15 * mm, f"Página {doc.page}")
        lienzo.restoreState()
    return dibujar


def _tabla(filas, anchos):
    datos = [[Paragraph(escape(str(c)), CELDA) for c in f] for f in filas]
    tabla = Table(datos, colWidths=[a * mm for a in anchos], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1, VINO),
        ("LINEBELOW", (0, 1), (-1, -1), .4, colors.HexColor("#e2d3c5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return tabla


def generar(titulo, parrafo, tablas, folio, fecha):
    """`tablas` es una lista de (subtítulo, filas, anchos en mm)."""
    salida = io.BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=letter, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=48 * mm, bottomMargin=26 * mm, title=f"{titulo} - SIMULACION SIN VALIDEZ OFICIAL",
                            pageCompression=0)
    cuerpo = [Paragraph(escape(titulo), TITULO), Paragraph(escape(parrafo), TEXTO)]
    for subtitulo, filas, anchos in tablas:
        cuerpo.append(Spacer(1, 6 * mm))
        if subtitulo:
            cuerpo.append(Paragraph(f"<b>{escape(subtitulo)}</b>", TEXTO))
        cuerpo.append(_tabla(filas, anchos))
    dibujar = _pagina(folio, fecha)
    doc.build(cuerpo, onFirstPage=dibujar, onLaterPages=dibujar)
    return salida.getvalue()
