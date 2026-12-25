// Subir Excel o CSV: el archivo se queda a la vista, se lee con animación y la tabla se llena sola.
// Sin JavaScript el formulario se envía normal y el servidor muestra lo mismo.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("[data-subida]");
  var caja = document.querySelector(".lectura");
  if (!form || !caja || !caja.showModal || !window.fetch || !window.DataTransfer) return;
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var zona = form.querySelector(".zona"), campo = form.querySelector("input[type=file]");
  var elegido = form.querySelector(".elegido"), subir = form.querySelector("[data-subir]");
  var tabla = document.querySelector("[data-captura]");
  var barra = document.querySelector(".pendiente-guardar");
  var titulo = caja.querySelector("h2"), detalle = caja.querySelector(".lectura-detalle");
  var cifras = caja.querySelector(".lectura-cifras"), ver = caja.querySelector("[data-ver]");
  var ocupado = false, leido = null;

  function pintar() {
    var archivo = campo.files[0];
    zona.hidden = !!archivo;
    elegido.hidden = !archivo;
    subir.hidden = !archivo;
    elegido.classList.remove("leido");
    if (!archivo) return;
    elegido.querySelector("[data-nombre]").textContent = archivo.name;
    elegido.querySelector("[data-peso]").textContent = Math.max(1, Math.round(archivo.size / 1024)) + " KB · listo para subir";
    elegido.querySelector(".tipo-archivo").textContent = archivo.name.split(".").pop().slice(0, 4).toUpperCase();
  }
  campo.addEventListener("change", pintar);
  form.querySelector(".quitar").addEventListener("click", function () { campo.value = ""; pintar(); campo.focus(); });
  ["dragenter", "dragover", "dragleave", "drop"].forEach(function (tipo) {
    form.addEventListener(tipo, function (e) {
      e.preventDefault();
      zona.classList.toggle("encima", tipo === "dragenter" || tipo === "dragover");
    });
  });
  form.addEventListener("drop", function (e) {
    if (!e.dataTransfer.files.length) return;
    campo.files = e.dataTransfer.files;
    pintar();
    subir.focus();
  });
  pintar();

  function espera(ms) { return new Promise(function (listo) { setTimeout(listo, quieto ? 0 : ms); }); }

  function fase(cual, texto, pista) {
    caja.dataset.fase = cual;
    titulo.textContent = texto;
    detalle.textContent = pista || "";
    ver.textContent = cual === "error" ? "Elegir otro archivo" : "Ver en la tabla";
    ver.hidden = cual === "leyendo";
  }

  function cifra(numero, texto, clase) {
    var li = document.createElement("li"), b = document.createElement("b");
    li.className = clase;
    b.textContent = numero;
    li.append(b, " " + texto);
    cifras.appendChild(li);
  }

  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    if (ocupado || !campo.files.length) return;
    ocupado = true;
    leido = null;
    cifras.textContent = "";
    fase("leyendo", "Abriendo el archivo", campo.files[0].name);
    caja.showModal();
    var pasos = ["Buscando a tus alumnos", "Leyendo calificaciones", "Revisando que todo cuadre"], n = 0;
    var reloj = setInterval(function () { if (n < pasos.length) titulo.textContent = pasos[n++]; }, 650);
    try {
      var peticion = fetch(location.href, { method: "POST", body: new FormData(form), credentials: "same-origin" });
      var respuestas = await Promise.all([peticion, espera(2400)]);
      var pagina = new DOMParser().parseFromString(await respuestas[0].text(), "text/html");
      var resultado = pagina.querySelector(".resultado-archivo");
      if (!resultado) {
        var motivo = pagina.querySelector("main > .alerta.error");
        var fallo = new Error(motivo ? motivo.textContent.trim() : "Recarga la página e inténtalo de nuevo.");
        fallo.vacio = !!motivo && motivo.dataset.tipo === "vacio";
        throw fallo;
      }
      var d = resultado.dataset;
      leido = { pagina: pagina, resultado: resultado };
      fase("listo", "Documento leído", d.leidas + " de " + d.total + " alumnos encontrados");
      cifra(d.leidas - d.error, "correctas", "bien");
      if (+d.error) cifra(d.error, "por corregir", "mal");
      if (+d.sindato) cifra(d.sindato, "sin dato", "");
      if (+d.sueltas) cifra(d.sueltas, "renglones sin usar", "");
    } catch (error) {
      fase("error", error.vacio ? "Falta llenarla" : "No se pudo leer", error.message);
    }
    clearInterval(reloj);
    ocupado = false;
    ver.focus();
  });

  // La barra dice si ya se puede guardar o qué falta por corregir.
  var cargadas = 0;
  function malas() {
    var maximo = parseFloat(tabla.dataset.escala);
    return Array.from(tabla.querySelectorAll("tr[data-matricula]")).filter(function (fila) {
      if (fila.querySelector("[data-np]").checked) return false;
      var valores = Array.from(fila.querySelectorAll("input.nota")).map(function (c) { return c.value.trim(); });
      if (valores.every(function (v) { return v === ""; })) return false;
      return valores.some(function (v) {
        var n = Number(v.replace(",", "."));
        return v === "" || !(n >= 0 && n <= maximo);
      });
    });
  }
  function revisar() {
    if (barra.hidden) return;
    var faltan = malas();
    barra.querySelector("span").textContent = faltan.length
      ? faltan.length + " por corregir antes de guardar"
      : cargadas + " calificaciones sin guardar";
    barra.querySelector("[data-guardar]").textContent = faltan.length ? "Ir a corregir" : "Guardar borrador";
    barra.classList.toggle("con-falta", faltan.length > 0);
  }
  tabla.addEventListener("input", function (e) {
    var fila = e.target.closest("tr.con-error");
    if (fila && malas().indexOf(fila) === -1) {
      fila.classList.remove("con-error");
      var texto = fila.querySelector(".error-fila");
      if (texto) texto.remove();
    }
    revisar();
  });

  // La tabla se llena de una vez y se descubre con un desvanecido: ligero también en celular.
  async function llenar(pagina, resultado) {
    var previo = document.querySelector(".resultado-archivo");
    if (previo) previo.remove();
    var aviso = document.importNode(resultado, true);
    tabla.before(aviso);
    var porMatricula = {};
    tabla.querySelectorAll("tr[data-matricula]").forEach(function (f) {
      f.classList.remove("llega");
      porMatricula[f.dataset.matricula] = f;
    });
    var puestas = [];
    pagina.querySelectorAll("[data-captura] tr.importada, [data-captura] tr.con-error").forEach(function (origen) {
      var fila = porMatricula[origen.dataset.matricula];
      if (!fila) return;
      origen.querySelectorAll("input[name]").forEach(function (de) {
        var a = fila.querySelector('input[name="' + de.name + '"]');
        if (de.type === "checkbox") a.checked = de.hasAttribute("checked");
        else a.value = de.getAttribute("value") || "";
      });
      var viejo = fila.querySelector(".error-fila"), nuevo = origen.querySelector(".error-fila");
      if (viejo) viejo.remove();
      if (nuevo) fila.cells[0].firstElementChild.appendChild(document.importNode(nuevo, true));
      fila.classList.toggle("con-error", origen.classList.contains("con-error"));
      fila.classList.toggle("importada", !origen.classList.contains("con-error"));
      fila.style.setProperty("--n", Math.min(puestas.length, 10)); // solo se escalonan las que se ven
      puestas.push(fila);
    });
    tabla.dispatchEvent(new CustomEvent("captura:llenado"));
    cargadas = puestas.length;
    barra.hidden = false;
    revisar();
    puestas.forEach(function (fila) { fila.classList.add("llega"); });
    aviso.scrollIntoView({ behavior: quieto ? "auto" : "smooth", block: "start" });
  }

  ver.addEventListener("click", function () {
    var datos = leido;
    caja.close();
    if (!datos) { campo.value = ""; pintar(); campo.click(); return; }
    elegido.classList.add("leido");
    elegido.querySelector("[data-peso]").textContent = "Leído · falta guardar";
    subir.hidden = true;
    llenar(datos.pagina, datos.resultado);
  });
  caja.addEventListener("cancel", function (e) { e.preventDefault(); if (!ocupado) ver.click(); });
  barra.querySelector("[data-guardar]").addEventListener("click", function () {
    var primera = malas()[0];
    if (primera) {
      primera.scrollIntoView({ behavior: quieto ? "auto" : "smooth", block: "center" });
      primera.querySelector("input.nota").focus({ preventScroll: true });
    } else tabla.querySelector('button[value="guardar"]').click();
  });
});
