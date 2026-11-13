/* Dibujo de los pies editable (web/ficha/pies.html).
 *
 * El podólogo elige un símbolo de la simbología y hace clic sobre una de las cuatro vistas.
 * Las marcas se guardan en el campo oculto `marcas` como JSON [{simbolo, vista, x, y}], con
 * x e y de 0 a 1 dentro de la vista, y viajan con el formulario de la atención. Clic sobre una
 * marca la quita. Se inicia también en el contenido que trae htmx (los modales).
 */
(function () {
  function iniciar(raiz) {
    if (raiz.dataset.listo) return;
    raiz.dataset.listo = '1';
    // Tamaño de cada símbolo sobre el dibujo: lo fija apps/web/pies.py (data-tamano).
    const TAMANO = Number(raiz.dataset.tamano) || 22;
    const campo = raiz.querySelector('[data-marcas]');
    const lienzo = raiz.querySelector('[data-lienzo]');
    const capa = raiz.querySelector('[data-capa-marcas]');
    const lista = raiz.querySelector('[data-lista-marcas]');
    const botones = [...raiz.querySelectorAll('[data-simbolo]')];
    const nombres = Object.fromEntries(botones.map((b) => [b.dataset.simbolo, b.textContent.trim()]));
    const zonas = Object.fromEntries(
      [...raiz.querySelectorAll('[data-zona]')].map((z) => [z.dataset.zona, z])
    );
    let marcas = JSON.parse(campo.value || '[]');
    let elegido = null;

    const nombreVista = (codigo) => zonas[codigo].dataset.nombre;

    function dibujar() {
      campo.value = JSON.stringify(marcas);
      capa.replaceChildren();
      lista.replaceChildren();
      marcas.forEach((m, indice) => {
        const zona = zonas[m.vista];
        const modelo = botones.find((b) => b.dataset.simbolo === m.simbolo).querySelector('svg');
        const svg = modelo.cloneNode(true);
        const x = Number(zona.dataset.x0) + m.x * Number(zona.dataset.ancho) - TAMANO / 2;
        const y = m.y * Number(zona.dataset.alto) - TAMANO / 2;
        svg.setAttribute('x', x.toFixed(1));
        svg.setAttribute('y', y.toFixed(1));
        svg.setAttribute('width', TAMANO);
        svg.setAttribute('height', TAMANO);
        svg.removeAttribute('aria-hidden');
        svg.classList.add('cursor-pointer');
        svg.dataset.indice = indice;
        const titulo = document.createElementNS('http://www.w3.org/2000/svg', 'title');
        titulo.textContent = `${nombres[m.simbolo]} · ${nombreVista(m.vista)} (clic para quitar)`;
        svg.prepend(titulo);
        capa.appendChild(svg);

        const item = document.createElement('li');
        item.className = 'flex items-center gap-1';
        item.textContent = `${nombres[m.simbolo]} · ${nombreVista(m.vista)}`;
        const quitar = document.createElement('button');
        quitar.type = 'button';
        quitar.className = 'text-peligro hover:underline';
        quitar.textContent = 'quitar';
        quitar.dataset.indice = indice;
        item.append(' ', quitar);
        lista.appendChild(item);
      });
      if (!marcas.length) {
        const vacio = document.createElement('li');
        vacio.className = 'text-texto-tenue';
        vacio.textContent = elegido ? 'Haz clic sobre el pie para marcar.' : 'Elige un símbolo para empezar a marcar.';
        lista.appendChild(vacio);
      }
    }

    botones.forEach((boton) =>
      boton.addEventListener('click', () => {
        elegido = elegido === boton.dataset.simbolo ? null : boton.dataset.simbolo;
        botones.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.simbolo === elegido)));
        dibujar();
      })
    );

    lienzo.addEventListener('click', (evento) => {
      const marca = evento.target.closest('[data-indice]');
      if (marca) {
        marcas.splice(Number(marca.dataset.indice), 1);
        dibujar();
        return;
      }
      const zona = evento.target.closest('[data-zona]');
      if (!zona || !elegido) return;
      const punto = lienzo.createSVGPoint();
      punto.x = evento.clientX;
      punto.y = evento.clientY;
      const p = punto.matrixTransform(lienzo.getScreenCTM().inverse());
      const x = (p.x - Number(zona.dataset.x0)) / Number(zona.dataset.ancho);
      const y = p.y / Number(zona.dataset.alto);
      const acotar = (v) => Math.min(1, Math.max(0, Math.round(v * 1000) / 1000));
      marcas.push({ simbolo: elegido, vista: zona.dataset.zona, x: acotar(x), y: acotar(y) });
      dibujar();
    });

    lista.addEventListener('click', (evento) => {
      const quitar = evento.target.closest('button[data-indice]');
      if (!quitar) return;
      marcas.splice(Number(quitar.dataset.indice), 1);
      dibujar();
    });

    dibujar();
  }

  function buscar(raiz) {
    raiz.querySelectorAll('[data-dibujo-pies][data-editable]').forEach(iniciar);
  }
  document.addEventListener('DOMContentLoaded', () => buscar(document));
  document.addEventListener('htmx:load', (evento) => buscar(evento.target));
  window.MyPodoPies = { iniciar };
})();
