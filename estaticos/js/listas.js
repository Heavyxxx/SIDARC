// Listas desplegables de SIDARC. El <select> original se queda (es el que se envía);
// sin JavaScript se usa tal cual.
(function () {
  var abierta = null, cuenta = 0;

  function cerrar(devolver) {
    if (!abierta) return;
    var a = abierta;
    abierta = null;
    a.boton.setAttribute("aria-expanded", "false");
    a.panel.classList.remove("a-la-vista");
    setTimeout(function () { a.panel.remove(); }, 180);
    if (devolver) a.boton.focus({ preventScroll: true });
  }

  function colocar() {
    if (!abierta) return;
    var r = abierta.boton.getBoundingClientRect(), p = abierta.panel;
    var alto = window.innerHeight, ancho = document.documentElement.clientWidth;
    p.style.minWidth = r.width + "px";
    p.style.maxHeight = "";
    var abajo = alto - r.bottom - 12, arriba = r.top - 12;
    var haciaArriba = abajo < Math.min(p.scrollHeight, 220) && arriba > abajo;
    p.classList.toggle("hacia-arriba", haciaArriba);
    p.style.maxHeight = Math.min(300, haciaArriba ? arriba : abajo) + "px";
    p.style.left = Math.max(8, Math.min(r.left, ancho - p.offsetWidth - 8)) + "px";
    p.style.top = (haciaArriba ? r.top - p.offsetHeight - 6 : r.bottom + 6) + "px";
  }

  function preparar(select) {
    var id = select.id || "lista-" + (++cuenta);
    select.id = id;
    var caja = document.createElement("span"), boton = document.createElement("button");
    var valor = document.createElement("span"), flecha = document.createElement("i");
    caja.className = "lista-propia";
    boton.type = "button";
    boton.className = "lista-boton";
    boton.id = id + "-boton";
    boton.disabled = select.disabled;
    boton.setAttribute("aria-haspopup", "listbox");
    boton.setAttribute("aria-expanded", "false");
    valor.id = id + "-valor";
    flecha.setAttribute("aria-hidden", "true");
    boton.append(valor, flecha);
    var rotulo = document.querySelector('label[for="' + id + '"]');
    if (rotulo) {
      rotulo.id = rotulo.id || id + "-rotulo";
      boton.setAttribute("aria-labelledby", rotulo.id + " " + valor.id);
      rotulo.addEventListener("click", function (e) { e.preventDefault(); boton.focus(); });
    }
    select.parentNode.insertBefore(caja, select);
    caja.append(select, boton);
    select.classList.add("solo-lector");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");

    function rotular() {
      var o = select.options[select.selectedIndex];
      valor.textContent = o ? o.text : "";
    }
    rotular();
    select.addEventListener("change", rotular);
    window.addEventListener("pageshow", rotular);

    function abrir() {
      cerrar();
      var panel = document.createElement("ul"), activa = Math.max(0, select.selectedIndex), tecleado = "", reloj = null;
      panel.className = "lista-panel";
      panel.setAttribute("role", "listbox");
      panel.tabIndex = -1;
      if (rotulo) panel.setAttribute("aria-labelledby", rotulo.id);
      var opciones = Array.from(select.options).map(function (o, i) {
        var li = document.createElement("li");
        li.id = id + "-op-" + i;
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", i === select.selectedIndex);
        li.textContent = o.text;
        li.addEventListener("click", function () { elegir(i); });
        li.addEventListener("pointermove", function () { marcar(i, false); });
        panel.appendChild(li);
        return li;
      });
      function marcar(i, mover) {
        activa = Math.max(0, Math.min(opciones.length - 1, i));
        opciones.forEach(function (li, n) { li.classList.toggle("activa", n === activa); });
        panel.setAttribute("aria-activedescendant", opciones[activa].id);
        if (mover) opciones[activa].scrollIntoView({ block: "nearest" });
      }
      function elegir(i) {
        var cambia = i !== select.selectedIndex;
        select.selectedIndex = i;
        cerrar(true);
        if (cambia) {
          select.dispatchEvent(new Event("input", { bubbles: true }));
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
      panel.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown") marcar(activa + 1, true);
        else if (e.key === "ArrowUp") marcar(activa - 1, true);
        else if (e.key === "Home") marcar(0, true);
        else if (e.key === "End") marcar(opciones.length - 1, true);
        else if (e.key === "Enter" || e.key === " ") elegir(activa);
        else if (e.key === "Escape") cerrar(true);
        else if (e.key === "Tab") { cerrar(true); return; }
        else if (e.key.length === 1) {
          // Escribir las primeras letras salta a la opción.
          clearTimeout(reloj);
          tecleado += e.key.toLowerCase();
          reloj = setTimeout(function () { tecleado = ""; }, 600);
          var n = opciones.findIndex(function (li) { return li.textContent.toLowerCase().indexOf(tecleado) === 0; });
          if (n >= 0) marcar(n, true);
          return;
        } else return;
        e.preventDefault();
        e.stopPropagation();
      });
      document.body.appendChild(panel);
      abierta = { boton: boton, panel: panel };
      boton.setAttribute("aria-expanded", "true");
      colocar();
      marcar(activa, true);
      panel.focus({ preventScroll: true });
      requestAnimationFrame(function () { panel.classList.add("a-la-vista"); });
    }

    boton.addEventListener("click", function () {
      if (abierta && abierta.boton === boton) cerrar(true); else abrir();
    });
    boton.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); abrir(); }
    });
  }

  document.querySelectorAll("body.interfaz select:not([multiple])").forEach(preparar);
  document.addEventListener("pointerdown", function (e) {
    if (abierta && !abierta.panel.contains(e.target) && !abierta.boton.contains(e.target)) cerrar();
  });
  window.addEventListener("resize", colocar);
  window.addEventListener("scroll", function (e) { if (abierta && e.target !== abierta.panel) colocar(); }, true);
})();
