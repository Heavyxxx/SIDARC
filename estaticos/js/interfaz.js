// Detalles de la interfaz. Todo funciona igual sin este archivo.
(function () {
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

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
