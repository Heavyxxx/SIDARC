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
    if (!e.target.closest("[data-menu]")) return;
    poner(!abierto());
    // En celular el menú tapa la página: el foco entra con él y regresa al botón.
    if (!chico.matches) return;
    var destino = abierto() ? document.querySelector(".lado-cerrar") : botones[0];
    // Un instante de espera: mientras sigue oculto no puede recibir el foco.
    if (destino) setTimeout(function () { destino.focus({ preventScroll: true }); }, 60);
  });
  // Al volver con "Atrás", el menú del celular no debe seguir abierto.
  window.addEventListener("pageshow", function () { raiz.classList.remove("menu-movil"); marcar(); });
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
