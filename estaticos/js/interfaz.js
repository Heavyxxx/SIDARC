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

// Menú lateral: solo se cierra cuando la persona lo pide.
(function () {
  var raiz = document.documentElement;
  var chico = window.matchMedia("(max-width: 900px)");
  var botones = document.querySelectorAll("button[data-menu][aria-controls]");
  function abierto() { return raiz.classList.contains(chico.matches ? "menu-movil" : "menu-abierto"); }
  function marcar() { botones.forEach(function (b) { b.setAttribute("aria-expanded", abierto()); }); }
  function poner(si) {
    raiz.classList.toggle(chico.matches ? "menu-movil" : "menu-abierto", si);
    if (!chico.matches) { try { localStorage.setItem("sidarc-menu", si ? "abierto" : "cerrado"); } catch (e) {} }
    marcar();
  }
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-menu]")) poner(!abierto());
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && abierto() && e.target.closest("#menu")) {
      poner(false);
      if (botones[0]) botones[0].focus();
    }
  });
  // La pestaña actual deja ver la foto; al terminar de deslizarse hay que
  // pedir que se pinte de nuevo para que quede alineada con el fondo.
  var lado = document.getElementById("menu");
  if (lado) lado.addEventListener("transitionend", function (e) {
    if (e.target === lado && e.propertyName === "left") lado.classList.toggle("repintar");
  });
  marcar();
  requestAnimationFrame(function () { raiz.classList.add("listo"); });
})();

// Obtener un documento: se descarga y aparece en la carpeta sin recargar la página.
(function () {
  if (!window.fetch) return;
  document.querySelectorAll("form[data-descarga]").forEach(function (form) {
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      var boton = form.querySelector("button"), antes = boton.innerHTML;
      var aviso = document.querySelector(".aviso-vivo");
      boton.disabled = true;
      boton.textContent = "Preparando…";
      try {
        var res = await fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin" });
        if (!res.ok || (res.headers.get("content-type") || "").indexOf("pdf") === -1) throw new Error();
        var nombre = (/filename="([^"]+)"/.exec(res.headers.get("content-disposition")) || [])[1] || "documento.pdf";
        var liga = document.createElement("a");
        liga.href = URL.createObjectURL(await res.blob());
        liga.download = nombre;
        document.body.appendChild(liga);
        liga.click();
        liga.remove();
        var pagina = new DOMParser().parseFromString(await (await fetch(location.href)).text(), "text/html");
        var carpeta = document.getElementById("emitidos");
        carpeta.innerHTML = pagina.getElementById("emitidos").innerHTML;
        var primero = carpeta.querySelector("li");
        if (primero) primero.classList.add("nuevo");
        aviso.textContent = "Listo. Se descargó y quedó en tu carpeta.";
      } catch (err) {
        aviso.textContent = "No se pudo generar. Recarga la página e inténtalo de nuevo.";
      }
      boton.disabled = false;
      boton.innerHTML = antes;
    });
  });
})();

// Despedida: se abre desde el botón y la pantalla de acceso se descubre después.
(function () {
  var telon = document.querySelector(".despedida");
  var form = document.querySelector("form[data-salir]");
  if (!telon || !form) return;
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var ido = false, espera = null;
  function irse() {
    if (ido) return;
    ido = true;
    clearTimeout(espera);
    try { sessionStorage.setItem("sidarc-saliendo", "1"); } catch (e) {}
    form.submit();
  }
  form.addEventListener("submit", function (e) {
    // Con calificaciones sin guardar, el navegador pregunta primero; sin cortina encima.
    if (document.documentElement.dataset.sinGuardar) return;
    e.preventDefault();
    if (!telon.hidden) return;
    var r = form.getBoundingClientRect();
    telon.style.setProperty("--ox", (r.left + r.width / 2) + "px");
    telon.style.setProperty("--oy", (r.top + r.height / 2) + "px");
    telon.hidden = false;
    telon.focus();
    espera = setTimeout(irse, quieto ? 900 : 1900);
  });
  telon.addEventListener("click", irse);
  telon.addEventListener("keydown", function (e) { if (e.key === "Escape" || e.key === "Enter") irse(); });
  // Al volver con «Atrás» no debe quedar la cortina puesta.
  window.addEventListener("pageshow", function (e) { if (e.persisted) window.location.reload(); });
})();
