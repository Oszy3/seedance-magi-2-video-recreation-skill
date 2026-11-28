// Diseño del panel Seedance: tarjetas SVG (escritorio, editor y móvil). Tema en uso: «vidrio puro» (elegido por el usuario el
// 15-nov): vidrio casi transparente que toma el tono del fondo de la app, sin colores de fondo; el efecto lo dan el filo luminoso,
// el bisel interior, el reflejo y la sombra. Tinta neutra, un punto de color por estado y barras que van de rojo (0 %) a verde
// (100 %). Los temas planos (crema y otros) siguen disponibles.
import type { Video } from '../types'

export const C = {
  fondo: '#1F1A17',
  tarjeta: '#2B2420',
  borde: '#4A3F36',
  texto: '#F3EAE0',
  suave: '#B8A999',
  pista: '#3D342C',
  violeta: '#E8A87C', // acento durazno (antes violeta)
  cian: '#E0B87A', // arena (antes cian): barra de progreso
  verde: '#8FBF8A',
  rojo: '#E5737F',
  ambar: '#E9B44C',
  gris: '#A39688',
} as const

const FONT = "font-family='Inter, Segoe UI, system-ui, sans-serif'"
/** La letra de Apple (San Francisco) no existe en Windows: se pide primero y, si falta, se usa la del sistema más parecida. */
const FONT_VIDRIO = "font-family='-apple-system, BlinkMacSystemFont, SF Pro Text, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif'"

export const esc = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

export const corto = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

/** «Presten atención» del título «Lote 6, video 1 (…): «Presten atención» / "Pay Attention"». */
export function nombreCorto(titulo: string): string {
  const m = titulo.match(/«([^»]+)»/)
  return m?.[1] ?? titulo.replace(/^.*?:\s*/, '')
}

/** Ancho aproximado de un texto de 11 px semibold: mayúsculas y dígitos más anchos que minúsculas. */
export function anchoTexto(t: string): number {
  let w = 0
  for (const ch of t) w += ch === ' ' ? 3.2 : /[A-ZÁÉÍÓÚÑ0-9…%]/.test(ch) ? 7.4 : /[ilj.,·:'|]/.test(ch) ? 3.2 : 6.1
  return w
}

/** Etiqueta de los temas planos: cápsula teñida del color del tono. */
function pill(x: number, y: number, texto: string, color: string, alto = 20, fs = 11): { svg: string; ancho: number } {
  const k = fs / 11
  const ancho = Math.round(anchoTexto(texto) * k + 28 * k)
  return {
    ancho,
    svg:
      `<rect x='${x}' y='${y}' rx='${alto / 2}' width='${ancho}' height='${alto}' fill='${color}' fill-opacity='0.14' stroke='${color}' stroke-opacity='0.45'/>` +
      `<circle cx='${x + 10 * k}' cy='${y + alto / 2}' r='${3 * k}' fill='${color}'/>` +
      `<text x='${x + 18 * k}' y='${y + alto / 2 + 0.36 * fs}' font-size='${fs}' font-weight='600' fill='${color}'>${esc(texto)}</text>`,
  }
}

/** Paleta de las tarjetas. Los temas planos son autocontenidos (legibles en tema claro y oscuro de la app); los de vidrio son
 * transparentes y por eso hay uno para la app en oscuro y otro para la app en claro. */
export type Tema = {
  tarjeta: string; borde: string; texto: string; suave: string; pista: string
  proceso: [string, string]; fidelidad: [string, string]; ok: [string, string]; insignia: [string, string]; insigniaTexto: string
  pctProceso: string; pctFidelidad: string; pctOk: string; aviso: string; chip: string
  /** Color de cada tono de etiqueta (si falta, se deducen de los colores de arriba). */
  tonos?: { ok: string; vivo: string; nuevo: string; error: string; neutro: string }
  /** Si está, la tarjeta se dibuja como vidrio líquido en vez de como una tarjeta plana. */
  vidrio?: Vidrio
}

/** El vidrio líquido de un tema. Todas las cifras son opacidades salvo `radio` y `escala`. */
export type Vidrio = {
  /** Blanco del cuerpo: arriba a la izquierda, en el centro y abajo a la derecha. Cuanto más bajo, más transparente; las dos
   * esquinas van más claras que el centro, como un vidrio que recoge la luz por los bordes. */
  cuerpo: [number, number, number]
  /** Reflejo de la mitad alta. */
  reflejo: number
  /** Filo luminoso: arriba a la izquierda, en el centro y abajo a la derecha. */
  filo: [number, number, number]
  /** Contorno oscuro muy fino (hace falta sobre fondo claro; 0 = sin contorno). */
  contorno: number
  /** Lente: banda de luz justo por dentro del borde (lo que en un vidrio grueso es la refracción del canto), arriba a la
   * izquierda y abajo a la derecha. */
  lente: [number, number]
  /** Sombra del canto abajo a la derecha, en vez de luz: sobre un fondo claro la luz blanca no se ve y lo que da volumen es
   * esa franja oscura con el destello encima. */
  hondo?: number
  /** Sombra bajo el vidrio. */
  sombra: number
  /** Cápsulas (etiquetas, indicadores, insignia): relleno y borde blancos. */
  capsula: [number, number]
  /** Surco oscuro de las barras. */
  surco: number
  /** Radio de las esquinas continuas. */
  radio: number
  /** Colores de las barras según lo llenas que estén: de 0 % (rojo) a 100 % (verde), pasando por naranja y amarillo. */
  escala: [string, string, string, string]
  /** Color de fondo que el panel pone detrás de todo con este tema (sin él, el fondo es el de la app). Se pinta en la caja
   * del panel y también dentro de cada dibujo, para que las esquinas de fuera del vidrio no queden de otro color. */
  fondo?: string
}

export const TEMAS: Record<string, Tema> = {
  crema: {
    tarjeta: '#FFF8F1', borde: '#F0DCCB', texto: '#2B2420', suave: '#8C7B6C', pista: '#F1E5D8',
    proceso: ['#D97757', '#F3B08C'], fidelidad: ['#1FA394', '#5FD3BD'], ok: ['#3BA66B', '#8EDCA8'], insignia: ['#D97757', '#C2613F'], insigniaTexto: '#FFF6EE',
    pctProceso: '#C9623F', pctFidelidad: '#178A7D', pctOk: '#2E8B57', aviso: '#A86A00', chip: '#FFF8F1',
  },
  nube: {
    tarjeta: '#F5F8FC', borde: '#D7E1EE', texto: '#1B2A41', suave: '#5F7089', pista: '#E2E9F2',
    proceso: ['#3B82C4', '#7FB8F0'], fidelidad: ['#2DA06C', '#8EE0AE'], ok: ['#2DA06C', '#8EE0AE'], insignia: ['#3B82C4', '#2C66A0'], insigniaTexto: '#F7FBFF',
    pctProceso: '#2C66A0', pctFidelidad: '#1E7F52', pctOk: '#1E7F52', aviso: '#9A5B00', chip: '#F5F8FC',
  },
  durazno: {
    tarjeta: '#FBE9DC', borde: '#EFC3A6', texto: '#3A2418', suave: '#8F5E42', pista: '#F3D3BE',
    proceso: ['#C2613F', '#E89A72'], fidelidad: ['#2A9D8F', '#6FD1C2'], ok: ['#2E9E62', '#8CD9A6'], insignia: ['#3A2418', '#5A3A28'], insigniaTexto: '#FFF1E6',
    pctProceso: '#A94E2E', pctFidelidad: '#1F7F74', pctOk: '#237A4C', aviso: '#9A4A00', chip: '#FBE9DC',
  },
  menta: {
    tarjeta: '#F2FBF6', borde: '#CDEBDB', texto: '#15322A', suave: '#5F8072', pista: '#DDF0E6',
    proceso: ['#F08A4B', '#F8BE8C'], fidelidad: ['#159C7C', '#5CD3B3'], ok: ['#159C7C', '#5CD3B3'], insignia: ['#159C7C', '#0F7A61'], insigniaTexto: '#F2FFF9',
    pctProceso: '#C9652A', pctFidelidad: '#0F7A61', pctOk: '#0F7A61', aviso: '#9A5B00', chip: '#F2FBF6',
  },
  grafito: {
    tarjeta: '#343A46', borde: '#4A5263', texto: '#ECEFF4', suave: '#AEB7C8', pista: '#434B5A',
    proceso: ['#D08770', '#EBCB8B'], fidelidad: ['#6FB8C8', '#A3D9A5'], ok: ['#8FC98F', '#C8EFC4'], insignia: ['#D08770', '#B56A54'], insigniaTexto: '#FFF4EC',
    pctProceso: '#EBCB8B', pctFidelidad: '#A3D9A5', pctOk: '#C8EFC4', aviso: '#EBCB8B', chip: '#343A46',
  },
  /** Vidrio puro para la app en tema oscuro: letra blanca. Colores de sistema de Apple (modo oscuro) solo en puntos y barras. */
  vidrioOscuro: {
    tarjeta: '#2C2C2E', borde: '#FFFFFF', texto: '#FFFFFF', suave: '#A9A9B3', pista: '#000000',
    proceso: ['#30D158', '#30D158'], fidelidad: ['#0A84FF', '#0A84FF'], ok: ['#30D158', '#30D158'], insignia: ['#FFFFFF', '#FFFFFF'], insigniaTexto: '#FFFFFF',
    pctProceso: '#FFFFFF', pctFidelidad: '#FFFFFF', pctOk: '#FFFFFF', aviso: '#FF9F0A', chip: '#2C2C2E',
    tonos: { ok: '#30D158', vivo: '#FF9F0A', nuevo: '#0A84FF', error: '#FF453A', neutro: '#98989F' },
    vidrio: {
      // sin fondo propio: el vidrio va sobre el fondo oscuro de la app (decisión del usuario, 15-nov)
      cuerpo: [0.17, 0.045, 0.1], reflejo: 0.1, filo: [0.95, 0.12, 0.55], contorno: 0, lente: [0.26, 0.16], sombra: 0.5,
      capsula: [0.1, 0.28], surco: 0.3, radio: 26, escala: ['#FF453A', '#FF9F0A', '#FFD60A', '#30D158'],
    },
  },
  /** Vidrio puro para la app en tema claro: letra oscura. Colores de sistema de Apple (modo claro). */
  vidrioClaro: {
    tarjeta: '#FFFFFF', borde: '#FFFFFF', texto: '#1C1C1E', suave: '#6E6E73', pista: '#000000',
    proceso: ['#34C759', '#34C759'], fidelidad: ['#007AFF', '#007AFF'], ok: ['#34C759', '#34C759'], insignia: ['#FFFFFF', '#FFFFFF'], insigniaTexto: '#1C1C1E',
    pctProceso: '#1C1C1E', pctFidelidad: '#1C1C1E', pctOk: '#1C1C1E', aviso: '#FF9500', chip: '#FFFFFF',
    tonos: { ok: '#34C759', vivo: '#FF9500', nuevo: '#007AFF', error: '#FF3B30', neutro: '#8E8E93' },
    vidrio: {
      // la app en claro tiene el fondo blanco puro, donde un vidrio transparente no se ve: el panel pone detrás un gris perla
      // (elegido por el usuario el 15-nov) y así el vidrio va sin tinte
      cuerpo: [0.92, 0.2, 0.5], reflejo: 0.45, filo: [1, 0.6, 1], contorno: 0.14, lente: [0.95, 0], hondo: 0.14, sombra: 0.28,
      capsula: [0.6, 1], surco: 0.1, radio: 26, escala: ['#FF3B30', '#FF9500', '#F2B800', '#34C759'], fondo: '#E9EAEC',
    },
  },
}

/** Tema por defecto si no se pasa uno: el vidrio para la app en oscuro. Para volver al crema que el usuario eligió el 3-nov
 * basta con que el panel pase TEMAS.crema (o cambiar esta línea y `temaDeApp`). */
let temaActual: Tema = TEMAS.vidrioOscuro!
export const elegirTema = (nombre: keyof typeof TEMAS) => { temaActual = TEMAS[nombre] ?? temaActual }

/** El tema de vidrio que corresponde al tema de la app (el vidrio es transparente: la letra depende del fondo). */
export const temaDeApp = (app: 'oscuro' | 'claro'): Tema => (app === 'claro' ? TEMAS.vidrioClaro! : TEMAS.vidrioOscuro!)

/** Texto corto de la fidelidad para alt y para el modo sin SVG. */
export function textoFidelidad(f: Video['fidelidad']): string {
  if (!f || f.pct === null) return 'Fidelidad —'
  const extra = f.corregidas > 0 ? ` · ${f.corregidas} corregida(s) sin re-auditar` : ''
  return `Fidelidad ${f.pct}%${f.auditada ? '' : ' (auditoría ' + f.iter + ', versión anterior)'}${extra}`
}

/** La única animación del panel: un destello de un segundo sobre la tarjeta cuando pulsas algo de ese video (Copiar, Visto,
 * el veredicto, enviar un pedido, saltar al video). No hay animaciones pasivas (orden del usuario, 14-nov). Si la superficie no
 * la ejecuta, el realce se queda fijo los segundos que el panel lo dibuja y luego desaparece con el siguiente dibujo. */
const DESTELLO =
  `<style>.f{animation:f 1.1s ease-out both}@keyframes f{from{opacity:1}to{opacity:0}}` +
  `@media (prefers-reduced-motion:reduce){.f{animation:none;opacity:0}}</style>`

/** Tono de una etiqueta: se traduce a un color legible sobre la tarjeta del tema. */
export type Tono = 'ok' | 'vivo' | 'nuevo' | 'error' | 'neutro'
const ROJO = '#C4453C'
export const colorTono = (t: Tono, T: Tema = temaActual): string =>
  T.tonos?.[t] ?? (t === 'ok' ? T.pctOk : t === 'vivo' ? T.aviso : t === 'nuevo' ? T.pctProceso : t === 'error' ? ROJO : T.suave)

/** La etiqueta grande de cada video: en qué punto del camino está (cola) y, si aún no se entregó, el estado del sello. */
export function etiquetaVideo(v: Video): { texto: string; tono: Tono } {
  if (v.cola === 'entregado') return { texto: 'ENTREGADO', tono: 'ok' }
  if (v.estado === 'APROBADO') return { texto: 'APROBADO', tono: 'ok' }
  if (v.estado === 'APROBADO*') return { texto: 'APROBADO*', tono: 'vivo' }
  if (v.estado === 'NO APROBADO') return { texto: 'NO APROBADO', tono: 'error' }
  return { texto: 'SIN AUDITAR', tono: 'neutro' }
}

/** Cómo salió el video generado en Higgsfield (registro del panel Resultados), o null si aún no lo marcaste. */
export function etiquetaResultado(v: Video): { texto: string; tono: Tono } | null {
  const extra = v.resultado_corregido ? ' · corregido' : ''
  if (v.resultado === 'bien') return { texto: 'Salió bien', tono: 'ok' }
  if (v.resultado === 'regular') return { texto: `Salió regular${extra}`, tono: 'vivo' }
  if (v.resultado === 'mal') return { texto: `Salió mal${extra}`, tono: 'error' }
  return null
}

/** Ancho del lienzo de las tarjetas (el panel las ajusta a su ancho). */
const W = 440

const num = (n: number) => String(Math.round(n * 10) / 10)

/** Rectángulo de esquinas continuas (superelipse, el «squircle» de Apple): la curva empieza antes y entra más suave que un
 * radio normal. Se dibuja como polígono fino (5 tramos por esquina). */
export function squircle(x: number, y: number, w: number, h: number, r: number): string {
  const pts: string[] = []
  const esquina = (cx: number, cy: number, a0: number) => {
    for (let i = 0; i <= 5; i++) {
      const t = a0 + (Math.PI / 2) * (i / 5)
      const c = Math.cos(t)
      const s = Math.sin(t)
      pts.push(`${num(cx + r * Math.sign(c) * Math.abs(c) ** 0.4)} ${num(cy + r * Math.sign(s) * Math.abs(s) ** 0.4)}`)
    }
  }
  esquina(x + w - r, y + r, -Math.PI / 2)
  esquina(x + w - r, y + h - r, 0)
  esquina(x + r, y + h - r, Math.PI / 2)
  esquina(x + r, y + r, Math.PI)
  return `M${pts.join('L')}Z`
}

/** El color de una barra según lo llena que esté (orden del usuario, 15-nov): rojo en 0 %, verde en 100 %, pasando por los
 * colores intermedios de `escala` (naranja y amarillo). */
export function colorAvance(frac: number, escala: readonly string[]): string {
  const f = Math.max(0, Math.min(1, Number.isFinite(frac) ? frac : 0)) * (escala.length - 1)
  const i = Math.min(escala.length - 2, Math.floor(f))
  const t = f - i
  const canal = (c: string, k: number) => parseInt(c.slice(1 + 2 * k, 3 + 2 * k), 16)
  const a = escala[i]!
  const b = escala[i + 1]!
  return `#${[0, 1, 2].map(k => Math.round(canal(a, k) + (canal(b, k) - canal(a, k)) * t).toString(16).padStart(2, '0')).join('').toUpperCase()}`
}

// ───────────────────────────── vidrio líquido ─────────────────────────────

/** Un panel de vidrio de w×h: sombra debajo, cuerpo casi transparente (más claro en las dos esquinas iluminadas), reflejo,
 * lente por dentro del canto y filo luminoso, todo recortado a la forma continua. El fondo de la app
 * es un color liso, así que no hay nada que refractar: el efecto de vidrio líquido lo dan los bordes y las luces. El vidrio ocupa de (3, 2) a (w-3, h-9): el resto es sitio para la sombra. `filo` cambia el color del borde. */
function vidrio(w: number, h: number, T: Tema, filo?: string): { defs: string; fondo: string } {
  const V = T.vidrio!
  const gx = 3
  const gy = 2
  const gw = w - 6
  const gh = h - 11
  const r = V.radio
  const forma = squircle(gx, gy, gw, gh, r)
  const p = (o: number, c: string, op: number) => `<stop offset='${o}' stop-color='${c}' stop-opacity='${op}'/>`
  const defs =
    `<linearGradient id='vc' x1='0' y1='0' x2='1' y2='1'>${p(0, '#fff', V.cuerpo[0])}${p(0.5, '#fff', V.cuerpo[1])}${p(1, '#fff', V.cuerpo[2])}</linearGradient>` +
    `<linearGradient id='vr' x1='0' y1='0' x2='0' y2='1'>${p(0, '#fff', V.reflejo)}${p(0.5, '#fff', 0)}</linearGradient>` +
    `<linearGradient id='vf' x1='0' y1='0' x2='1' y2='1'>${p(0, '#fff', V.filo[0])}${p(0.45, '#fff', V.filo[1])}${p(1, '#fff', V.filo[2])}</linearGradient>` +
    `<linearGradient id='vl' x1='0' y1='0' x2='1' y2='1'>${p(0, '#fff', V.lente[0])}${p(0.36, '#fff', 0)}${p(0.64, V.hondo ? '#000' : '#fff', 0)}${p(1, V.hondo ? '#000' : '#fff', V.hondo ?? V.lente[1])}</linearGradient>` +
    `<radialGradient id='vs'>${p(0.5, '#000', V.sombra)}${p(1, '#000', 0)}</radialGradient>` +
    `<clipPath id='vk'><path d='${forma}'/></clipPath>`
  const fondo =
    // La app dibuja cada Svg como una imagen con su propio fondo (blanco con la app en claro): lo que queda fuera de la forma
    // redondeada no deja ver el fondo del panel. Por eso el color del fondo del panel se pinta también aquí dentro (15-nov:
    // el usuario veía las esquinas blancas sobre el gris perla).
    (V.fondo ? `<rect width='${w}' height='${h}' fill='${V.fondo}'/>` : '') +
    `<ellipse cx='${w / 2}' cy='${h - 12}' rx='${num(gw * 0.49)}' ry='12' fill='url(#vs)'/>` +
    `<g clip-path='url(#vk)'><rect width='${w}' height='${h}' fill='url(#vc)'/><rect width='${w}' height='${h}' fill='url(#vr)'/>` +
    // lente: banda de luz (o de sombra, abajo a la derecha sobre fondo claro) justo por dentro del canto
    `<path d='${squircle(gx + 4.5, gy + 4.5, gw - 9, gh - 9, V.radio - 4.5)}' fill='none' stroke='url(#vl)' stroke-width='6'/>` +
    `<path d='${forma}' fill='none' stroke='${filo ?? 'url(#vf)'}' stroke-width='${filo ? 3.6 : 2.6}'/></g>` +
    (V.contorno && !filo ? `<rect x='${gx}' y='${gy}' rx='${V.radio - 3}' width='${gw}' height='${gh}' fill='none' stroke='#000' stroke-opacity='${V.contorno}' stroke-width='0.8'/>` : '')
  return { defs, fondo }
}

/** Barra de vidrio: surco oscuro y relleno del color que le toca por lo llena que está, con una línea de brillo. `extra` es un
 * tramo neutro a continuación (lo corregido sin re-auditar). */
function barraVidrio(T: Tema, x: number, y: number, w: number, frac: number, extra = 0, alto = 6): string {
  const V = T.vidrio!
  const f = Math.max(0, Math.min(1, frac))
  const lleno = Math.round(w * f)
  const ancho = Math.max(alto, lleno)
  const mas = Math.round(w * Math.max(0, Math.min(1 - f, extra)))
  return (
    `<rect x='${x}' y='${y}' rx='${alto / 2}' width='${w}' height='${alto}' fill='#000' fill-opacity='${V.surco}'/>` +
    (lleno > 0
      ? `<rect x='${x}' y='${y}' rx='${alto / 2}' width='${ancho}' height='${alto}' fill='${colorAvance(f, V.escala)}'/>` +
        `<rect x='${x + 2}' y='${y + 1}' rx='0.8' width='${Math.max(2, ancho - 4)}' height='1.5' fill='#fff' fill-opacity='0.45'/>`
      : '') +
    (mas > 0 ? `<rect x='${x + lleno}' y='${y}' rx='${alto / 2}' width='${mas}' height='${alto}' fill='${T.texto}' fill-opacity='0.3'/>` : '')
  )
}

/** Junta cápsulas de vidrio: todas comparten relleno y borde, así que se agrupan (cada tarjeta pesa menos). Cada una lleva un
 * punto del color de su tono y el texto en tinta neutra. */
function capsulas(T: Tema) {
  const V = T.vidrio!
  const cajas: string[] = []
  const resto: string[] = []
  return {
    /** Ancho que ocupará una cápsula con ese texto. */
    ancho: (texto: string, fs: number) => Math.round((anchoTexto(texto) + 28) * (fs / 11)),
    /** Añade una cápsula con punto y texto. */
    poner(x: number, y: number, texto: string, tono: Tono, alto: number, fs: number): number {
      const k = fs / 11
      const w = Math.round((anchoTexto(texto) + 28) * k)
      cajas.push(`<rect x='${x}' y='${y}' rx='${alto / 2}' width='${w}' height='${alto}'/>`)
      resto.push(
        `<circle cx='${num(x + 10 * k)}' cy='${y + alto / 2}' r='${num(3.2 * k)}' fill='${colorTono(tono, T)}'/>` +
        `<text x='${num(x + 18 * k)}' y='${num(y + alto / 2 + 0.36 * fs)}' font-size='${fs}'>${esc(texto)}</text>`)
      return w
    },
    /** Añade una caja de vidrio sin contenido (indicadores, insignia). */
    caja(x: number, y: number, w: number, h: number, rx: number) {
      cajas.push(`<rect x='${x}' y='${y}' rx='${rx}' width='${w}' height='${h}'/>`)
    },
    svg: () =>
      `<g fill='#fff' fill-opacity='${V.capsula[0]}' stroke='#fff' stroke-opacity='${V.capsula[1]}' stroke-width='0.8'>${cajas.join('')}</g>` +
      `<g font-weight='600' fill='${T.texto}'>${resto.join('')}</g>`,
  }
}

function cabeceraVidrio(lote: number, activo: string, listos: number, entregados: number, total: number, detenida: boolean, T: Tema): string {
  const W = 500
  const H = 78
  const kpiW = 88
  const m = vidrio(W, H, T)
  const c = capsulas(T)
  const x0 = W - 18 - 3 * kpiW - 16
  const kpi = (x: number, etiqueta: string, valor: string) => {
    c.caja(x, 13, kpiW, 40, 14)
    return (
      `<text x='${x + 13}' y='29' font-size='9' letter-spacing='1.1' font-weight='600' fill='${T.suave}'>${esc(etiqueta)}</text>` +
      `<text x='${x + 13}' y='45' font-size='14' font-weight='700' fill='${T.texto}'>${esc(corto(valor, 9))}</text>`
    )
  }
  const kpis = kpi(x0, 'ACTIVO', activo || '—') + kpi(x0 + kpiW + 8, 'LISTOS', `${listos} / 3`) + kpi(x0 + 2 * (kpiW + 8), 'ENTREGADOS', `${entregados} / ${total}`)
  const frac = total > 0 ? entregados / total : 0
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT_VIDRIO}><defs>${m.defs}</defs>${m.fondo}` +
    `<text x='22' y='27' font-size='9' letter-spacing='2' font-weight='600' fill='${T.suave}'>SEEDANCE</text>` +
    `<text x='22' y='48' font-size='19' font-weight='700' fill='${T.texto}'>Lote ${lote}</text>` +
    `<circle cx='104' cy='42' r='3.5' fill='${colorTono(detenida ? 'error' : 'ok', T)}'/>` +
    `<text x='112' y='46' font-size='11' font-weight='600' fill='${T.texto}'>${detenida ? 'Cola detenida' : 'Cola activa'}</text>` +
    c.svg() + kpis +
    barraVidrio(T, 22, 60, W - 44, frac, 0, 4) +
    `</svg>`
  )
}

function tarjetaVidrio(v: Video, extra: ExtraTarjeta, T: Tema): string {
  const H = 97
  const X0 = 50 // inicio de nombre y barras
  const XL = 112 // inicio de las barras (tras la etiqueta)
  const XR = W - 62 // fin de las barras (antes del porcentaje)
  const MD = 16 // margen derecho
  const m = vidrio(W, H, T, extra.vivo ? T.aviso : undefined)
  const f = v.fidelidad
  const fid = f && f.pct !== null ? f.pct : null
  const pct = Math.max(0, Math.min(100, v.progreso.pct))
  const rayas = f && fid !== null && f.corregidas > 0 && f.evaluadas > 0 ? f.corregidas / f.evaluadas : 0
  const c = capsulas(T)
  const etq = etiquetaVideo(v)
  const xEst = W - MD - c.ancho(etq.texto, 10)
  c.poner(xEst, 11, etq.texto, etq.tono, 18, 10)
  c.caja(14, 11, 26, 26, 9) // insignia del número
  let titulo = (v.codigo ? v.codigo + ' · ' : '') + nombreCorto(v.titulo)
  while (titulo.length > 8 && anchoTexto(titulo) * 12.5 / 11 > xEst - X0 - 10) titulo = `${titulo.slice(0, -2).trimEnd()}…`
  const detalleFid =
    !f || fid === null ? 'sin fidelidad medida'
      : `${f.respaldadas}/${f.evaluadas} respaldadas` +
        (f.corregidas ? ` · ${f.corregidas} corregidas sin re-aud.` : '') +
        (f.no_verificables ? ` · ${f.no_verificables} no verif.` : '') +
        (f.no_auditadas ? ` · ${f.no_auditadas} sin auditar` : '')
  const detalle = `${v.dur ? `${num(v.dur)} s · ` : ''}${v.progreso.etapa.replace(/auditoría/g, 'aud.')} · ${detalleFid}`
  // Fila de etiquetas: se dibujan mientras quepan en el ancho de la tarjeta
  let x = X0
  const chip = (texto: string, tono: Tono) => {
    if (x + c.ancho(texto, 9.5) > W - MD + 2) return
    x += c.poner(x, 64, texto, tono, 17, 9.5) + 5
  }
  chip(extra.mini.texto, extra.mini.tono)
  const res = etiquetaResultado(v)
  if (res) chip(res.texto, res.tono)
  if (v.lint) chip(v.lint.errores > 0 ? `Lint: ${v.lint.errores} ${v.lint.errores === 1 ? 'error' : 'errores'}` : 'Lint ok', v.lint.errores > 0 ? 'error' : 'ok')
  else chip('Lint…', 'neutro')
  if (v.ediciones > 0) chip(`${v.ediciones} sin re-auditar`, 'vivo')
  if (extra.visto) chip('Visto', 'ok')
  chip(`v${v.version}`, 'neutro')
  const fila = (y: number, etiqueta: string, frac: number, texto: string, ray = 0) =>
    `<text x='${X0}' y='${y + 5}' font-size='8.5' letter-spacing='1.1' font-weight='600' fill='${T.suave}'>${etiqueta}</text>` +
    barraVidrio(T, XL, y, XR - XL, frac, ray) +
    `<text x='${W - MD}' y='${y + 6}' text-anchor='end' font-size='11' font-weight='700' fill='${T.texto}'>${texto}</text>`
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT_VIDRIO}><defs>${m.defs}</defs>${extra.destello ? DESTELLO : ''}` +
    m.fondo + c.svg() +
    `<text x='27' y='28.5' text-anchor='middle' font-size='12' font-weight='700' fill='${T.texto}'>${v.num}</text>` +
    `<text x='${X0}' y='24' font-size='12.5' font-weight='600' fill='${T.texto}'>${esc(titulo)}</text>` +
    fila(32, 'PROCESO', pct / 100, `${pct}%`) +
    fila(43, 'FIDELIDAD', fid === null ? 0 : fid / 100, fid === null ? '—' : `${fid}%${!f?.auditada && fid !== null ? '*' : ''}`, rayas) +
    `<text x='${X0}' y='58' font-size='9.5' fill='${T.suave}'>${esc(corto(detalle, 78))}</text>` +
    (extra.destello
      ? `<path class='f' d='${squircle(4.5, 3.5, W - 9, H - 14, T.vidrio!.radio - 1.5)}' fill='${colorTono(extra.destello, T)}' fill-opacity='0.2' ` +
        `stroke='${colorTono(extra.destello, T)}' stroke-width='3'/>`
      : '') +
    `</svg>`
  )
}

function resumenVidrio(r: ResumenLote, T: Tema): string {
  const H = 123
  const X = 20
  const ancho = W - 2 * X
  const m = vidrio(W, H, T)
  const porHacer = Math.max(0, r.total - r.entregados - r.listos - r.activos)
  const partes: { n: number; etq: string; tono: Tono }[] = [
    { n: r.entregados, etq: 'Entregados', tono: 'ok' },
    { n: r.listos, etq: 'Listos', tono: 'nuevo' },
    { n: r.activos, etq: 'En curso', tono: 'vivo' },
    { n: porHacer, etq: 'Por hacer', tono: 'neutro' },
  ]
  let x = X
  const tramos = partes.filter(p => p.n > 0).map(p => {
    const w = r.total > 0 ? (ancho * p.n) / r.total : 0
    const svg = `<rect x='${x.toFixed(1)}' y='42' width='${Math.max(2, w).toFixed(1)}' height='10' fill='${colorTono(p.tono, T)}'${p.tono === 'neutro' ? " fill-opacity='0.4'" : ''}/>`
    x += w
    return svg
  })
  let lx = X
  const leyenda = partes.map(p => {
    const texto = `${p.etq} ${p.n}`
    const svg =
      `<circle cx='${lx + 4}' cy='67' r='3.5' fill='${colorTono(p.tono, T)}'/>` +
      `<text x='${lx + 12}' y='70.5' font-size='10' font-weight='600' fill='${p.n > 0 ? T.texto : T.suave}'>${esc(texto)}</text>`
    lx += 12 + Math.round(anchoTexto(texto) * 10 / 11) + 16
    return svg
  })
  const fid = r.fidelidad
  const XL = X + 102
  const wF = W - X - 44 - XL
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT_VIDRIO}>` +
    `<defs>${m.defs}<clipPath id='tramo'><rect x='${X}' y='42' rx='5' width='${ancho}' height='10'/></clipPath></defs>` +
    m.fondo +
    `<text x='${X}' y='22' font-size='8.5' letter-spacing='1.3' font-weight='600' fill='${T.suave}'>AVANCE DEL LOTE ${r.lote}</text>` +
    `<text x='${X}' y='36' font-size='12.5' font-weight='600' fill='${T.texto}'>${r.entregados} de ${r.total} videos entregados</text>` +
    `<text x='${W - X}' y='36' text-anchor='end' font-size='14' font-weight='700' fill='${T.texto}'>${r.total > 0 ? Math.round((100 * r.entregados) / r.total) : 0}%</text>` +
    `<rect x='${X}' y='42' rx='5' width='${ancho}' height='10' fill='#000' fill-opacity='${T.vidrio!.surco}'/>` +
    `<g clip-path='url(#tramo)'>${tramos.join('')}<rect x='${X}' y='43' width='${ancho}' height='2' fill='#fff' fill-opacity='0.35'/></g>` +
    leyenda.join('') +
    `<rect x='${X}' y='80' width='${ancho}' height='1' fill='${T.texto}' fill-opacity='0.14'/>` +
    `<text x='${X}' y='95' font-size='8.5' letter-spacing='1.1' font-weight='600' fill='${T.suave}'>FIDELIDAD MEDIA</text>` +
    barraVidrio(T, XL, 89, wF, fid === null ? 0 : fid / 100) +
    `<text x='${W - X}' y='96' text-anchor='end' font-size='12' font-weight='700' fill='${T.texto}'>${fid === null ? '—' : `${fid}%`}</text>` +
    `<text x='${X}' y='107' font-size='9' fill='${r.lintRojo > 0 ? colorTono('error', T) : T.suave}'>${esc(
      `medida en ${r.conFidelidad} de ${r.total} videos · ${r.lintRojo > 0 ? `${r.lintRojo} con errores de lint` : 'lint sin errores'}`)}</text>` +
    `</svg>`
  )
}

// ───────────────────────────── dibujos del panel ─────────────────────────────

/** Encabezado: lote a la izquierda, estado de la cola, tres indicadores y, abajo, cuánto del lote está entregado. */
export function svgCabecera(lote: number, activo: string, listos: number, entregados: number, total: number, detenida: boolean, tema: Tema = temaActual): string {
  if (tema.vidrio) return cabeceraVidrio(lote, activo, listos, entregados, total, detenida, tema)
  const W = 500
  const H = 68
  const kpiW = 88
  const kpi = (x: number, etiqueta: string, valor: string) =>
    `<rect x='${x}' y='11' rx='10' width='${kpiW}' height='40' fill='#000000' fill-opacity='0.16' stroke='#ffffff' stroke-opacity='0.22'/>` +
    `<text x='${x + 12}' y='27' font-size='9.5' letter-spacing='1.2' fill='#FBE6D8'>${esc(etiqueta)}</text>` +
    `<text x='${x + 12}' y='43' font-size='14' font-weight='700' fill='#FAF9F5'>${esc(corto(valor, 9))}</text>`
  const x0 = W - 16 - 3 * kpiW - 2 * 8
  const etqCola = detenida ? 'Cola detenida' : 'Cola activa'
  const ancho = Math.round(anchoTexto(etqCola) + 28)
  const punto = detenida ? '#FFD1D1' : '#C8F0B8'
  const cola =
    `<rect x='92' y='30' rx='10' width='${ancho}' height='20' fill='#000000' fill-opacity='0.18' stroke='#ffffff' stroke-opacity='0.25'/>` +
    `<circle cx='102' cy='40' r='3' fill='${punto}'/>` +
    `<text x='110' y='44' font-size='11' font-weight='600' fill='#FAF9F5'>${esc(etqCola)}</text>`
  const frac = total > 0 ? Math.max(0, Math.min(1, entregados / total)) : 0
  const avance =
    `<rect x='16' y='${H - 9}' rx='2' width='${W - 32}' height='4' fill='#000000' fill-opacity='0.2'/>` +
    (frac > 0 ? `<rect x='16' y='${H - 9}' rx='2' width='${Math.max(4, Math.round((W - 32) * frac))}' height='4' fill='#FAF9F5' fill-opacity='0.85'/>` : '')
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT}>` +
    `<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#D97757'/><stop offset='1' stop-color='#CF6E4C'/></linearGradient>` +
    `</defs>` +
    `<rect width='${W}' height='${H}' rx='14' fill='url(#g)'/>` +
    `<text x='18' y='25' font-size='9' letter-spacing='2' fill='#FBE6D8'>SEEDANCE</text>` +
    `<text x='18' y='45' font-size='18' font-weight='700' fill='#FAF9F5'>Lote ${lote}</text>` +
    cola +
    kpi(x0, 'ACTIVO', activo || '—') +
    kpi(x0 + kpiW + 8, 'LISTOS', `${listos} / 3`) +
    kpi(x0 + 2 * (kpiW + 8), 'ENTREGADOS', `${entregados} / ${total}`) +
    avance +
    `</svg>`
  )
}

/** Lo que la tarjeta de un video muestra además de sus barras. */
export type ExtraTarjeta = {
  /** Qué pasa con tu copia del prompt («Copiado», «Nuevo 14:03 · sin copiar», «Modificando…»). */
  mini: { texto: string; tono: Tono }
  /** true mientras Claude atiende un pedido sobre este prompt: la tarjeta lleva el borde naranja. */
  vivo?: boolean
  visto?: boolean
  /** Acabas de pulsar algo de este video: la tarjeta destella una vez en este tono. */
  destello?: Tono
}

/** Tarjeta de UN video: número, código y nombre, etiqueta de estado, barras de proceso y fidelidad, detalle y fila de etiquetas
 * (copia, veredicto, lint, visto, versión). En vidrio pesa unos 5 KB; en los temas planos, unos 3,5 KB. */
export function svgTarjeta(v: Video, extra: ExtraTarjeta, tema: Tema = temaActual): string {
  const T = tema
  if (T.vidrio) return tarjetaVidrio(v, extra, T)
  const H = 88
  const X0 = 44 // inicio de nombre y barras
  const XL = 104 // inicio de las barras (tras la etiqueta)
  const XR = W - 44 // fin de las barras (antes del porcentaje)
  const grad = (n: string, c: [string, string], diag = false) =>
    `<linearGradient id='${n}' x1='0' y1='0' x2='1' y2='${diag ? 1 : 0}'><stop offset='0' stop-color='${c[0]}'/><stop offset='1' stop-color='${c[1]}'/></linearGradient>`
  const pct = Math.max(0, Math.min(100, v.progreso.pct))
  const f = v.fidelidad
  const fid = f && f.pct !== null ? f.pct : null
  const aprobado = v.estado === 'APROBADO' && !!f?.auditada
  const rayas = f && fid !== null && f.corregidas > 0 && f.evaluadas > 0 ? f.corregidas / f.evaluadas : 0
  // Solo las definiciones que esta tarjeta usa (cada tarjeta pesa menos)
  const defs =
    `<defs>` + grad('gp', T.proceso) + grad(aprobado ? 'gok' : 'gf', aprobado ? T.ok : T.fidelidad) + grad('gb', T.insignia, true) +
    (rayas > 0
      ? `<pattern id='rayas' width='6' height='6' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>` +
        `<rect width='6' height='6' fill='${T.fidelidad[0]}' fill-opacity='0.22'/><rect width='2.2' height='6' fill='${T.fidelidad[1]}' fill-opacity='0.7'/></pattern>`
      : '') +
    `</defs>`
  const barra = (y: number, etiqueta: string, fill: string, frac: number, texto: string, color: string, ray = 0) => {
    const w = XR - XL
    const lleno = Math.round(w * Math.max(0, Math.min(1, frac)))
    const tramo = Math.round(w * Math.max(0, Math.min(1 - frac, ray)))
    return (
      `<text x='${X0}' y='${y + 5}' font-size='8.5' letter-spacing='1.1' font-weight='600' fill='${T.suave}'>${etiqueta}</text>` +
      `<rect x='${XL}' y='${y}' rx='3' width='${w}' height='6' fill='${T.pista}'/>` +
      (lleno > 0 ? `<rect x='${XL}' y='${y}' rx='3' width='${Math.max(6, lleno)}' height='6' fill='${fill}'/>` : '') +
      (tramo > 0 ? `<rect x='${XL + lleno}' y='${y}' rx='3' width='${tramo}' height='6' fill='url(#rayas)'/>` : '') +
      `<text x='${W - 10}' y='${y + 6}' text-anchor='end' font-size='11' font-weight='700' fill='${color}'>${texto}</text>`
    )
  }
  const etq = etiquetaVideo(v)
  const est = pill(W - 10 - Math.round(anchoTexto(etq.texto) * 10 / 11 + 28 * 10 / 11), 8, etq.texto, colorTono(etq.tono, T), 18, 10)
  const xEst = W - 10 - est.ancho
  let titulo = (v.codigo ? v.codigo + ' · ' : '') + nombreCorto(v.titulo)
  while (titulo.length > 8 && anchoTexto(titulo) * 12.5 / 11 > xEst - X0 - 10) titulo = `${titulo.slice(0, -2).trimEnd()}…`
  const detalleFid =
    !f || fid === null ? 'sin fidelidad medida'
      : `${f.respaldadas}/${f.evaluadas} respaldadas` +
        (f.corregidas ? ` · ${f.corregidas} corregidas sin re-aud.` : '') +
        (f.no_verificables ? ` · ${f.no_verificables} no verif.` : '') +
        (f.no_auditadas ? ` · ${f.no_auditadas} sin auditar` : '')
  const detalle = `${v.dur ? `${num(v.dur)} s · ` : ''}${v.progreso.etapa.replace(/auditoría/g, 'aud.')} · ${detalleFid}`
  const colorFid = fid === null ? T.suave : aprobado ? T.pctOk : T.pctFidelidad
  const fillFid = aprobado ? 'url(#gok)' : 'url(#gf)'
  // Fila de etiquetas: se dibujan mientras quepan en el ancho de la tarjeta
  const chips: string[] = []
  let x = X0
  const chip = (texto: string, tono: Tono) => {
    const p = pill(x, 63, texto, colorTono(tono, T), 17, 9.5)
    if (x + p.ancho > W - 8) return
    chips.push(p.svg)
    x += p.ancho + 5
  }
  chip(extra.mini.texto, extra.mini.tono)
  const res = etiquetaResultado(v)
  if (res) chip(res.texto, res.tono)
  if (v.lint) chip(v.lint.errores > 0 ? `Lint: ${v.lint.errores} ${v.lint.errores === 1 ? 'error' : 'errores'}` : 'Lint ok', v.lint.errores > 0 ? 'error' : 'ok')
  else chip('Lint…', 'neutro')
  if (v.ediciones > 0) chip(`${v.ediciones} sin re-auditar`, 'vivo')
  if (extra.visto) chip('Visto', 'ok')
  chip(`v${v.version}`, 'neutro')
  const borde = extra.vivo ? T.aviso : T.borde
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT}>${defs}${extra.destello ? DESTELLO : ''}` +
    `<rect x='0.5' y='0.5' rx='12' width='${W - 1}' height='${H - 1}' fill='${T.tarjeta}' stroke='${borde}'${extra.vivo ? " stroke-width='1.5'" : ''}/>` +
    `<rect x='10' y='9' rx='7' width='24' height='24' fill='url(#gb)'/>` +
    `<text x='22' y='25.5' text-anchor='middle' font-size='12' font-weight='700' fill='${T.insigniaTexto}'>${v.num}</text>` +
    `<text x='${X0}' y='21' font-size='12.5' font-weight='600' fill='${T.texto}'>${esc(titulo)}</text>` +
    est.svg +
    barra(29, 'PROCESO', 'url(#gp)', pct / 100, `${pct}%`, T.pctProceso) +
    barra(40, 'FIDELIDAD', fillFid, fid === null ? 0 : fid / 100, fid === null ? '—' : `${fid}%${!f?.auditada && fid !== null ? '*' : ''}`, colorFid, rayas) +
    `<text x='${X0}' y='56' font-size='9.5' fill='${v.ediciones > 0 || (f && !f.auditada) ? T.aviso : T.suave}'>${esc(corto(detalle, 84))}</text>` +
    chips.join('') +
    (extra.destello
      ? `<rect class='f' x='2' y='2' rx='11' width='${W - 4}' height='${H - 4}' fill='${colorTono(extra.destello, T)}' fill-opacity='0.14' ` +
        `stroke='${colorTono(extra.destello, T)}' stroke-width='3'/>`
      : '') +
    `</svg>`
  )
}

/** Cifras del lote para la pestaña Resumen. */
export type ResumenLote = {
  lote: number
  total: number
  entregados: number
  listos: number
  activos: number
  /** Media de la fidelidad de los videos que la tienen medida (null si ninguno). */
  fidelidad: number | null
  conFidelidad: number
  lintRojo: number
}

/** Resumen del lote: una barra partida (entregados, listos, en curso, por hacer) con su leyenda y la fidelidad media. */
export function svgResumen(r: ResumenLote, tema: Tema = temaActual): string {
  const T = tema
  if (T.vidrio) return resumenVidrio(r, T)
  const H = 112
  const X = 16
  const ancho = W - 2 * X
  const porHacer = Math.max(0, r.total - r.entregados - r.listos - r.activos)
  const partes: { n: number; etq: string; color: string; tenue?: boolean }[] = [
    { n: r.entregados, etq: 'Entregados', color: T.ok[0] },
    { n: r.listos, etq: 'Listos', color: T.fidelidad[0] },
    { n: r.activos, etq: 'En curso', color: T.proceso[0] },
    { n: porHacer, etq: 'Por hacer', color: T.suave, tenue: true },
  ]
  let x = X
  const tramos = partes.filter(p => p.n > 0).map(p => {
    const w = r.total > 0 ? (ancho * p.n) / r.total : 0
    const svg = `<rect x='${x.toFixed(1)}' y='40' width='${Math.max(2, w).toFixed(1)}' height='10' fill='${p.color}'${p.tenue ? " fill-opacity='0.35'" : ''}/>`
    x += w
    return svg
  })
  let lx = X
  const leyenda = partes.map(p => {
    const texto = `${p.etq} ${p.n}`
    const svg =
      `<circle cx='${lx + 4}' cy='65' r='3.5' fill='${p.color}'${p.tenue ? " fill-opacity='0.5'" : ''}/>` +
      `<text x='${lx + 12}' y='68.5' font-size='10' font-weight='600' fill='${p.n > 0 ? T.texto : T.suave}'>${esc(texto)}</text>`
    lx += 12 + Math.round(anchoTexto(texto) * 10 / 11) + 16
    return svg
  })
  const fid = r.fidelidad
  const XL = 118
  const wF = W - X - 44 - XL
  const fidelidad =
    `<text x='${X}' y='93' font-size='8.5' letter-spacing='1.1' font-weight='600' fill='${T.suave}'>FIDELIDAD MEDIA</text>` +
    `<rect x='${XL}' y='87' rx='3' width='${wF}' height='6' fill='${T.pista}'/>` +
    (fid !== null && fid > 0 ? `<rect x='${XL}' y='87' rx='3' width='${Math.max(6, Math.round(wF * fid / 100))}' height='6' fill='url(#gf)'/>` : '') +
    `<text x='${W - X}' y='94' text-anchor='end' font-size='12' font-weight='700' fill='${fid === null ? T.suave : T.pctFidelidad}'>${fid === null ? '—' : `${fid}%`}</text>` +
    `<text x='${X}' y='105' font-size='9' fill='${r.lintRojo > 0 ? ROJO : T.suave}'>${esc(
      `medida en ${r.conFidelidad} de ${r.total} videos · ${r.lintRojo > 0 ? `${r.lintRojo} con errores de lint` : 'lint sin errores'}`)}</text>`
  return (
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${W} ${H}' width='100%' ${FONT}>` +
    `<defs><linearGradient id='gf' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='${T.fidelidad[0]}'/><stop offset='1' stop-color='${T.fidelidad[1]}'/></linearGradient>` +
    `<clipPath id='tramo'><rect x='${X}' y='40' rx='5' width='${ancho}' height='10'/></clipPath></defs>` +
    `<rect x='0.5' y='0.5' rx='12' width='${W - 1}' height='${H - 1}' fill='${T.tarjeta}' stroke='${T.borde}'/>` +
    `<text x='${X}' y='20' font-size='8.5' letter-spacing='1.3' font-weight='600' fill='${T.suave}'>AVANCE DEL LOTE ${r.lote}</text>` +
    `<text x='${X}' y='34' font-size='12.5' font-weight='600' fill='${T.texto}'>${r.entregados} de ${r.total} videos entregados</text>` +
    `<text x='${W - X}' y='34' text-anchor='end' font-size='14' font-weight='700' fill='${T.pctOk}'>${r.total > 0 ? Math.round((100 * r.entregados) / r.total) : 0}%</text>` +
    `<rect x='${X}' y='40' rx='5' width='${ancho}' height='10' fill='${T.pista}'/>` +
    `<g clip-path='url(#tramo)'>${tramos.join('')}</g>` +
    leyenda.join('') +
    `<rect x='${X}' y='78' width='${ancho}' height='1' fill='${T.borde}'/>` +
    fidelidad +
    `</svg>`
  )
}
