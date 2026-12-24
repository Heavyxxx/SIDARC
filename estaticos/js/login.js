document.addEventListener("DOMContentLoaded", function () {
  var boton = document.querySelector("[data-mostrar]");
  if (!boton) return;
  var campo = document.getElementById("password");
  boton.hidden = false;
  boton.addEventListener("click", function () {
    var ver = campo.type === "password";
    campo.type = ver ? "text" : "password";
    boton.textContent = ver ? "Ocultar" : "Mostrar";
    boton.setAttribute("aria-pressed", ver);
  });
});

document.addEventListener("DOMContentLoaded", function () {
  var barra = document.querySelector(".proyecto");
  if (!barra || !window.HTMLDialogElement) return;
  barra.hidden = false;
  document.querySelectorAll("[data-abrir]").forEach(function (boton) {
    boton.addEventListener("click", function () { document.getElementById(boton.dataset.abrir).showModal(); });
  });
  // Un clic fuera de la hoja también la cierra.
  document.querySelectorAll(".hoja-info").forEach(function (hoja) {
    hoja.addEventListener("click", function (e) {
      var r = hoja.getBoundingClientRect();
      if (e.target === hoja && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) hoja.close();
    });
  });
});

// Detalles que responden al cursor: luz que lo sigue, hilo dorado al enfocar y onda al presionar.
document.addEventListener("DOMContentLoaded", function () {
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function capa(clase, dentro) {
    var el = document.createElement("span");
    el.className = clase;
    el.setAttribute("aria-hidden", "true");
    dentro.prepend(el);
    return el;
  }
  document.querySelectorAll(".entrada").forEach(function (caja) {
    capa("fondo", caja);
    var NS = "http://www.w3.org/2000/svg";
    var hilo = document.createElementNS(NS, "svg");
    var marco = document.createElementNS(NS, "rect");
    hilo.setAttribute("class", "hilo");
    hilo.setAttribute("aria-hidden", "true");
    marco.setAttribute("pathLength", "1");
    marco.setAttribute("rx", "11");
    hilo.appendChild(marco);
    caja.appendChild(hilo);
    caja.classList.add("viva");
  });
  document.querySelectorAll(".entrada, .entrar, .rapida button").forEach(function (el) {
    el.addEventListener("pointermove", function (e) {
      var r = el.getBoundingClientRect();
      el.style.setProperty("--x", (e.clientX - r.left) + "px");
      el.style.setProperty("--y", (e.clientY - r.top) + "px");
    });
    el.addEventListener("pointerdown", function (e) {
      if (quieto) return;
      var r = el.getBoundingClientRect();
      var donde = el.querySelector(".fondo") || capa("fondo", el);
      var onda = document.createElement("span");
      onda.className = "onda";
      onda.style.left = (e.clientX - r.left) + "px";
      onda.style.top = (e.clientY - r.top) + "px";
      onda.addEventListener("animationend", function () { onda.remove(); });
      donde.appendChild(onda);
    });
  });
});

// Entrada con bienvenida. El servidor valida primero; sin JavaScript el formulario funciona igual.
document.addEventListener("DOMContentLoaded", function () {
  var telon = document.querySelector(".bienvenida");
  if (!telon || !window.fetch) return;
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var correo = document.getElementById("correo");
  var clave = document.getElementById("password");
  var entrar = document.querySelector(".entrar");
  var textos = {
    alumno: "Preparando tu horario y tus calificaciones",
    docente: "Preparando tus grupos y tus listas",
    escolar: "Preparando el panel de control escolar"
  };
  var ocupado = false;
  function espera(ms) { return new Promise(function (listo) { setTimeout(listo, quieto ? 0 : ms); }); }
  function botones(apagados) {
    document.querySelectorAll("[data-acceso] button").forEach(function (b) { b.disabled = apagados; });
  }

  // En la entrada rápida los campos se llenan a la vista (la contraseña es solo relleno).
  async function escribir(rol) {
    var texto = rol + "@example.com";
    correo.value = ""; clave.value = "";
    for (var i = 1; i <= texto.length && !quieto; i++) { correo.value = texto.slice(0, i); await espera(18); }
    correo.value = texto;
    for (var j = 1; j <= 10; j++) { clave.value = "demostracion".slice(0, j); await espera(22); }
  }

  function negar(mensaje) {
    var aviso = document.querySelector(".fallo");
    if (aviso) aviso.remove();
    aviso = document.createElement("p");
    aviso.className = "fallo";
    aviso.setAttribute("role", "alert");
    aviso.textContent = mensaje;
    var form = entrar.closest("form");
    form.parentNode.insertBefore(aviso, form);
    ocupado = false;
    botones(false);
    entrar.textContent = "Entrar";
    clave.value = "";
    clave.focus();
  }

  async function celebrar(datos) {
    var cajas = document.querySelectorAll(".entrada");
    entrar.textContent = "Datos correctos";
    entrar.classList.add("lista");
    for (var i = 0; i < cajas.length; i++) { cajas[i].classList.add("encendido"); await espera(220); }
    await espera(300);
    var r = entrar.getBoundingClientRect();
    telon.style.setProperty("--ox", (r.left + r.width / 2) + "px");
    telon.style.setProperty("--oy", (r.top + r.height / 2) + "px");
    telon.querySelector(".saludo").textContent = "Te damos la bienvenida" + (datos.nombre ? ", " + datos.nombre : "");
    telon.querySelector(".preparando").textContent = textos[datos.rol] || "";
    telon.hidden = false;
    telon.focus();
    var ido = false;
    function seguir() {
      if (ido) return;
      ido = true;
      try { sessionStorage.setItem("sidarc-llegando", "1"); } catch (e) {}
      window.location.assign(datos.destino);
    }
    telon.addEventListener("click", seguir);
    telon.addEventListener("keydown", function (e) { if (e.key === "Escape" || e.key === "Enter") seguir(); });
    setTimeout(seguir, quieto ? 900 : 1700);
  }

  document.querySelectorAll("form[data-acceso]").forEach(function (form) {
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (ocupado) return;
      ocupado = true;
      var cuerpo = new FormData(form);
      var rol = e.submitter && e.submitter.name === "rol" ? e.submitter.value : null;
      if (rol) cuerpo.set("rol", rol);
      botones(true);
      entrar.textContent = "Verificando…";
      try {
        if (rol) await escribir(rol);
        var res = await fetch(form.getAttribute("action"), {
          method: "POST", body: cuerpo, credentials: "same-origin",
          headers: { "X-Requested-With": "sidarc-entrada" }
        });
        if ((res.headers.get("content-type") || "").indexOf("json") === -1) {
          // Sesión ya abierta o formulario caducado: se recarga para empezar limpio.
          window.location.assign(res.ok ? res.url : window.location.href);
          return;
        }
        var datos = await res.json();
        if (datos.error) negar(datos.error); else await celebrar(datos);
      } catch (err) {
        negar("No se pudo conectar. Revisa tu conexión e inténtalo de nuevo.");
      }
    });
  });
  // Al volver con «Atrás» no debe quedar la cortina puesta.
  window.addEventListener("pageshow", function (e) { if (e.persisted) window.location.reload(); });
});
