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
