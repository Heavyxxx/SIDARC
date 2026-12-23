from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("El correo es obligatorio")
        usuario = self.model(email=email.strip().lower(), **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True)
        extra.setdefault("rol", Usuario.Rol.ESCOLAR)
        return self.create_user(email, password, **extra)


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        ALUMNO = "alumno", "Alumno"
        DOCENTE = "docente", "Docente"
        ESCOLAR = "escolar", "Control escolar"

    username = None
    email = models.EmailField("correo", unique=True)
    rol = models.CharField(max_length=10, choices=Rol.choices)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UsuarioManager()

    def __str__(self):
        return self.get_full_name() or self.email


class Alumno(models.Model):
    class Estatus(models.TextChoices):
        REGULAR = "regular", "Regular"
        ADEUDOS = "adeudos", "Con adeudos"
        INACTIVO = "inactivo", "Inactivo"
        BAJA_TEMPORAL = "baja_temporal", "Baja temporal"
        BAJA_DEFINITIVA = "baja_definitiva", "Baja definitiva"
        EGRESADO = "egresado", "Egresado"

    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="alumno")
    matricula = models.CharField(max_length=20, unique=True)
    curp = models.CharField(max_length=18, unique=True)
    telefono = models.CharField(max_length=20)
    oferta = models.ForeignKey("oferta.OfertaAcademica", on_delete=models.PROTECT, related_name="alumnos")
    modalidad = models.ForeignKey("institucion.Modalidad", on_delete=models.PROTECT)
    ingreso = models.ForeignKey("oferta.Periodo", on_delete=models.PROTECT)
    estatus = models.CharField(max_length=20, choices=Estatus.choices, default=Estatus.REGULAR)

    def __str__(self):
        return f"{self.matricula} {self.usuario}"


class DatosEmergencia(models.Model):
    """Solo el propio alumno y control escolar con permiso específico."""

    alumno = models.OneToOneField(Alumno, on_delete=models.CASCADE, related_name="emergencia")
    tipo_sangre = models.CharField(max_length=5)
    alergias = models.CharField(max_length=200, blank=True)
    contacto = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20)

    class Meta:
        permissions = [("ver_datos_medicos", "Puede ver datos médicos")]


class Docente(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="docente")
    numero = models.CharField(max_length=20, unique=True)
    unidades = models.ManyToManyField("institucion.UnidadAcademica", related_name="docentes")

    def __str__(self):
        return str(self.usuario)


class PersonalEscolar(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="escolar")
    unidades = models.ManyToManyField("institucion.UnidadAcademica", related_name="personal")

    def __str__(self):
        return str(self.usuario)


class IntentoAcceso(models.Model):
    llave = models.CharField(max_length=300, unique=True)
    fallos = models.PositiveSmallIntegerField(default=0)
    ultimo = models.DateTimeField(auto_now=True)
