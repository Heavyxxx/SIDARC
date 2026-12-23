"""Forma de evaluar de cada grupo y cálculo de la calificación final."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from institucion import servicios as reglas
from institucion.models import Bitacora, Modalidad

from .models import Calificacion, NotaRubro, Rubro


def es_por_modulos(grupo):
    return grupo.oferta.modalidad.esquema == Modalidad.Esquema.MODULOS


def rubros_de_modulos():
    return [(f"Módulo {n}", reglas.valor(f"peso_modulo_{n}")) for n in (1, 2, 3)]


def validar_rubros(rubros):
    nombres = [n.strip().lower() for n, _ in rubros]
    if not rubros or not all(nombres):
        raise ValidationError("Cada rubro necesita nombre.")
    if len(set(nombres)) != len(nombres):
        raise ValidationError("Hay rubros repetidos.")
    if any(Decimal(p) <= 0 for _, p in rubros) or sum(Decimal(p) for _, p in rubros) != 100:
        raise ValidationError("Los pesos deben ser mayores que cero y sumar 100.")


@transaction.atomic
def definir_rubros(grupo, rubros, usuario):
    """`rubros` es una lista de (nombre, peso)."""
    if grupo.acta == "cerrada":
        raise ValidationError("El acta ya está cerrada.")
    if es_por_modulos(grupo):
        raise ValidationError("A distancia se evalúa con los módulos que fija la institución.")
    if usuario.pk != grupo.docente.usuario_id:
        raise ValidationError("Solo el docente del grupo define su forma de evaluar.")
    validar_rubros(rubros)
    if NotaRubro.objects.filter(rubro__grupo=grupo).exists():
        raise ValidationError("Ya hay calificaciones capturadas con los rubros actuales.")
    anterior = ", ".join(f"{r.nombre} {r.peso:g}%" for r in grupo.rubros.all())
    grupo.rubros.all().delete()
    Rubro.objects.bulk_create(
        Rubro(grupo=grupo, nombre=n.strip(), peso=p, orden=i) for i, (n, p) in enumerate(rubros, 1)
    )
    Bitacora.objects.create(usuario=usuario, objeto=f"Grupo {grupo.pk}", accion="forma de evaluar",
                            valor_anterior=anterior, valor_nuevo=", ".join(f"{n} {p}%" for n, p in rubros))


def calcular_final(valores_y_pesos, redondear=None):
    total = sum(Decimal(v) * Decimal(p) for v, p in valores_y_pesos) / 100
    if redondear is None:
        redondear = reglas.valor("redondear_entero") == 1
    return total.quantize(Decimal("1" if redondear else "0.1"), rounding=ROUND_HALF_UP)


@transaction.atomic
def calificar(inscripcion, notas, np=False):
    """Guarda un borrador. `notas` es {rubro_id: valor}. NP no lleva número."""
    calificacion, _ = Calificacion.objects.get_or_create(inscripcion=inscripcion)
    if calificacion.estado == Calificacion.Estado.CERRADA:
        raise ValidationError("El acta está cerrada: solicita una corrección.")
    rubros = list(inscripcion.grupo.rubros.all())
    valores = {}
    if not np:
        if not rubros or set(notas) != {r.pk for r in rubros}:
            raise ValidationError("Captura todos los rubros del grupo.")
        maximo = reglas.valor("escala_maxima")
        for clave, dato in notas.items():
            try:
                valor = Decimal(str(dato))
                if not valor.is_finite() or not 0 <= valor <= maximo:
                    raise InvalidOperation
            except InvalidOperation:
                raise ValidationError(f"Cada calificación va de 0 a {maximo:g}.")
            valores[clave] = valor.quantize(Decimal("0.01"))
    calificacion.notas.all().delete()
    NotaRubro.objects.bulk_create(
        NotaRubro(calificacion=calificacion, rubro_id=k, valor=v) for k, v in valores.items()
    )
    calificacion.np = np
    calificacion.final = None if np else calcular_final((valores[r.pk], r.peso) for r in rubros)
    calificacion.acreditada = False  # solo cuenta al cerrar el acta
    calificacion.save()
    return calificacion
