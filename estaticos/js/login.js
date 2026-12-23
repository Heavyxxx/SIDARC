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
