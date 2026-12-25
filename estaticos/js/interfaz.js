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

// Menú en escalera.
(function () {
  var raiz = document.documentElement;
  var boton = document.querySelector("button[data-menu][aria-controls]");
  var menu = document.getElementById("menu");
  if (!boton || !menu) return;
  var rotulo = boton.querySelector(".abrir-texto"), resto = document.querySelector(".contenido");
  // Cada peldaño sale un poco después y queda un poco más adentro que el anterior.
  var peldanos = menu.querySelectorAll("nav a, form button");
  peldanos.forEach(function (p, i) {
    p.style.setProperty("--i", i);
    p.style.setProperty("--r", peldanos.length - 1 - i);
  });
  var velo = document.querySelector(".velo");
  // En celular el menú tapa la página; en computadora convive con ella.
  var chico = window.matchMedia("(max-width: 900px)");
  function abierto() { return raiz.classList.contains("menu-abierto"); }
  function poner(si) {
    raiz.classList.toggle("menu-abierto", si);
    boton.setAttribute("aria-expanded", si);
    rotulo.textContent = si ? "Ocultar menú" : "Mostrar menú";
    // Lo que queda detrás del velo no se puede tocar ni recorrer con el teclado.
    if (resto) resto.inert = si && chico.matches;
  }
  // Solo en computadora se recuerda cómo lo dejaste.
  function recordado() {
    try { return !chico.matches && localStorage.getItem("sidarc-menu") === "abierto"; } catch (e) { return false; }
  }
  function pedir(si) {
    poner(si);
    if (!chico.matches) { try { localStorage.setItem("sidarc-menu", si ? "abierto" : "cerrado"); } catch (e) {} }
  }
  boton.addEventListener("click", function () { pedir(!abierto()); });
  if (velo) velo.addEventListener("click", function () { pedir(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !abierto()) return;
    if (chico.matches || menu.contains(e.target)) { pedir(false); boton.focus(); }
  });
  // Al volver con "Atrás" o al cambiar de tamaño, se respeta lo que toca.
  window.addEventListener("pageshow", function () { poner(recordado()); });
  chico.addEventListener("change", function () { poner(recordado()); });
  poner(recordado());
  // Las animaciones se activan después de pintar: al cambiar de sección el menú ya está puesto.
  requestAnimationFrame(function () { requestAnimationFrame(function () { raiz.classList.add("listo"); }); });
})();

// Descargas: se prepara, se entrega y se avisa. Sin JavaScript el archivo baja igual.
(function () {
  var caja = document.querySelector(".bajada");
  if (!caja || !window.fetch || !caja.showModal) return;
  var titulo = caja.querySelector("h2"), nombre = caja.querySelector(".bajada-nombre");
  var ayuda = caja.querySelector(".bajada-ayuda"), ver = caja.querySelector(".bajada-ver");
  var cerrar = caja.querySelector(".bajada-cerrar");
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var ocupado = false, direccion = null;

  cerrar.addEventListener("click", function () { caja.close(); });
  caja.addEventListener("cancel", function (e) { if (ocupado) e.preventDefault(); });
  caja.addEventListener("click", function (e) { if (e.target === caja && !ocupado) caja.close(); });

  function fase(cual, texto, detalle, pista) {
    caja.dataset.fase = cual;
    titulo.textContent = texto;
    nombre.textContent = detalle;
    ayuda.textContent = pista;
    cerrar.disabled = cual === "preparando";
  }

  async function refrescarCarpeta() {
    var carpeta = document.getElementById("emitidos");
    if (!carpeta) return;
    var pagina = new DOMParser().parseFromString(await (await fetch(location.href)).text(), "text/html");
    carpeta.innerHTML = pagina.getElementById("emitidos").innerHTML;
    var primero = carpeta.querySelector("li");
    if (primero) primero.classList.add("nuevo");
  }

  async function bajar(url, opciones, documento, tipo, nuevo) {
    if (ocupado) return;
    ocupado = true;
    ver.hidden = true;
    fase("preparando", "Preparando tu " + (tipo === "PDF" ? "documento" : "archivo"), documento, "Un momento…");
    caja.showModal();
    try {
      var inicio = Date.now();
      var res = await fetch(url, opciones);
      var clase = res.headers.get("content-type") || "";
      if (!res.ok || !/pdf|csv/.test(clase)) throw new Error();
      var archivo = (/filename="([^"]+)"/.exec(res.headers.get("content-disposition")) || [])[1] || "documento";
      var blob = await res.blob();
      // Un instante mínimo para que la preparación se alcance a ver.
      await new Promise(function (listo) { setTimeout(listo, quieto ? 0 : Math.max(0, 1100 - (Date.now() - inicio))); });
      if (direccion) URL.revokeObjectURL(direccion);
      direccion = URL.createObjectURL(blob);
      var liga = document.createElement("a");
      liga.href = direccion;
      liga.download = archivo;
      document.body.appendChild(liga);
      liga.click();
      liga.remove();
      ocupado = false;
      fase("listo", "Descarga completa", archivo,
        "Quedó en tu carpeta de Descargas." + (nuevo && document.getElementById("emitidos") ? " También en «Tu carpeta»." : ""));
      if (tipo === "PDF") { ver.href = direccion; ver.hidden = false; }
      cerrar.focus();
      if (nuevo) refrescarCarpeta().catch(function () {});
    } catch (err) {
      ocupado = false;
      fase("error", "No se pudo descargar", documento, "Recarga la página e inténtalo de nuevo.");
      cerrar.focus();
    }
  }

  document.addEventListener("submit", function (e) {
    var form = e.target.closest("form[data-bajar]");
    if (!form) return;
    e.preventDefault();
    bajar(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin" },
      form.dataset.documento, form.dataset.tipo || "PDF", true);
  });
  document.addEventListener("click", function (e) {
    var liga = e.target.closest("a[data-bajar]");
    if (!liga || e.button || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    bajar(liga.href, { credentials: "same-origin" }, liga.dataset.documento, liga.dataset.tipo || "PDF", false);
  });
})();

// Salir: la plataforma pregunta (no el navegador) y luego se despide.
(function () {
  var telon = document.querySelector(".despedida");
  var form = document.querySelector("form[data-salir]");
  var dialogo = document.querySelector(".confirmar-salida");
  if (!telon || !form || !dialogo || !dialogo.showModal) return;
  var raiz = document.documentElement;
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var ido = false, espera = null, seguir = null;

  function preguntar(titulo, texto, boton, accion) {
    dialogo.querySelector("[data-titulo]").textContent = titulo;
    dialogo.querySelector("[data-texto]").textContent = texto;
    dialogo.querySelector("[data-confirmar]").textContent = boton;
    seguir = accion;
    dialogo.showModal();
    dialogo.querySelector("[data-quedarme]").focus();
  }
  dialogo.querySelector("[data-quedarme]").addEventListener("click", function () { dialogo.close(); });
  dialogo.addEventListener("click", function (e) { if (e.target === dialogo) dialogo.close(); });
  dialogo.querySelector("[data-confirmar]").addEventListener("click", function () {
    delete raiz.dataset.sinGuardar;  // ya se avisó aquí: el navegador no vuelve a preguntar
    dialogo.close();
    seguir();
  });

  function irse() {
    if (ido) return;
    ido = true;
    clearTimeout(espera);
    try { sessionStorage.setItem("sidarc-saliendo", "1"); } catch (e) {}
    // La cortina ya cubre el cambio: sin transición de página, que el acceso no admite.
    var sin = document.createElement("style");
    sin.textContent = "@view-transition { navigation: none; }";
    document.head.appendChild(sin);
    form.submit();
  }
  function despedir() {
    var r = form.getBoundingClientRect();
    telon.style.setProperty("--ox", (r.width ? r.left + r.width / 2 : 0) + "px");
    telon.style.setProperty("--oy", (r.width ? r.top + r.height / 2 : window.innerHeight) + "px");
    telon.hidden = false;
    telon.focus();
    espera = setTimeout(irse, quieto ? 900 : 1900);
  }
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!telon.hidden) return;
    preguntar("¿Cerrar sesión?",
      raiz.dataset.sinGuardar ? "Tienes calificaciones sin guardar. Si sales ahora, se pierden."
        : "Tendrás que volver a escribir tu correo y contraseña.",
      "Cerrar sesión", despedir);
  });
  // Con calificaciones sin guardar, también se pregunta aquí antes de cambiar de pantalla.
  document.addEventListener("click", function (e) {
    var liga = e.target.closest("a[href]");
    if (!raiz.dataset.sinGuardar || !liga || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (liga.origin !== location.origin || liga.hasAttribute("data-bajar") || liga.hasAttribute("download") || liga.getAttribute("href").charAt(0) === "#") return;
    e.preventDefault();
    preguntar("¿Salir sin guardar?", "Las calificaciones que no has guardado se pierden.", "Salir sin guardar",
      function () { location.href = liga.href; });
  });
  telon.addEventListener("click", irse);
  telon.addEventListener("keydown", function (e) { if (e.key === "Escape" || e.key === "Enter") irse(); });
  // Al volver con «Atrás» no debe quedar la cortina puesta.
  window.addEventListener("pageshow", function (e) { if (e.persisted) window.location.reload(); });
})();
