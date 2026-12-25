// Captura de calificaciones: pegar desde Excel, vista previa de la final y NP.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("[data-captura]");
  if (!form || !form.querySelector("[data-np]")) return;  // acta cerrada: nada que editar
  var filas = Array.from(form.querySelectorAll("tr[data-matricula]"));
  var cambios = false;

  // Misma regla de redondeo que el servidor; aquí solo es una vista previa.
  function redondear(total) {
    var d = form.dataset;
    total = Math.round(total * 10000) / 10000;
    if (d.entero !== "1") return total.toFixed(1);
    var base = Math.floor(total);
    var sube = Math.round((total - base) * 10000) / 10000 >= parseFloat(d.desde) &&
      (d.reprobatorias === "1" || total >= parseFloat(d.minima));
    return String(sube ? base + 1 : base);
  }

  function refrescar(fila) {
    var np = fila.querySelector("[data-np]").checked;
    var total = 0, completa = true;
    fila.querySelectorAll("input.nota").forEach(function (campo) {
      campo.disabled = np;
      var v = parseFloat(campo.value.replace(",", "."));
      if (isNaN(v) || v < 0 || v > parseFloat(form.dataset.escala)) completa = false;
      else total += v * parseFloat(campo.dataset.peso) / 100;
    });
    var salida = fila.querySelector("[data-final]");
    if (salida) salida.textContent = np ? "NP" : completa ? redondear(total) : "—";
  }

  function contar() {
    var listas = filas.filter(function (f) {
      return f.querySelector("[data-np]").checked ||
        Array.from(f.querySelectorAll("input.nota")).every(function (c) { return c.value.trim() !== ""; });
    }).length;
    var texto = document.querySelector("[data-conteo]");
    if (texto) texto.textContent = listas + " de " + filas.length + " capturados";
  }

  form.addEventListener("input", function (e) {
    var fila = e.target.closest("tr[data-matricula]");
    if (fila) { cambios = true; document.documentElement.dataset.sinGuardar = "1"; refrescar(fila); contar(); }
  });

  // Enter baja a la misma columna del siguiente alumno.
  form.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || !e.target.matches("input.nota")) return;
    e.preventDefault();
    var col = e.target.dataset.col;
    var i = filas.indexOf(e.target.closest("tr"));
    var siguiente = filas[i + (e.shiftKey ? -1 : 1)];
    if (siguiente) siguiente.querySelector('input.nota[data-col="' + col + '"]').focus();
  });

  form.addEventListener("paste", function (e) {
    if (!e.target.matches("input.nota")) return;
    var texto = (e.clipboardData || window.clipboardData).getData("text");
    var renglones = texto.replace(/\r/g, "").split("\n").filter(function (r) { return r.trim() !== ""; });
    if (renglones.length < 2 && texto.indexOf("\t") === -1) return;
    e.preventDefault();
    var col = parseInt(e.target.dataset.col, 10);
    var inicio = filas.indexOf(e.target.closest("tr"));
    var puestos = 0;
    renglones.forEach(function (renglon, n) {
      var celdas = renglon.split("\t").map(function (c) { return c.trim(); });
      // Si el renglón trae la matrícula, se busca a esa persona; si no, se llena hacia abajo.
      var porMatricula = filas.find(function (f) { return celdas.indexOf(f.dataset.matricula) !== -1; });
      var fila = porMatricula || (celdas.some(function (c) { return /^SIM-/i.test(c); }) ? null : filas[inicio + n]);
      var valores = celdas.filter(function (c) { return /^(\d+([.,]\d+)?|NP)$/i.test(c); });
      if (!fila || !valores.length) return;
      var campos = Array.from(fila.querySelectorAll("input.nota"));
      if (/^NP$/i.test(valores[0])) {
        fila.querySelector("[data-np]").checked = true;
      } else {
        fila.querySelector("[data-np]").checked = false;
        var desde = porMatricula ? 0 : col;
        valores.slice(0, campos.length - desde).forEach(function (v, k) { campos[desde + k].value = v.replace(",", "."); });
      }
      puestos += 1;
      refrescar(fila);
    });
    cambios = true;
    document.documentElement.dataset.sinGuardar = "1";
    contar();
    var aviso = document.querySelector("[data-pegado]");
    if (aviso) aviso.textContent = "Se llenaron " + puestos + " filas de " + renglones.length + " pegadas. Revisa y guarda.";
  });

  // Demostración: llena al azar solo las casillas vacías. No guarda nada.
  var azar = form.querySelector("[data-aleatorio]");
  if (azar) azar.addEventListener("click", function () {
    var minima = parseFloat(azar.dataset.minima), escala = parseFloat(azar.dataset.escala), puestas = 0;
    filas.forEach(function (fila) {
      if (fila.querySelector("[data-np]").checked) return;
      // Casi siempre aprueba; de vez en cuando no, para que se vea cómo llega.
      var reprueba = Math.random() < 0.08;
      fila.querySelectorAll("input.nota").forEach(function (campo) {
        if (campo.value.trim() !== "") return;
        var desde = reprueba ? minima - escala * 0.2 : minima + escala * 0.1;
        var hasta = reprueba ? minima - escala * 0.05 : escala;
        campo.value = (desde + Math.random() * (hasta - desde)).toFixed(1);
        puestas += 1;
      });
      refrescar(fila);
    });
    if (puestas) { cambios = true; document.documentElement.dataset.sinGuardar = "1"; }
    contar();
    form.querySelector("[data-relleno]").textContent = puestas
      ? "Se llenaron " + puestas + " casillas. Guarda el borrador o revisa el cierre."
      : "No quedaban casillas vacías.";
  });

  form.addEventListener("submit", function () { cambios = false; });
  var reinicio = document.querySelector("[data-reiniciar]");
  if (reinicio) reinicio.addEventListener("submit", function () { cambios = false; });
  window.addEventListener("beforeunload", function (e) { if (cambios) e.preventDefault(); });
  filas.forEach(refrescar);
  contar();
  if (form.hasAttribute("data-importado")) { cambios = true; document.documentElement.dataset.sinGuardar = "1"; }
});

// Subir Excel o CSV: se puede arrastrar; al elegirlo se lee de una vez.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("[data-subida]");
  if (!form) return;
  var zona = form.querySelector(".zona"), campo = form.querySelector("input[type=file]");
  form.querySelector("[data-subir]").hidden = true;
  function enviar() {
    if (!campo.files.length) return;
    zona.querySelector("[data-zona-texto]").textContent = "Leyendo " + campo.files[0].name + "…";
    form.requestSubmit();
  }
  campo.addEventListener("change", enviar);
  ["dragenter", "dragover"].forEach(function (t) {
    zona.addEventListener(t, function (e) { e.preventDefault(); zona.classList.add("encima"); });
  });
  ["dragleave", "drop"].forEach(function (t) {
    zona.addEventListener(t, function (e) { e.preventDefault(); zona.classList.remove("encima"); });
  });
  zona.addEventListener("drop", function (e) {
    if (!e.dataTransfer.files.length) return;
    campo.files = e.dataTransfer.files;
    enviar();
  });
});

// Reinscripción: no dejar marcar más recursamientos de los permitidos.
document.addEventListener("change", function (e) {
  var form = e.target.closest("[data-reinscripcion]");
  if (!form || e.target.name !== "recursar") return;
  var marcadas = form.querySelectorAll('input[name="recursar"]:checked').length;
  form.querySelectorAll('input[name="recursar"]:not(:checked)').forEach(function (c) {
    if (!c.closest(".no-disponible")) c.disabled = marcadas >= parseInt(form.dataset.maximo, 10);
  });
});

document.addEventListener("click", function (e) {
  var boton = e.target.closest("[data-marcar]");
  if (!boton) return;
  document.querySelectorAll('input[name="presente"]').forEach(function (c) { c.checked = boton.dataset.marcar === "todos"; });
});
