/* MyPodo — comportamiento común de todas las páginas, junto a htmx.
 *
 * Las páginas las arma Django y htmx las actualiza por partes; aquí solo queda lo que tiene que
 * pasar en el navegador: avisos (toasts), el diálogo modal, el menú en el celular y un par de
 * ayudas de formulario. No hay scripts en línea: la CSP solo permite archivos de este sitio.
 */
(function () {
  // ---- Avisos ----
  function aviso(texto, tipo = 'success') {
    let host = document.querySelector('[data-avisos]');
    if (!host) {
      host = document.createElement('div');
      host.dataset.avisos = '';
      host.className = 'fixed bottom-4 right-4 z-50 flex max-w-sm flex-col gap-2';
      host.setAttribute('role', 'status');
      document.body.appendChild(host);
    }
    const colores = {
      success: 'bg-exito text-white',
      warning: 'bg-aviso text-white',
      danger: 'bg-peligro text-white',
      info: 'bg-info text-white',
    };
    const el = document.createElement('div');
    el.className = `rounded-md px-4 py-3 text-sm font-medium shadow-lg ${colores[tipo] || colores.info}`;
    el.textContent = texto;
    host.appendChild(el);
    setTimeout(() => el.remove(), 5000);
  }

  // El servidor manda avisos con la cabecera HX-Trigger: {"aviso": {"texto": "...", "tipo": "..."}}
  document.body.addEventListener('aviso', (e) => aviso(e.detail.texto, e.detail.tipo));
  // Mensajes de Django que vienen en la página (después de una redirección).
  document.querySelectorAll('[data-mensaje]').forEach((m) => {
    aviso(m.dataset.mensaje, m.dataset.tipo);
    m.remove();
  });
  document.body.addEventListener('htmx:responseError', (e) => {
    const estado = e.detail.xhr.status;
    aviso(
      estado === 403 || estado === 404
        ? 'No tienes acceso a eso o ya no existe.'
        : 'No se pudo completar la acción. Intenta de nuevo.',
      'danger'
    );
  });
  document.body.addEventListener('htmx:sendError', () =>
    aviso('Sin conexión con el servidor. Revisa tu red e intenta de nuevo.', 'danger')
  );

  // ---- Diálogo modal: su contenido lo trae htmx al #modal-contenido ----
  const modal = document.getElementById('modal');
  document.body.addEventListener('htmx:afterSwap', (e) => {
    if (modal && e.detail.target.id === 'modal-contenido' && !modal.open) modal.showModal();
  });
  document.body.addEventListener('cerrarModal', () => modal && modal.open && modal.close());
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-cerrar-modal]') && modal) modal.close();
    // Clic en el fondo oscuro (fuera del contenido) también cierra.
    if (e.target === modal) modal.close();
  });

  // ---- Menú lateral en el celular ----
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-menu]');
    const menu = document.getElementById('menu-lateral');
    if (!menu) return;
    if (boton) {
      const abierto = menu.classList.toggle('-translate-x-full') === false;
      boton.setAttribute('aria-expanded', String(abierto));
    } else if (!e.target.closest('#menu-lateral') && !menu.classList.contains('-translate-x-full')
               && window.matchMedia('(max-width: 1023px)').matches) {
      menu.classList.add('-translate-x-full');
    }
  });

  // ---- Ayudas de formulario ----
  // Muestra un bloque según el valor de un select: <select data-muestra="otra" data-objetivo="#id">
  function alternar(select) {
    const objetivo = document.querySelector(select.dataset.objetivo);
    if (objetivo) objetivo.hidden = select.value !== select.dataset.muestra;
  }
  document.addEventListener('change', (e) => {
    if (e.target.matches('select[data-muestra]')) alternar(e.target);
  });
  document.body.addEventListener('htmx:load', (e) =>
    e.target.querySelectorAll('select[data-muestra]').forEach(alternar)
  );
  // "Ver anteriores": muestra el bloque oculto que está justo antes del botón.
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-revelar]');
    if (!boton) return;
    boton.previousElementSibling.hidden = false;
    boton.remove();
  });

  window.MyPodo = { aviso };
})();
