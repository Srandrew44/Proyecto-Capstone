/** Sistema de diseño de MyPodo (30/10/2026): azul índigo de base, naranja para las acciones
 * principales y títulos en Poppins, al estilo de los sitios de clínicas. `acento` (naranja
 * oscuro) es el de los botones y textos: cumple contraste AA con blanco; `acento-vivo` es solo
 * para detalles decorativos (íconos, subrayados, franjas). */
module.exports = {
  content: [
    '../apps/**/templates/**/*.html',
    '../templates/**/*.html',
    '../apps/web/static/web/js/**/*.js',
    '../apps/**/templatetags/*.py',
    '../apps/web/*.py',
  ],
  theme: {
    extend: {
      colors: {
        primario: { DEFAULT: '#3b3f9e', oscuro: '#2a2d78', claro: '#eceefb', violeta: '#5a3fa6' },
        acento: { DEFAULT: '#c2410c', oscuro: '#9a3412', vivo: '#f26522', claro: '#fff1e8' },
        fondo: '#f5f6fb',
        borde: { DEFAULT: '#e3e5f0', fuerte: '#c7cbe0' },
        texto: { DEFAULT: '#1d2046', secundario: '#575b7a', tenue: '#666a87' },
        exito: { DEFAULT: '#237a50', fondo: '#e8f5ee' },
        aviso: { DEFAULT: '#b45309', fondo: '#fef6e8' },
        peligro: { DEFAULT: '#c0392b', fondo: '#fdecea' },
        info: { DEFAULT: '#2563a8', fondo: '#e8f0fa' },
        podologo: { DEFAULT: '#5a3fa6', claro: '#f0ecfa' },
      },
      fontFamily: {
        sans: ['"DM Sans"', 'system-ui', 'sans-serif'],
        titulo: ['Poppins', '"DM Sans"', 'system-ui', 'sans-serif'],
        display: ['Poppins', '"DM Sans"', 'system-ui', 'sans-serif'],
      },
      borderRadius: { sm: '6px', md: '8px', lg: '14px', xl: '22px' },
      boxShadow: {
        sm: '0 2px 6px rgba(29, 32, 70, 0.05)',
        md: '0 8px 24px rgba(29, 32, 70, 0.08)',
        lg: '0 18px 44px rgba(29, 32, 70, 0.14)',
      },
    },
  },
  plugins: [require('@tailwindcss/forms')],
};
