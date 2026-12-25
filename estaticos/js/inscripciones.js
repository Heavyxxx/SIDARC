// Reinscripción paso a paso. Sin JavaScript se ven las tres partes juntas y funciona igual.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.querySelector("[data-reinscripcion]");
  if (!form) return;
  var pasos = Array.from(form.querySelectorAll("[data-paso]"));
  var indice = form.querySelector("[data-pasos]");
  var actual = 0;

  pasos.forEach(function (paso, n) {
    var li = document.createElement("li");
    li.textContent = paso.dataset.paso;
    indice.appendChild(li);
    var barra = document.createElement("div");
    barra.className = "paso-botones";
    if (n > 0) barra.appendChild(boton("Atrás", "boton secundario", n - 1));
    if (n < pasos.length - 1) barra.appendChild(boton("Continuar", "boton", n + 1));
    paso.appendChild(barra);
  });
  indice.hidden = false;
  form.classList.add("por-pasos");

  function boton(texto, clase, destino) {
    var b = document.createElement("button");
    b.type = "button"; b.className = clase; b.textContent = texto;
    b.addEventListener("click", function () { ir(destino, true); });
    return b;
  }

  function resumir() {
    var marcadas = Array.from(form.querySelectorAll('input[name="recursar"]:checked'));
    var total = form.querySelector("[data-total]");
    total.textContent = parseInt(total.dataset.base, 10) + marcadas.length;
    var lista = form.querySelector("[data-elegidas]");
    lista.hidden = !marcadas.length;
    lista.textContent = "Recursas: " + marcadas.map(function (c) { return c.dataset.nombre; }).join(", ");
    var tope = marcadas.length >= parseInt(form.dataset.maximo, 10);
    form.querySelectorAll('input[name="recursar"]:not(:checked)').forEach(function (c) {
      if (!c.closest(".no-disponible")) c.disabled = tope;
    });
  }

  function ir(n, enfocar) {
    actual = n;
    pasos.forEach(function (p, i) { p.hidden = i !== n; });
    Array.from(indice.children).forEach(function (li, i) {
      li.classList.toggle("hecho", i < n);
      if (i === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    });
    resumir();
    if (enfocar) pasos[n].querySelector("h2").focus();
  }

  // Enter no debe confirmar desde un paso anterior.
  form.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && actual < pasos.length - 1 && e.target.matches("input")) { e.preventDefault(); ir(actual + 1, true); }
  });
  form.addEventListener("change", resumir);
  ir(0, false);
});
