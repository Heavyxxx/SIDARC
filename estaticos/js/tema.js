// Se carga en <head> para aplicar el tema antes de pintar.
(function () {
  var raiz = document.documentElement;
  var guardado = null;
  try { guardado = localStorage.getItem("sidarc-tema"); } catch (e) {}
  var oscuro = window.matchMedia("(prefers-color-scheme: dark)").matches;
  raiz.dataset.tema = guardado || (oscuro ? "oscuro" : "claro");
  // Recién salido del acceso: la página se descubre desde el guinda, sin corte.
  try {
    var enAcceso = location.pathname === "/entrar/";
    var marca = enAcceso ? "sidarc-saliendo" : "sidarc-llegando";
    if (sessionStorage.getItem(marca)) {
      sessionStorage.removeItem(marca);
      raiz.classList.add("llegando");
    }
  } catch (e) {}

  raiz.classList.add("js");
  // En computadora el menú sigue como lo dejaste; se aplica antes de pintar para que no parpadee.
  try {
    if (localStorage.getItem("sidarc-menu") === "abierto" && window.innerWidth > 900) raiz.classList.add("menu-abierto");
  } catch (e) {}

  function rotular() {
    var texto = raiz.dataset.tema === "oscuro" ? "Modo claro" : "Modo oscuro";
    document.querySelectorAll("[data-tema-texto]").forEach(function (e) { e.textContent = texto; });
  }

  document.addEventListener("DOMContentLoaded", function () {
    rotular();
    document.addEventListener("click", function (evento) {
      if (!evento.target.closest("[data-cambiar-tema]")) return;
      raiz.dataset.tema = raiz.dataset.tema === "oscuro" ? "claro" : "oscuro";
      try { localStorage.setItem("sidarc-tema", raiz.dataset.tema); } catch (e) {}
      rotular();
    });
    // Estado "cargando" al enviar formularios.
    document.querySelectorAll("form[data-cargando]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var boton = form.querySelector("button[type=submit]");
        setTimeout(function () { boton.disabled = true; }, 0);
        boton.textContent = form.dataset.cargando;
      });
    });
  });
})();
