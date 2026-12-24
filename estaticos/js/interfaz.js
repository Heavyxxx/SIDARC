// Detalles de la interfaz. Todo funciona igual sin este archivo.
(function () {
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Una sola marca dorada recorre el menú: sigue al cursor o al foco y vuelve a la página actual.
  var menu = document.querySelector(".lateral nav");
  if (menu) {
    var marca = document.createElement("span");
    marca.className = "marcador";
    marca.setAttribute("aria-hidden", "true");
    menu.prepend(marca);
    var actual = menu.querySelector('[aria-current="page"]');
    var ir = function (el) {
      if (!el) { marca.style.opacity = 0; return; }
      marca.style.opacity = 1;
      marca.style.height = el.offsetHeight + "px";
      marca.style.transform = "translateY(" + el.offsetTop + "px)";
    };
    ir(actual);
    menu.classList.add("con-marcador");
    menu.querySelectorAll("a").forEach(function (a) {
      a.addEventListener("pointerenter", function () { ir(a); });
      a.addEventListener("focus", function () { ir(a); });
    });
    menu.addEventListener("pointerleave", function () { ir(actual); });
    menu.addEventListener("focusout", function (e) { if (!menu.contains(e.relatedTarget)) ir(actual); });
  }

  // El porcentaje de avance cuenta desde cero hasta su valor real.
  document.querySelectorAll("[data-contar]").forEach(function (el) {
    var texto = el.textContent, meta = parseFloat(texto);
    if (quieto || !(meta > 0)) return;
    var inicio = null;
    function paso(t) {
      if (inicio === null) inicio = t;
      var avance = Math.min((t - inicio) / 900, 1);
      el.textContent = avance < 1 ? (meta * (1 - Math.pow(1 - avance, 3))).toFixed(1) : texto;
      if (avance < 1) requestAnimationFrame(paso);
    }
    requestAnimationFrame(paso);
  });
})();
