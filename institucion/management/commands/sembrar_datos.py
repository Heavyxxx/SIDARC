import random
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from faker import Faker

from cuentas.models import Alumno, DatosEmergencia, Docente, PersonalEscolar, Usuario
from institucion.models import Aula, Modalidad, ParametroAcademico, Turno, UnidadAcademica
from institucion.servicios import PARAMETROS
from institucion.verificacion import verificar
from oferta.models import (Asignatura, EventoCalendario, Grupo, Licenciatura, OfertaAcademica, Periodo,
                           PlanEstudios, SesionHorario)
from tramites.models import Aviso, Convocatoria, CursoIngles, MovimientoEscolar
from trayectoria import servicios
from trayectoria.evaluacion import calcular_final, es_por_modulos, regla_redondeo, rubros_para
from trayectoria.models import (Asistencia, Calificacion, InscripcionAsignatura, InscripcionPeriodo, NotaRubro,
                                Rubro)

from .plan_lcdn import ELECTIVAS, OBLIGATORIAS

SEMILLA = 2027
TOTAL_ALUMNOS = 600
DOCENTES_POR_UNIDAD = 11
CORTE_ASISTENCIA = date(2026, 12, 15)

# clave, inicio, fin de clases, fechas aproximadas (las de 2023 a 2025 son supuestas)
PERIODOS = [
    ("2023-2", date(2023, 8, 28), date(2023, 12, 16), True),
    ("2024-1", date(2024, 2, 26), date(2024, 6, 15), True),
    ("2024-2", date(2024, 8, 26), date(2024, 12, 14), True),
    ("2025-1", date(2025, 3, 3), date(2025, 6, 21), True),
    ("2025-2", date(2025, 9, 1), date(2025, 12, 20), True),
    ("2026-1", date(2026, 3, 2), date(2026, 6, 20), False),
    ("2026-2", date(2026, 8, 31), date(2026, 12, 19), False),
    ("2027-1", date(2027, 3, 9), date(2027, 6, 26), True),
]
ACTUAL = 6  # índice de 2026-2

EJEMPLO = ["Fundamentos", "Métodos", "Taller", "Seminario", "Proyecto", "Laboratorio"]


class Command(BaseCommand):
    help = "Genera datos sintéticos reproducibles. Con --reiniciar borra la base y la vuelve a crear."

    def add_arguments(self, parser):
        parser.add_argument("--reiniciar", action="store_true", help="Borra TODOS los datos antes de sembrar")

    def handle(self, *args, **options):
        if options["reiniciar"]:
            call_command("flush", interactive=False, verbosity=0)
        elif Usuario.objects.exists():
            raise CommandError("La base ya tiene datos. Usa --reiniciar para borrarlos y regenerar.")
        self.azar = random.Random(SEMILLA)
        self.faker = Faker("es_MX")
        self.faker.seed_instance(SEMILLA)
        self.sin_acceso = make_password(None)
        with transaction.atomic():
            self.sembrar()
            errores = verificar()
            if errores:
                raise CommandError("Datos incoherentes:\n" + "\n".join(errores[:20]))
        self.stdout.write(self.style.SUCCESS(
            f"Listo: {Alumno.objects.count()} alumnos, {Docente.objects.count()} docentes, "
            f"{Grupo.objects.count()} grupos. Verificación sin problemas."
        ))

    def usuario(self, correo, rol, nombre=None, clave=None):
        nombre = nombre or (self.faker.first_name(), f"{self.faker.last_name()} {self.faker.last_name()}")
        return Usuario.objects.create(
            email=correo, rol=rol, first_name=nombre[0], last_name=nombre[1],
            password=make_password(clave) if clave else self.sin_acceso,
        )

    def sembrar(self):
        az = self.azar
        for clave, (nombre, valor, minimo, maximo, pc, origen) in PARAMETROS.items():
            ParametroAcademico.objects.create(
                clave=clave, nombre=nombre, valor=valor, minimo=minimo, maximo=maximo, por_confirmar=pc, origen=origen
            )

        periodos = [
            Periodo.objects.create(clave=c, inicio=i, fin_clases=f, actual=n == ACTUAL,
                                   cerrado=n < ACTUAL, fechas_por_confirmar=a)
            for n, (c, i, f, a) in enumerate(PERIODOS)
        ]
        eventos = [
            (6, "Fin de clases 2026-2", date(2026, 12, 19), None, False),
            (6, "Receso de invierno", date(2026, 12, 21), date(2027, 1, 4), False),
            (7, "Inscripción 2027-1 (referencia Teolocholco)", date(2027, 1, 18), date(2027, 1, 22), True),
            (7, "Inicio del ciclo 2027-1 (referencia Teolocholco)", date(2027, 3, 9), None, True),
        ]
        for p, titulo, inicio, fin, pc in eventos:
            EventoCalendario.objects.create(periodo=periodos[p], titulo=titulo, inicio=inicio,
                                            fin=fin or inicio, por_confirmar=pc)

        ph = Modalidad.objects.create(clave="PH", nombre="Presencial híbrida")
        dist = Modalidad.objects.create(clave="DIST", nombre="A distancia", esquema="modulos")

        # plan real
        lcdn = Licenciatura.objects.create(clave="LCDN", nombre="Ciencias de Datos para Negocios",
                                           area="Ciencias y tecnologías")
        plan_lcdn = PlanEstudios.objects.create(licenciatura=lcdn, anio=2023, semestres=8, creditos_totales=412)
        for linea in OBLIGATORIAS.strip().splitlines():
            sem, clave, nombre, creditos = linea.split("|")
            Asignatura.objects.create(plan=plan_lcdn, semestre=sem, clave=clave, nombre=nombre, creditos=creditos)
        for linea in ELECTIVAS.strip().splitlines():
            clave, nombre = linea.split("|")
            Asignatura.objects.create(plan=plan_lcdn, semestre=8, clave=clave, nombre=nombre, creditos=8,
                                      electiva=True)

        planes = {"LCDN": plan_lcdn}
        for clave, nombre, area in [("TIC", "Tecnologías de la Información y Comunicación", "Ciencias y tecnologías"),
                                    ("MKT", "Mercadotecnia y Ventas", "Ciencias sociales y económicas")]:
            lic = Licenciatura.objects.create(clave=clave, nombre=nombre, area=area, es_ejemplo=True)
            plan = PlanEstudios.objects.create(licenciatura=lic, anio=2023, semestres=8, creditos_totales=384)
            planes[clave] = plan
            for sem in range(1, 9):
                for n, tipo in enumerate(EJEMPLO, 1):
                    Asignatura.objects.create(
                        plan=plan, semestre=sem, clave=f"EJ-{clave}{sem}{n:02d}", creditos=8, es_ejemplo=True,
                        nombre=f"{tipo} de {nombre.split()[0]} {sem} (ejemplo)",
                    )

        # unidad, nombre, estado, carrera, modalidad, turno, inicio, días presenciales
        sedes = [
            ("GAM", "Gustavo A. Madero", "Ciudad de México", "LCDN", ph, "Matutino", 7, {0, 1, 2}),
            ("TIJ", "Tijuana", "Baja California", "LCDN", ph, "Matutino", 9, {3, 4, 5}),
            ("DIS", "Licenciaturas a Distancia", "Nacional", "TIC", dist, "Vespertino", 15, set()),
            ("COM", "Comitán", "Chiapas", "MKT", ph, "Intermedio", 11, {0, 1, 2}),
        ]
        ofertas, numero_docente = [], 0
        for codigo, nombre, estado, carrera, modalidad, nombre_turno, hora, presenciales in sedes:
            unidad = UnidadAcademica.objects.create(clave=codigo, nombre=nombre, estado=estado,
                                                    a_distancia=modalidad == dist)
            turno = Turno.objects.create(unidad=unidad, nombre=nombre_turno,
                                         hora_inicio=time(hora), hora_fin=time(hora + 4))
            aulas = [] if modalidad == dist else [
                Aula.objects.create(unidad=unidad, nombre=f"Aula {n}", capacidad=35) for n in range(1, 9)
            ]
            docentes = []
            for _ in range(DOCENTES_POR_UNIDAD):
                numero_docente += 1
                demo = numero_docente == 1
                u = self.usuario("docente@example.com" if demo else f"docente{numero_docente:02d}@example.com",
                                 "docente", clave=settings.DEMO_PASSWORD if demo else None)
                d = Docente.objects.create(usuario=u, numero=f"SIM-D-{numero_docente:04d}")
                d.unidades.add(unidad)
                docentes.append(d)
            oferta = OfertaAcademica.objects.create(plan=planes[carrera], unidad=unidad, modalidad=modalidad,
                                                    turno=turno)
            ofertas.append((oferta, hora, presenciales, aulas, docentes))

        grupos = self.crear_grupos(periodos, ofertas)
        self.crear_rubros(grupos)
        alumnos = self.crear_alumnos(periodos, ofertas)
        inscripciones = self.inscribir(periodos, alumnos, grupos)
        self.calificar(inscripciones)
        self.asistir(inscripciones)
        self.recursamientos(periodos, ofertas)
        self.destinos(periodos, ofertas, planes, dist)
        self.convocatorias(periodos, ofertas)
        self.personal_y_avisos(ofertas, grupos, alumnos)

    def crear_grupos(self, periodos, ofertas):
        """Un bloque (oferta, semestre) comparte materias y horario: así no hay choques."""
        grupos = {}
        orden_demo = [(d, 0) for d in range(6)] + [((d + 3) % 6, 1) for d in range(6)]
        for p, periodo in enumerate(periodos[: ACTUAL + 2]):  # incluye el que se está por inscribir
            for o, (oferta, hora, presenciales, aulas, docentes) in enumerate(ofertas):
                ocupado = {d.pk: set() for d in docentes}
                # Para que la demo cierre el recorrido: quien se reinscribe aparece con el docente demo.
                reservado = set()
                if p > ACTUAL and o == 0:
                    n = oferta.plan.asignaturas.filter(semestre=p - 2, electiva=False).count()
                    reservado = {orden_demo[k] for k in (2, 2 + n) if k < 12}
                for cohorte in range(min(p, ACTUAL) + 1):
                    semestre = p - cohorte + 1
                    materias = list(oferta.plan.asignaturas.filter(semestre=semestre, electiva=False))
                    orden = [(d, 0) for d in range(6)] + [((d + 3) % 6, 1) for d in range(6)]
                    n = len(materias)
                    for i, materia in enumerate(materias):
                        huecos = [orden[i]] + ([orden[i + n]] if i + n < len(orden) else [])
                        es_demo = o == 0 and cohorte == 3 and i == 2
                        libres = [d for d in docentes if not ocupado[d.pk] & set(huecos)
                                  and (es_demo or d != docentes[0] or not reservado & set(huecos))]
                        if not libres:
                            raise CommandError("No hay docente libre; agrega más docentes por unidad.")
                        # La cuenta demo tiene prioridad en el bloque del alumno demo.
                        if es_demo and docentes[0] in libres:
                            docente = docentes[0]
                        else:
                            docente = min(libres, key=lambda d: (len(ocupado[d.pk]), d.pk))
                        ocupado[docente.pk] |= set(huecos)
                        grupo = Grupo.objects.create(
                            clave=f"{oferta.unidad.clave}-{semestre}01", periodo=periodo, asignatura=materia,
                            oferta=oferta, docente=docente, cupo=30,
                            acta="abierta" if p >= ACTUAL else "cerrada",
                        )
                        for dia, bloque in huecos:
                            inicio = hora + bloque * 2
                            presencial = dia in presenciales
                            SesionHorario.objects.create(
                                grupo=grupo, dia=dia, hora_inicio=time(inicio), hora_fin=time(inicio + 2),
                                en_linea=not presencial, aula=aulas[cohorte] if presencial else None,
                            )
                        grupos.setdefault((p, o, cohorte), []).append(grupo)
        return grupos

    def recursamientos(self, periodos, ofertas):
        """Un grupo en línea, después del turno, por cada materia que alguien debe."""
        siguiente = periodos[ACTUAL + 1]
        for oferta, hora, _, _, docentes in ofertas:
            deben = {}
            for alumno in Alumno.objects.filter(oferta=oferta, estatus="adeudos").select_related("oferta__plan"):
                deben.update({a.pk: a for a in servicios.resumen(alumno)["adeudos"]})
            for k, materia in enumerate(sorted(deben.values(), key=lambda a: a.clave)[:12]):
                grupo = Grupo.objects.create(
                    clave=f"{oferta.unidad.clave}-REC", periodo=siguiente, asignatura=materia, oferta=oferta,
                    docente=docentes[(k + 1) % len(docentes)], cupo=30)
                inicio = hora + 4 + (k // 6) * 2
                SesionHorario.objects.create(grupo=grupo, dia=k % 6, hora_inicio=time(inicio),
                                             hora_fin=time(inicio + 2), en_linea=True)
                Rubro.objects.bulk_create(
                    Rubro(grupo=grupo, nombre=n, peso=p, orden=i) for i, (n, p) in enumerate(rubros_para(grupo), 1))

    def destinos(self, periodos, ofertas, planes, dist):
        """Grupos ficticios del siguiente periodo a los que se puede pedir un cambio."""
        siguiente = periodos[ACTUAL + 1]
        gam, dis = ofertas[0], ofertas[2]
        base, _, presenciales, aulas, docentes = gam
        unidad = base.unidad
        aulas = aulas + [Aula.objects.create(unidad=unidad, nombre=f"Aula {n}", capacidad=35) for n in range(9, 17)]
        tarde = Turno.objects.create(unidad=unidad, nombre="Vespertino", hora_inicio=time(15), hora_fin=time(19))
        vespertino = OfertaAcademica.objects.create(plan=base.plan, unidad=unidad, modalidad=base.modalidad, turno=tarde)
        tic = OfertaAcademica.objects.create(plan=planes["TIC"], unidad=unidad, modalidad=base.modalidad, turno=base.turno)
        distancia = OfertaAcademica.objects.create(plan=base.plan, unidad=dis[0].unidad, modalidad=dist,
                                                   turno=dis[0].turno)
        ocupado, aula_ocupada = {}, set()
        for s in SesionHorario.objects.filter(grupo__periodo=siguiente).select_related("grupo"):
            ocupado.setdefault(s.grupo.docente_id, set()).add((s.dia, s.hora_inicio.hour))
            if s.aula_id:
                aula_ocupada.add((s.aula_id, s.dia, s.hora_inicio.hour))

        def seccion(oferta, semestre, sufijo, hora, dias, salones, maestros, al_reves=False):
            materias = list(oferta.plan.asignaturas.filter(semestre=semestre, electiva=False))
            bloques = (1, 0) if al_reves else (0, 1)
            orden = [(d, bloques[0]) for d in range(6)] + [((d + 3) % 6, bloques[1]) for d in range(6)]
            n = len(materias)
            for i, materia in enumerate(materias):
                huecos = [(d, hora + b * 2) for d, b in [orden[i]] + ([orden[i + n]] if i + n < len(orden) else [])]
                libres = [d for d in maestros if not ocupado.get(d.pk, set()) & set(huecos)]
                if not libres:
                    raise CommandError(f"No hay docente libre para {oferta} {semestre}{sufijo}: {materia} {huecos}")
                docente = min(libres, key=lambda d: (len(ocupado.get(d.pk, ())), d.pk))
                ocupado.setdefault(docente.pk, set()).update(huecos)
                grupo = Grupo.objects.create(clave=f"{oferta.unidad.clave}-{semestre}{sufijo}", periodo=siguiente,
                                             asignatura=materia, oferta=oferta, docente=docente, cupo=30)
                for dia, inicio in huecos:
                    presencial = dia in dias
                    aula = None
                    if presencial:
                        aula = next(a for a in salones if (a.pk, dia, inicio) not in aula_ocupada)
                        aula_ocupada.add((aula.pk, dia, inicio))
                    SesionHorario.objects.create(grupo=grupo, dia=dia, hora_inicio=time(inicio),
                                                 hora_fin=time(inicio + 2), en_linea=not presencial, aula=aula)
                Rubro.objects.bulk_create(
                    Rubro(grupo=grupo, nombre=nombre, peso=p, orden=k)
                    for k, (nombre, p) in enumerate(rubros_para(grupo), 1))

        def refuerzo(unidad, cuantos):
            nuevos = []
            for _ in range(cuantos):
                numero = Docente.objects.count() + 1
                d = Docente.objects.create(usuario=self.usuario(f"docente{numero:02d}@example.com", "docente"),
                                           numero=f"SIM-D-{numero:04d}")
                d.unidades.add(unidad)
                nuevos.append(d)
            return nuevos

        otros = docentes[1:] + refuerzo(unidad, 2)  # la cuenta de demostración conserva su carga
        for semestre in (4, 5):  # los que usa la demostración; ampliar pide más docentes
            seccion(base, semestre, "02", 7, presenciales, aulas, otros, al_reves=True)
            seccion(vespertino, semestre, "51", 15, presenciales, aulas, otros)
            seccion(distancia, semestre, "11", 19, set(), [], dis[4])  # de noche, en línea
        seccion(tic, 1, "T1", 7, presenciales, aulas, otros)

    def convocatorias(self, periodos, ofertas):
        """Fechas de ejemplo, POR CONFIRMAR: algunas abiertas en la fecha simulada y otras no."""
        actual, siguiente = periodos[ACTUAL], periodos[ACTUAL + 1]
        for oferta, *_ in ofertas:
            def nueva(tipo, periodo, abre, cierra, detalle):
                return Convocatoria.objects.create(tipo=tipo, unidad=oferta.unidad, periodo=periodo, abre=abre,
                                                   cierra=cierra, detalle=detalle)
            nueva("reinscripcion", siguiente, date(2026, 12, 14), date(2027, 1, 8),
                  "Inscribe las materias del semestre que sigue y, si debes, agrega recursamiento.")
            nueva("extraordinario", actual, date(2026, 12, 15), date(2027, 1, 12),
                  "Presenta una materia no acreditada en el periodo intersemestral.")
            nueva("intersemestral", actual, date(2027, 1, 11), date(2027, 1, 22),
                  "Cursa de nuevo una materia no acreditada entre semestres.")
            nueva("movimientos", siguiente, date(2026, 12, 10), date(2027, 1, 8),
                  "Cambios de grupo, turno, sede, modalidad o carrera, y bajas.")
            ingles = nueva("ingles", siguiente, date(2026, 12, 10), date(2027, 1, 15),
                           "El nivel A2 es requisito de titulación. Grupos de ejemplo.")
            CursoIngles.objects.bulk_create(
                CursoIngles(convocatoria=ingles, nivel=n, horario=h) for n, h in (
                    ("A1", "Sábado 08:00 a 11:00"), ("A2", "Sábado 11:00 a 14:00"),
                    ("A2", "Lunes y miércoles 18:00 a 19:30"), ("B1", "Martes y jueves 18:00 a 19:30")))

    def crear_alumnos(self, periodos, ofertas):
        alumnos, n = [], 0
        bloques = [(o, c) for o in range(len(ofertas)) for c in range(ACTUAL + 1)]
        base, sobran = divmod(TOTAL_ALUMNOS, len(bloques))
        for b, (o, cohorte) in enumerate(bloques):
            oferta = ofertas[o][0]
            for i in range(base + (b < sobran)):
                n += 1
                demo = o == 0 and cohorte == 3 and i == 0
                estatus = "regular"
                if cohorte < ACTUAL:  # quienes ya cursaron al menos un semestre
                    if i in (1, 2) or demo:
                        estatus = "adeudos"
                    elif i == 3 and b % 2 == 0:
                        estatus = "inactivo"
                    elif i == 4 and b % 3 == 0:
                        estatus = "baja_temporal"
                    elif i == 5 and b % 9 == 0:
                        estatus = "baja_definitiva"
                u = self.usuario("alumno@example.com" if demo else f"alumno{n:03d}@example.com", "alumno",
                                 clave=settings.DEMO_PASSWORD if demo else None)
                anio = periodos[cohorte].inicio.year % 100
                a = Alumno.objects.create(
                    usuario=u, matricula=f"SIM-{anio}-{n:05d}", curp=f"FALSA{n:07d}XXXXXX",
                    telefono=f"00 0000 {n:04d}", oferta=oferta, modalidad=oferta.modalidad,
                    ingreso=periodos[cohorte], estatus=estatus,
                )
                DatosEmergencia.objects.create(
                    alumno=a, tipo_sangre=self.azar.choice(["O+", "O-", "A+", "B+", "AB+"]),
                    alergias=self.azar.choice(["", "", "", "Penicilina", "Polen"]),
                    contacto=self.faker.name(), telefono=f"00 0000 {9000 - n:04d}",
                )
                alumnos.append((a, o, cohorte, demo))
        return alumnos

    def inscribir(self, periodos, alumnos, grupos):
        filas = []
        for alumno, o, cohorte, demo in alumnos:
            sale = alumno.estatus in ("inactivo", "baja_temporal", "baja_definitiva")
            for p in range(cohorte, ACTUAL if sale else ACTUAL + 1):
                ins = InscripcionPeriodo.objects.create(alumno=alumno, periodo=periodos[p], semestre=p - cohorte + 1)
                for k, grupo in enumerate(grupos[(p, o, cohorte)]):
                    ia = InscripcionAsignatura.objects.create(inscripcion=ins, grupo=grupo)
                    # El adeudo es la primera materia del primer semestre (y a veces otra).
                    reprueba = alumno.estatus == "adeudos" and p == cohorte and (
                        k == 0 or (k == 1 and alumno.pk % 3 == 0))
                    filas.append((ia, p, reprueba, demo, alumno.pk, k))
        return filas

    def crear_rubros(self, grupos):
        nuevos = []
        for bloque in grupos.values():
            for g in bloque:
                if not es_por_modulos(g) and g.docente.numero == "SIM-D-0001":
                    g.captura = Grupo.Captura.DESGLOSE
                elif not es_por_modulos(g) and g.docente_id % 2:
                    g.captura = Grupo.Captura.DESGLOSE
                g.save(update_fields=["captura"])
                nuevos += [Rubro(grupo=g, nombre=n, peso=p, orden=i)
                           for i, (n, p) in enumerate(rubros_para(g), 1)]
        Rubro.objects.bulk_create(nuevos, batch_size=1000)

    def calificar(self, filas):
        az = self.azar
        minima = Decimal(PARAMETROS["minima_aprobatoria"][1])
        rubros = {}
        for r in Rubro.objects.all():
            rubros.setdefault(r.grupo_id, []).append(r)
        regla = regla_redondeo()
        calificaciones, notas = [], []
        for ia, p, reprueba, demo, alumno_id, k in filas:
            actual = p == ACTUAL
            # En el periodo actual solo la mitad de los grupos tiene captura en borrador.
            if actual and ia.grupo_id % 2:
                continue
            np = reprueba and k == 1
            bajo, alto = (30, 54) if reprueba else (85, 100) if demo else (65, 100)
            valores = [] if np else [(Decimal(az.randint(bajo, alto)) / 10, r) for r in rubros[ia.grupo_id]]
            final = None if np else calcular_final(((v, r.peso) for v, r in valores), regla)
            c = Calificacion(inscripcion=ia, np=np, final=final,
                             acreditada=not actual and not np and final >= minima,
                             estado="borrador" if actual else "cerrada")
            calificaciones.append(c)
            notas += [(c, r, v) for v, r in valores]
        Calificacion.objects.bulk_create(calificaciones, batch_size=1000)
        NotaRubro.objects.bulk_create(
            (NotaRubro(calificacion=c, rubro=r, valor=v) for c, r, v in notas), batch_size=2000)

    def asistir(self, filas):
        az = self.azar
        dias = {}
        for s in SesionHorario.objects.filter(grupo__periodo__actual=True).select_related("grupo__periodo"):
            d = s.grupo.periodo.inicio
            d += timedelta(days=(s.dia - d.weekday()) % 7)
            while d <= CORTE_ASISTENCIA:
                dias.setdefault(s.grupo_id, set()).add(d)
                d += timedelta(days=7)
        nuevas = []
        for ia, p, _, demo, alumno_id, k in filas:
            if p != ACTUAL:
                continue
            prob = 0.95
            if alumno_id % 13 == 0:
                prob = 0.70
            if demo:
                prob = 0.68 if k == 1 else 0.96
            nuevas += [Asistencia(inscripcion=ia, fecha=f, presente=az.random() < prob)
                       for f in sorted(dias[ia.grupo_id])]
        Asistencia.objects.bulk_create(nuevas, batch_size=2000)

    def personal_y_avisos(self, ofertas, grupos, alumnos):
        u = self.usuario("escolar@example.com", "escolar", clave=settings.DEMO_PASSWORD)
        personal = PersonalEscolar.objects.create(usuario=u)
        personal.unidades.add(ofertas[0][0].unidad, ofertas[2][0].unidad)
        u.user_permissions.add(*Permission.objects.filter(codename__in=["editar_parametros", "ver_datos_medicos"]))

        actual = Periodo.objects.get(actual=True)
        siguiente = Periodo.objects.filter(inicio__gt=actual.inicio).order_by("inicio").first()
        vespertino = OfertaAcademica.objects.get(turno__nombre="Vespertino", unidad=ofertas[0][0].unidad)
        pendientes = 0
        for alumno, o, cohorte, demo in alumnos:
            semestre = ACTUAL - cohorte + 1
            datos = None
            if alumno.estatus == "baja_temporal":
                MovimientoEscolar.objects.create(
                    alumno=alumno, periodo=actual, tipo="baja_temporal", estado="aprobado", origen=alumno.oferta,
                    motivo="Motivos personales (dato ficticio).", solicitado=date(2026, 9, 10))
            elif demo:
                continue  # la cuenta de demostración pide los suyos en vivo
            elif o == 0 and semestre >= 3 and alumno.estatus == "regular" and alumno.pk % 11 == 0:
                datos = {"tipo": "cambio_turno", "destino": vespertino,
                         "grupo_destino": f"{alumno.oferta.unidad.clave}-{semestre + 1}51"}
            elif o == 0 and semestre >= 3 and alumno.estatus == "regular" and alumno.pk % 13 == 0:
                datos = {"tipo": "cambio_grupo", "destino": alumno.oferta,
                         "grupo_destino": f"{alumno.oferta.unidad.clave}-{semestre + 1}02"}
            elif alumno.estatus == "inactivo":
                datos = {"tipo": "reincorporacion"}
            if datos:
                MovimientoEscolar.objects.create(
                    alumno=alumno, periodo=siguiente, origen=alumno.oferta,
                    motivo="Solicitud ficticia de demostración.",
                    solicitado=date(2026, 12, 10) + timedelta(days=pendientes % 6), **datos)
                pendientes += 1

        def aviso(titulo, cuerpo, dia, **destino):
            Aviso.objects.create(autor=u, titulo=titulo, cuerpo=cuerpo, publicado=date(2026, 12, dia), **destino)

        aviso("Receso de invierno", "Del 21 de diciembre al 4 de enero no habrá clases.", 14)
        aviso("Revisa tus datos de contacto", "Antes de la reinscripción confirma que tu teléfono esté vigente.",
              9, rol="alumno")
        aviso("Captura de calificaciones", "Guarda tu avance como borrador antes de cerrar el acta.",
              11, rol="docente")
        aviso("Entrega del problema prototípico", "La exposición final es en la última sesión de esta semana.",
              15, grupo=grupos[(ACTUAL, 0, 3)][2])
