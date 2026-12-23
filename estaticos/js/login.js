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
