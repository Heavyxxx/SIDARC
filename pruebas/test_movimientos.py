"""Movimientos escolares: requisitos, permisos y lo que cambia al aprobarlos."""
import os

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Alumno, Usuario
from institucion.management.commands.verificar_datos import verificar
from institucion.models import Bitacora
from tramites import inscripciones, movimientos
from tramites.models import MovimientoEscolar

MOTIVO = "Trabajo por las mañanas (dato ficticio)."


class MovimientosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("sembrar_datos", verbosity=0, stdout=open(os.devnull, "w"))
        cls.alumno = Usuario.objects.get(email="alumno@example.com").alumno
        cls.escolar = Usuario.objects.get(email="escolar@example.com")
        cls.url = reverse("alumno:movimientos")

    def pedir(self, tipo, destino="", motivo=MOTIVO):
        self.client.force_login(self.alumno.usuario)
        return self.client.post(self.url, {"accion": "pedir", "tipo": tipo, "destino": destino, "motivo": motivo})

    def resolver(self, m, decision="aprobado", respuesta=""):
        self.client.force_login(self.escolar)
        return self.client.post(reverse("escolar:movimientos"), {"id": m.pk, "decision": decision,
                                                                  "respuesta": respuesta})

    def reinscribir(self):
        self.client.force_login(self.alumno.usuario)
        self.client.post(reverse("alumno:inscripciones"), {"accion": "reinscribir", "confirmo": "1"})
        return inscripciones.reinscripcion_de(Alumno.objects.get(pk=self.alumno.pk))

    def test_la_pantalla_abre_y_solo_para_alumnos(self):
        self.client.force_login(self.alumno.usuario)
        for tipo in [""] + movimientos.TIPOS:
            with self.subTest(tipo=tipo):
                self.assertEqual(self.client.get(self.url, {"tipo": tipo}).status_code, 200)
        self.client.force_login(self.escolar)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_los_requisitos_se_exigen_en_el_servidor(self):
        # debe una materia, así que no es regular; ya pasó el primer mes; no está de baja
        for tipo in ("cambio_carrera", "baja_temporal", "reincorporacion"):
            with self.subTest(tipo=tipo):
                self.pedir(tipo)
                self.assertFalse(self.alumno.movimientos.exists())
        self.pedir("cambio_turno", destino="999:X")
        self.pedir("baja_definitiva", motivo="corto")
        self.assertFalse(self.alumno.movimientos.exists())

    def test_cada_cambio_de_la_demo_tiene_opciones(self):
        for tipo in ("cambio_grupo", "cambio_turno", "cambio_unidad", "cambio_modalidad"):
            with self.subTest(tipo=tipo):
                self.assertTrue(any(o["libres"] for o in movimientos.destinos(self.alumno, tipo)))

    def test_un_solo_cambio_por_periodo(self):
        self.pedir("cambio_grupo", movimientos.destinos(self.alumno, "cambio_grupo")[0]["valor"])
        self.pedir("cambio_turno", movimientos.destinos(self.alumno, "cambio_turno")[0]["valor"])
        self.assertEqual(self.alumno.movimientos.count(), 1)

    def test_cada_cambio_aprobado_llega_a_la_reinscripcion(self):
        for tipo in ("cambio_grupo", "cambio_turno", "cambio_unidad", "cambio_modalidad"):
            with self.subTest(tipo=tipo):
                alumno = Alumno.objects.get(pk=self.alumno.pk)
                o = movimientos.destinos(alumno, tipo)[0]
                self.pedir(tipo, o["valor"])
                m = alumno.movimientos.get()
                self.resolver(m)
                carga = self.reinscribir()
                self.assertEqual({(i.grupo.oferta_id, i.grupo.clave) for i in carga.asignaturas.all()},
                                 {(o["oferta"].pk, o["clave"])})
                self.assertEqual(Alumno.objects.get(pk=alumno.pk).oferta_id, o["oferta"].pk)
                self.assertEqual(verificar(), [])
                # deshacer devuelve al alumno a donde estaba
                self.client.post(self.url, {"accion": "reiniciar"})
        self.assertEqual(Alumno.objects.get(pk=self.alumno.pk).oferta_id, self.alumno.oferta_id)

    def test_si_ya_estaba_reinscrito_su_carga_se_ajusta(self):
        o = movimientos.destinos(self.alumno, "cambio_turno")[0]
        self.reinscribir()
        self.pedir("cambio_turno", o["valor"])
        self.resolver(self.alumno.movimientos.get())
        carga = inscripciones.reinscripcion_de(Alumno.objects.get(pk=self.alumno.pk))
        self.assertEqual({i.grupo.oferta_id for i in carga.asignaturas.all()}, {o["oferta"].pk})

    def test_rechazar_pide_motivo_y_no_cambia_nada(self):
        self.pedir("cambio_turno", movimientos.destinos(self.alumno, "cambio_turno")[0]["valor"])
        m = self.alumno.movimientos.get()
        self.resolver(m, "rechazado")
        m.refresh_from_db()
        self.assertEqual(m.estado, "pendiente")
        self.resolver(m, "rechazado", "Sin justificante.")
        self.assertContains(self.pantalla_alumno(), "Sin justificante.")
        self.assertEqual(Alumno.objects.get(pk=self.alumno.pk).oferta_id, self.alumno.oferta_id)
        self.assertTrue(Bitacora.objects.filter(accion="resolvió").exists())

    def pantalla_alumno(self):
        self.client.force_login(self.alumno.usuario)
        return self.client.get(self.url)

    def test_nadie_cancela_lo_ajeno(self):
        ajeno = MovimientoEscolar.objects.filter(estado="pendiente").exclude(alumno=self.alumno).first()
        self.client.force_login(self.alumno.usuario)
        self.client.post(self.url, {"accion": "cancelar", "id": ajeno.pk})
        self.assertTrue(MovimientoEscolar.objects.filter(pk=ajeno.pk).exists())
