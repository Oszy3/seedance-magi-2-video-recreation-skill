import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Cambio, Datos, Destello, Pendiente, Video, Vivo } from '../types'

import { C, etiquetaResultado, etiquetaVideo, nombreCorto, svgCabecera, svgResumen, svgTarjeta, temaDeApp, textoFidelidad } from './diseno'
import type { Tono } from './diseno'

// Panel del proyecto Seedance en tres pestañas: Resumen (avance del lote y lo que espera por ti), Videos (una tarjeta por
// video con su estado, su prompt y sus botones: copiar, pedir un cambio, ver qué cambió, la entrega, el original y cómo salió)
// y Pendientes (decisiones). Lee tools/panel_estado.py; los veredictos los guarda tools/resultados.py.
const NAME = 'seedance-panel'
const PANE = 'seedance'
const TITLE = 'Seedance'
const TOOL = 'marcar_edicion'
const PROMPT_RX = /prompts[\\/](lote\d+-v\d+(?:-r\d*)?)\.md/g
const WRITES_RX = /sed\s+-i|>\s*["']?[\w./\\-]*prompts|open\([^)]*['"]w['"]|\.write\(|Set-Content|Out-File|Add-Content/

const DATOS = { plugin: 'seedance-panel', key: 'datos' } as const
const VIVO = { plugin: 'seedance-panel', key: 'vivo' } as const
const datosA = atom(DATOS, null)
/** Qué prompt está abierto (clave `p-<id>`; solo uno a la vez). */
const abiertosA = atom({ plugin: 'seedance-panel', key: 'abiertos' } as const, {})
/** Pestaña a la vista: 'resumen' | 'videos' | 'pendientes'. */
const pestanaA = atom({ plugin: 'seedance-panel', key: 'pestana' } as const, 'resumen')
const vivoA = atom(VIVO, {})
/** Lo que se busca en la pestaña Videos (número, código o palabra del título); vacío = sin búsqueda. */
const busquedaA = atom({ plugin: 'seedance-panel', key: 'busqueda' } as const, '')
/** Qué se ve dentro del prompt abierto: 'prompt' | 'cambios' | 'entrega'. */
const vistaA = atom({ plugin: 'seedance-panel', key: 'vista' } as const, 'prompt')
/** Para qué tema de la app se dibuja el vidrio: 'auto' (el tema de la app Claude), 'oscuro' o 'claro'. El vidrio es transparente, así
 * que la letra depende del fondo: blanca con la app en oscuro, oscura con la app en claro. Se guarda entre sesiones. */
const tintaA = atom({ plugin: 'seedance-panel', key: 'tinta' } as const, 'auto')
/** El último video sobre el que pulsaste algo: su tarjeta destella una vez. */
const destelloA = atom({ plugin: 'seedance-panel', key: 'destello' } as const, null)
/** Videos por página en la pestaña Videos: el dibujo total del panel debe ser pequeño (con los 64 videos del lote 19 a la vez
 * pasaba de mil elementos y el panel no dibujaba, 14-nov). Cada tarjeta es un Svg de ~3,6 KB. */
const PAG = 10
const paginaA = atom({ plugin: 'seedance-panel', key: 'pagina' } as const, 0)
/** Último fallo al leer el estado: se muestra en el panel (antes se perdía y el panel quedaba en «Cargando…» sin decir por qué). */
const errorA = atom({ plugin: 'seedance-panel', key: 'error' } as const, null)
/** Filtro de la lista de videos y marcas «visto» (id → sha del texto que viste; si el texto cambia, vuelve a «sin ver»). */
const filtroA = atom({ plugin: 'seedance-panel', key: 'filtro' } as const, 'todos')
/** Orden de la lista: 'num' (por número) o 'dur' (los más largos primero). Se guarda entre sesiones. */
const ordenA = atom({ plugin: 'seedance-panel', key: 'orden' } as const, 'num')
const vistosA = atom({ plugin: 'seedance-panel', key: 'vistos' } as const, {})
const copiadosA = atom({ plugin: 'seedance-panel', key: 'copiados' } as const, {})
const cambiosA = atom({ plugin: 'seedance-panel', key: 'cambios' } as const, {})
/** Texto de cada prompt, pedido aparte (el estado del panel no lo trae: con 64 videos pesaba 820 KB y no dibujaba). Clave: id@sha. */
const TEXTOS = { plugin: 'seedance-panel', key: 'textos-v2' } as const
/** El estado solo guarda una marca por texto (para redibujar); el texto vive en memoria y NO se persiste: guardar prompts
 * enteros hacía crecer el estado hasta que el panel dejaba de dibujar (14-nov). */
const textosA = atom(TEXTOS, {})
const memoria = new Map<string, string>()

const miles = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)} M` : `${Math.round(n / 1000)} k`)

const hhmm = (ms: number) => {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
const barra = (pct: number) => {
  const n = Math.max(0, Math.min(10, Math.round(pct / 10)))
  return '█'.repeat(n) + '░'.repeat(10 - n)
}
/** El mini-estado de cada prompt: qué pasa ahora y si la versión actual ya la copiaste. */
function miniEstado(v: Video, vivo: Vivo | undefined, copiado: string | undefined, cambio: Cambio | undefined): { texto: string; tono: Tono; icono: string } {
  if (vivo?.fase === 'pedido') return { texto: 'Pedido recibido', tono: 'vivo', icono: '🕓' }
  if (vivo?.fase === 'editando') return { texto: 'Modificando…', tono: 'vivo', icono: '✏️' }
  if (vivo?.fase === 'sin-cambios') return { texto: 'Terminó sin cambios', tono: 'error', icono: '⚠️' }
  if (copiado === v.sha) return { texto: 'Copiado', tono: 'ok', icono: '✅' }
  if (cambio && cambio.sha === v.sha) return { texto: `Nuevo ${hhmm(cambio.at)} · sin copiar`, tono: 'nuevo', icono: '🆕' }
  if (copiado) return { texto: 'Cambió desde tu copia', tono: 'nuevo', icono: '🆕' }
  return { texto: 'Sin copiar', tono: 'neutro', icono: '⬜' }
}

async function storeMap<T>($: EngineInterface, key: string): Promise<Record<string, T>> {
  const v = await $.store.get(key)
  return v && typeof v === 'object' ? (v as Record<string, T>) : {}
}

/** Ruta absoluta de tools/panel_estado.py: se resuelve una vez, cuando la sesión aún está en la raíz del proyecto (si el
 * directorio de trabajo cambia después, la ruta relativa dejaría de existir). */
let scriptEstado: string | null = null

async function rutaScript($: EngineInterface): Promise<string> {
  if (scriptEstado) return scriptEstado
  const rel = 'tools/panel_estado.py'
  for (const pre of ['', '../', '../../', '../../../']) {
    try {
      await $.fs.stat(pre + rel)
      const r = await $.process.run(['py', '-c', `import os,sys;sys.stdout.write(os.path.abspath(${JSON.stringify(pre + rel)}))`], { timeoutMs: 10_000 })
      scriptEstado = r.exitCode === 0 && r.stdout.trim() ? r.stdout.trim() : pre + rel
      return scriptEstado
    } catch {
      // se prueba un nivel más arriba
    }
  }
  return rel
}

// 24-nov: un solo refresco a la vez. Antes cada llamada a una herramienta (también las de los subagentes) lanzaba su propio `py`; con
// decenas de llamadas por minuto se apilaban procesos, la máquina se ahogaba, el panel agotaba el tiempo y se veía en blanco o repitiéndose.
let refrescoEnCurso: Promise<void> | null = null
let repetir: { lote?: number } | null = null
let ultimoRefresco = 0
async function refrescar($: EngineInterface, lote?: number): Promise<void> {
  if (refrescoEnCurso) {
    repetir = { lote } // se repite UNA vez al terminar, con lo último pedido
    return refrescoEnCurso
  }
  ultimoRefresco = Date.now()
  refrescoEnCurso = refrescarYa($, lote).finally(() => {
    refrescoEnCurso = null
  })
  await refrescoEnCurso
  if (repetir) {
    const r = repetir
    repetir = null
    await refrescar($, r.lote)
  }
}

async function refrescarYa($: EngineInterface, lote?: number) {
  let actual = lote
  if (actual === undefined) actual = (await $.state.get(DATOS)).value?.lote
  const argv = ['py', '-X', 'utf8', await rutaScript($), ...(actual ? ['--lote', String(actual)] : [])]
  try {
    // 24-nov: con Whisper/Demucs/MediaPipe en marcha el script tarda 25 s o más (solo importar ciclo.py cuesta 3-5 s); con 30 s se
    // agotaba y el panel mostraba error. 90 s da margen.
    const r = await $.process.run(argv, { timeoutMs: 90_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
    const d = JSON.parse(r.stdout) as Omit<Datos, 'leido'>
    await update($, datosA, () => ({ ...d, leido: Date.now() }))
    await update($, errorA, () => null)
  } catch (err) {
    const motivo = `${String(err)} (script: ${argv[3]})`
    await update($, errorA, () => motivo)
    await update($, datosA, prev => (prev ? { ...prev, error: String(err) } : prev))
  }
}

/** Texto del prompt de un video: de la caché o, si falta, de `panel_estado.py --prompt <id>` (se guarda por id@sha). */
async function textoPrompt($: EngineInterface, v: Video): Promise<string> {
  const clave = `${v.id}@${v.sha}`
  const guardado = memoria.get(clave)
  if (guardado) return guardado
  try {
    const r = await $.process.run(['py', '-X', 'utf8', await rutaScript($), '--prompt', v.id], { timeoutMs: 30_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
    const texto = r.stdout
    for (const k of [...memoria.keys()]) if (k.startsWith(`${v.id}@`)) memoria.delete(k)
    memoria.set(clave, texto)
    await update($, textosA, m => ({ ...(m ?? {}), [clave]: Date.now() }))
    return texto
  } catch {
    return ''
  }
}

/** Corre el lint de los videos que no lo tienen (o cuyo texto cambió) y refresca el panel con cada tanda. Una sola a la vez. */
let lintando = false
async function lintear($: EngineInterface, ids: string[]) {
  if (lintando || ids.length === 0) return
  lintando = true
  try {
    const script = await rutaScript($)
    for (let i = 0; i < ids.length; i += 10) {
      await $.process.run(['py', '-X', 'utf8', script, '--lint', ...ids.slice(i, i + 10)], { timeoutMs: 60_000 })
      await refrescar($)
    }
  } catch {
    // el lint es un extra: si falla, el panel sigue
  } finally {
    lintando = false
  }
}

/** Refresca y calcula en segundo plano el lint de lo que falte. */
async function refrescarYLint($: EngineInterface) {
  await refrescar($)
  const datos = (await $.state.get(DATOS)).value
  const faltan = (datos?.videos ?? []).filter(v => !v.lint).map(v => v.id)
  if (faltan.length) void lintear($, faltan)
}

/** Guarda la decisión del usuario sobre un pendiente (tools/pendientes.py resolver). */
async function resolverPendiente($: EngineInterface, p: Pendiente, k: string) {
  const raiz = await rutaProyecto($)
  try {
    const r = await $.process.run(['py', '-X', 'utf8', `${raiz}\\tools\\pendientes.py`, 'resolver', p.id, k], { cwd: raiz, timeoutMs: 15_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
    $.ui.toast(`Decisión guardada (${p.id}: ${k}). Pulsa «Que Claude las aplique» cuando termines.`)
  } catch (err) {
    $.ui.toast(`No se pudo guardar la decisión: ${String(err)}`)
  }
  await refrescar($)
}

/** Marca o desmarca un video como visto (la marca vale para ese texto exacto). */
async function marcarVisto($: EngineInterface, v: Video) {
  const actual = await storeMap<string>($, 'vistos')
  if (actual[v.id] === v.sha) delete actual[v.id]
  else actual[v.id] = v.sha
  await $.store.set('vistos', actual)
  await update($, vistosA, () => actual)
  if (actual[v.id] === v.sha) await destellar($, v.id, 'ok')
}

/** Un prompt se está editando: marca «Modificando…» en el panel. */
async function marcarEditando($: EngineInterface, ids: string[]) {
  const now = Date.now()
  await update($, vivoA, m => {
    const n = { ...m }
    for (const id of ids) n[id] = { fase: 'editando', pedido: m[id]?.pedido ?? '', at: m[id]?.at ?? now }
    return n
  })
}

/** Fin del turno principal: lo editado pasa a «Listo», lo pedido sin editar a «Terminó sin cambios». */
async function cerrarTurno($: EngineInterface) {
  const vivo = (await $.state.get(VIVO)).value ?? {}
  const ids = Object.keys(vivo).filter(id => vivo[id]?.fase !== 'sin-cambios')
  if (ids.length === 0) return
  await refrescar($)
  const datos = (await $.state.get(DATOS)).value
  const cambios = await storeMap<Cambio>($, 'cambios')
  const nuevoVivo: Record<string, Vivo> = { ...vivo }
  for (const id of ids) {
    const cur = vivo[id]
    if (!cur) continue
    const v = datos?.videos.find(x => x.id === id)
    if (cur.fase === 'editando' && v) {
      cambios[id] = { at: Date.now(), pedido: cur.pedido, sha: v.sha }
      delete nuevoVivo[id]
    } else {
      nuevoVivo[id] = { ...cur, fase: 'sin-cambios' }
    }
  }
  await $.store.set('cambios', cambios)
  await update($, cambiosA, () => cambios)
  await update($, vivoA, () => nuevoVivo)
}

async function copiar($: EngineInterface, v: Video, surface?: string) {
  let ok = false
  const texto = v.prompt || (await textoPrompt($, v))
  if (!texto) {
    $.ui.toast(`No se pudo leer el prompt del video ${v.num}`)
    return
  }
  try {
    ok = (await $.ui.copy({ text: texto, ...(surface ? { surface: surface as never } : {}) })).isCopied
  } catch {
    ok = false
  }
  if (!ok) {
    // el escritorio de Windows: el portapapeles del sistema por PowerShell (texto UTF-8 por stdin)
    try {
      const r = await $.process.run(
        ['powershell', '-NoProfile', '-Command',
          '[Console]::InputEncoding=[Text.Encoding]::UTF8; Set-Clipboard -Value ([Console]::In.ReadToEnd())'],
        { stdin: texto, timeoutMs: 15_000 },
      )
      ok = r.exitCode === 0
    } catch {
      ok = false
    }
  }
  if (!ok) {
    $.ui.toast(`No se pudo copiar el video ${v.num}: ábrelo y selecciona el texto`)
    return
  }
  // lo copiado se guarda en evidencia/<id>/copia-panel.txt: «Qué cambió» compara contra ese texto exacto
  try {
    await $.process.run(['py', '-X', 'utf8', await rutaScript($), '--copiado', v.id], { timeoutMs: 15_000 })
  } catch {
    // sin la copia guardada, «Qué cambió» compara con la versión guardada más cercana
  }
  for (const k of [...memoria.keys()]) if (k.startsWith(`cambios:${v.id}@`)) memoria.delete(k)
  const copiados = { ...(await storeMap<string>($, 'copiados')), [v.id]: v.sha }
  await $.store.set('copiados', copiados)
  await update($, copiadosA, () => copiados)
  await update($, vivoA, m => {
    const n = { ...m }
    delete n[v.id]
    return n
  })
  $.ui.toast(`Prompt del video ${v.num} copiado (v${v.version})`)
  await destellar($, v.id, 'ok')
}

/** Raíz absoluta del proyecto, derivada de la ruta ya resuelta de tools/panel_estado.py. */
async function rutaProyecto($: EngineInterface): Promise<string> {
  const script = await rutaScript($)
  return script.replace(/[\\/]tools[\\/]panel_estado\.py$/, '')
}

/** Abre evidencia/<id>/revision.html en el navegador del sistema; si no existe, la genera primero con tools/revision.py. */
async function abrirRevision($: EngineInterface, v: Video) {
  const raiz = await rutaProyecto($)
  const hoja = `${raiz}\\evidencia\\${v.id}\\revision.html`
  let existe = false
  try {
    await $.fs.stat(hoja)
    existe = true
  } catch {
    existe = false
  }
  if (!existe) {
    $.ui.toast(`Generando la hoja de revisión del video ${v.num}… (la primera vez tarda ~30 s)`)
    try {
      const r = await $.process.run(['py', '-X', 'utf8', `${raiz}\\tools\\revision.py`, v.id], { cwd: raiz, timeoutMs: 180_000 })
      if (r.exitCode !== 0) {
        $.ui.toast(`No se pudo generar la hoja del video ${v.num}: ${r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`}`)
        return
      }
    } catch (err) {
      $.ui.toast(`No se pudo generar la hoja del video ${v.num}: ${String(err)}`)
      return
    }
  }
  try {
    const r = await $.process.run(['powershell', '-NoProfile', '-Command', `Start-Process -FilePath '${hoja}'`], { timeoutMs: 15_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
  } catch (err) {
    $.ui.toast(`No se pudo abrir la hoja: ${String(err)}. Ábrela a mano: ${hoja}`)
  }
}

/** Regenera catalogo/catalogo.html con tools/catalogo.py (rápido: las miniaturas están en caché) y lo abre en el navegador del sistema. */
async function abrirCatalogo($: EngineInterface) {
  const raiz = await rutaProyecto($)
  const hoja = `${raiz}\\catalogo\\catalogo.html`
  try {
    const g = await $.process.run(['py', '-X', 'utf8', `${raiz}\\tools\\catalogo.py`, 'html'], { cwd: raiz, timeoutMs: 120_000 })
    if (g.exitCode !== 0) $.ui.toast(`No se pudo regenerar el catálogo (se abre la última versión): ${g.stderr.trim().split('\n').pop() || `código ${g.exitCode}`}`)
  } catch (err) {
    $.ui.toast(`No se pudo regenerar el catálogo (se abre la última versión): ${String(err)}`)
  }
  try {
    await $.fs.stat(hoja)
  } catch {
    $.ui.toast(`Todavía no existe el catálogo: ${hoja}`)
    return
  }
  try {
    const r = await $.process.run(['powershell', '-NoProfile', '-Command', `Start-Process -FilePath '${hoja}'`], { timeoutMs: 15_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
  } catch (err) {
    $.ui.toast(`No se pudo abrir el catálogo: ${String(err)}. Ábrelo a mano: ${hoja}`)
  }
}

/** Textos que se piden aparte a panel_estado.py (entrega, cambios): viven en `memoria` con una marca en el estado para redibujar.
 * `fallos` guarda el motivo si la lectura falló (se reintenta al volver a pulsar) y `enCurso` evita pedir lo mismo dos veces. */
const fallos = new Map<string, string>()
const enCurso = new Set<string>()
async function pedirTexto($: EngineInterface, clave: string, args: string[], timeoutMs = 30_000): Promise<void> {
  if (memoria.has(clave) || fallos.has(clave) || enCurso.has(clave)) return
  enCurso.add(clave)
  try {
    const r = await $.process.run(['py', '-X', 'utf8', await rutaScript($), ...args], { timeoutMs })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
    memoria.set(clave, r.stdout)
  } catch (err) {
    fallos.set(clave, String(err))
  } finally {
    enCurso.delete(clave)
  }
  await update($, textosA, m => ({ ...(m ?? {}), [clave]: Date.now() }))
}

/** Las frases que cambiaron respecto a lo que copiaste (panel_estado.py --cambios; traduce, así que puede tardar la primera vez). */
function pedirCambios($: EngineInterface, v: Video, copiado: string | undefined): Promise<void> {
  return pedirTexto($, `cambios:${v.id}@${v.sha}@${copiado ?? ''}`, ['--cambios', v.id, ...(copiado ? [copiado] : [])], 180_000)
}

/** El resumen de la entrega de un video (evidencia/<id>/entrega.md). */
function pedirEntrega($: EngineInterface, v: Video): Promise<void> {
  return pedirTexto($, `entrega:${v.id}`, ['--entrega', v.id])
}

/** Pulsar «Qué cambió»: se muestra esa vista y, si antes falló, se reintenta. */
async function verCambios($: EngineInterface, v: Video, copiado: string | undefined) {
  fallos.delete(`cambios:${v.id}@${v.sha}@${copiado ?? ''}`)
  await update($, vistaA, () => 'cambios')
  await pedirCambios($, v, copiado)
}

/** Pulsar «Entrega»: se vuelve a leer el archivo cada vez (puede haber cambiado). */
async function verEntrega($: EngineInterface, v: Video) {
  memoria.delete(`entrega:${v.id}`)
  fallos.delete(`entrega:${v.id}`)
  await update($, vistaA, () => 'entrega')
  await pedirEntrega($, v)
}

/** Cambia para qué tema de la app se dibuja el vidrio: automático → oscuro → claro → automático. */
async function cambiarTinta($: EngineInterface, actual: string) {
  const nueva = actual === 'auto' ? 'oscuro' : actual === 'oscuro' ? 'claro' : 'auto'
  await $.store.set('tinta', nueva)
  await update($, tintaA, () => nueva)
  $.ui.toast(nueva === 'auto' ? 'Vidrio: automático (según el tema de la app)' : `Vidrio: fijado para la app en ${nueva}`)
}

/** Elige el orden de la lista de videos y lo recuerda para la próxima sesión. */
async function elegirOrden($: EngineInterface, orden: 'num' | 'dur') {
  await $.store.set('orden', orden)
  await update($, ordenA, () => orden)
  await update($, paginaA, () => 0)
}

/** La tarjeta de un video destella una vez (única animación del panel: solo al pulsar algo). */
async function destellar($: EngineInterface, id: string, tono: Tono) {
  await update($, destelloA, () => ({ id, tono, at: Date.now() }))
}

/** Cuántos pedidos se han enviado desde el panel: cambia la clave del campo de texto para que quede vacío tras enviar. */
let nPedidos = 0

/** Envía a Claude un pedido de cambio con el video ya identificado (corre cuando Claude queda libre). */
async function pedirCambio($: EngineInterface, v: Video, lote: number, texto: string) {
  const t = texto.trim()
  if (!t) return
  nPedidos += 1
  void $.prompt.submit({ text: `Video ${v.num} del lote ${lote} (${v.codigo || `V${v.num}`}, prompts/${v.id}.md): ${t}` }).catch(() => {
    $.ui.toast(`No se pudo enviar el pedido del video ${v.num}: escríbelo en el chat`)
  })
  $.ui.toast(`Pedido del video ${v.num} enviado a Claude`)
  await destellar($, v.id, 'vivo')
}

/** Guarda cómo salió el video generado (tools/resultados.py veredicto: el mismo registro del panel Resultados).
 * Pulsar el veredicto que ya está puesto lo quita. */
async function ponerVeredicto($: EngineInterface, v: Video, valor: 'bien' | 'regular' | 'mal') {
  const raiz = await rutaProyecto($)
  const nuevo = v.resultado === valor && !v.resultado_corregido ? 'ninguno' : valor
  try {
    const r = await $.process.run(['py', '-X', 'utf8', `${raiz}\\tools\\resultados.py`, 'veredicto', v.id, nuevo], { cwd: raiz, timeoutMs: 20_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
    $.ui.toast(nuevo === 'ninguno'
      ? `Video ${v.num}: veredicto quitado`
      : `Video ${v.num}: salió ${nuevo}.${nuevo === 'bien' ? '' : ' Las etiquetas de fallo y la nota se ponen en /resultados.'}`)
    await destellar($, v.id, nuevo === 'bien' ? 'ok' : nuevo === 'regular' ? 'vivo' : nuevo === 'mal' ? 'error' : 'neutro')
  } catch (err) {
    $.ui.toast(`No se pudo guardar el veredicto del video ${v.num}: ${String(err)}`)
  }
  await refrescar($)
}

/** Abre el video original con el reproductor del sistema. */
async function abrirOriginal($: EngineInterface, v: { num?: number | string; original?: string }) {
  if (!v.original) {
    $.ui.toast(`No encuentro el video original del video ${v.num}`)
    return
  }
  try {
    const r = await $.process.run(['powershell', '-NoProfile', '-Command', `Start-Process -FilePath '${v.original.replace(/'/g, "''")}'`], { timeoutMs: 15_000 })
    if (r.exitCode !== 0) throw new Error(r.stderr.trim().split('\n').pop() || `código ${r.exitCode}`)
  } catch (err) {
    $.ui.toast(`No se pudo abrir el video: ${String(err)}. Ábrelo a mano: ${v.original}`)
  }
}

function idsEditados(tool: string, input: { file_path?: unknown; command?: unknown }): string[] {
  let target = ''
  if (tool === 'Edit' || tool === 'Write') target = String(input.file_path ?? '')
  else if (tool === 'Bash' || tool === 'PowerShell') {
    const cmd = String(input.command ?? '')
    if (WRITES_RX.test(cmd)) target = cmd
  }
  return [...new Set([...target.matchAll(PROMPT_RX)].map(m => m[1]).filter((x): x is string => !!x))]
}

/** Las tres pestañas del panel. Lo que se elige se guarda en el estado de la sesión. */
const PESTANAS = ['resumen', 'videos', 'pendientes'] as const
type Pestana = (typeof PESTANAS)[number]

/** Lo que se puede ver dentro de un prompt abierto. */
const VISTAS = ['prompt', 'cambios', 'entrega'] as const
type Vista = (typeof VISTAS)[number]

/** Color con nombre de cada tono, para el modo sin SVG (terminal). */
const colorTexto = (t: Tono) => (t === 'ok' ? 'green' : t === 'vivo' ? 'yellow' : t === 'nuevo' ? 'cyan' : t === 'error' ? 'red' : 'gray')

/** Para buscar sin que importen mayúsculas ni tildes. */
const sinTildes = (t: string) => t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/** Los segundos que una tarjeta se dibuja con su destello tras pulsar algo. */
const DESTELLO_MS = 6000

type FraseCambio = { en: string; es: string }
type Cambios = { base: string; total: number; aviso: string; cambios: { antes: FraseCambio[]; ahora: FraseCambio[] }[] }

// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function dibujar($: EngineInterface, e: any) {
  const table = $.ui.resolve(e)
  const { Box, Text, Button, Code, Input, Markdown } = table
  // En la terminal la tabla trae un Svg que no dibuja nada (solo su alt): allí se usa la versión en texto.
  const Svg = e.surface !== 'terminal' && 'Svg' in table ? table.Svg : undefined
  const d = await read($, datosA)
  const ab = ((await read($, abiertosA)) ?? {}) as Record<string, boolean>
  const vivo = ((await read($, vivoA)) ?? {}) as Record<string, Vivo>
  const copiados = ((await read($, copiadosA)) ?? {}) as Record<string, string>
  const cambios = ((await read($, cambiosA)) ?? {}) as Record<string, Cambio>
  const textos = ((await read($, textosA)) ?? {}) as unknown as Record<string, number>
  const errorLectura = (await read($, errorA)) as string | null
  const paginaGuardada = ((await read($, paginaA)) as number) || 0
  const filtro = ((await read($, filtroA)) as string) || 'todos'
  const vistos = ((await read($, vistosA)) ?? {}) as Record<string, string>
  const pestanaGuardada = (await read($, pestanaA)) as string
  const busquedaGuardada = (await read($, busquedaA)) as unknown
  const busqueda = typeof busquedaGuardada === 'string' ? busquedaGuardada : ''
  const vistaGuardada = (await read($, vistaA)) as string
  const destelloGuardado = (await read($, destelloA)) as Destello | null
  const destello = destelloGuardado && typeof destelloGuardado === 'object' && Date.now() - destelloGuardado.at < DESTELLO_MS ? destelloGuardado : null
  const orden = (await read($, ordenA)) === 'dur' ? 'dur' : 'num'
  const tintaGuardada = (await read($, tintaA)) as unknown
  const tinta = tintaGuardada === 'oscuro' || tintaGuardada === 'claro' ? tintaGuardada : 'auto'

  if (!d) {
    return (
      <Box flexDirection="column" gap={1}>
        <Text dimColor>{errorLectura ? 'No se pudo leer el estado del proyecto:' : 'Cargando el estado del proyecto…'}</Text>
        {errorLectura && <Text color="red">{errorLectura}</Text>}
        <Button key="actualizar" onPress={() => void refrescar($)}>⟳ Actualizar</Button>
      </Box>
    )
  }

  /** El tema de la app para el que se dibuja el vidrio (lo fijado por el usuario o, en automático, el que usa la app). */
  const app: 'oscuro' | 'claro' = tinta === 'auto' ? (d.tema_app === 'claro' ? 'claro' : 'oscuro') : tinta
  const tema = temaDeApp(app)
  const pestana: Pestana = (PESTANAS as readonly string[]).includes(pestanaGuardada) ? (pestanaGuardada as Pestana) : 'resumen'
  const irPestana = (k: Pestana) => () => update($, pestanaA, () => k)

  const pend = d.pendientes ?? []
  const pendAbiertos = pend.filter(p => p.estado === 'abierto')
  const pendResueltos = pend.filter(p => p.estado === 'resuelto')
  const conPend = new Set(pendAbiertos.map(p => p.video))
  /** Prompt con un cambio que aún no copiaste (nuevo tras un pedido o distinto de tu última copia). */
  const esNuevo = (v: Video) => copiados[v.id] !== v.sha && (cambios[v.id]?.sha === v.sha || !!copiados[v.id])
  const FILTROS: { k: string; t: string; f: (v: Video) => boolean }[] = [
    { k: 'todos', t: 'Todos', f: () => true },
    { k: 'nuevos', t: 'Nuevos', f: esNuevo },
    { k: 'sin-copiar', t: 'Sin copiar', f: v => copiados[v.id] !== v.sha },
    { k: 'sin-visto', t: 'Sin ver', f: v => vistos[v.id] !== v.sha },
    // «Por generar»: los que aún no tienen veredicto (el usuario marca cómo salió cada video en cuanto lo genera)
    { k: 'por-generar', t: 'Por generar', f: v => !v.resultado },
    { k: 'por-rehacer', t: 'Salieron mal o regular', f: v => (v.resultado === 'mal' || v.resultado === 'regular') && !v.resultado_corregido },
    { k: 'pendientes', t: 'Con pendientes', f: v => conPend.has(v.id) },
    { k: 'editados', t: 'Editados tras auditar', f: v => v.ediciones > 0 || v.estado === 'APROBADO*' },
    { k: 'sin-entregar', t: 'Sin entregar', f: v => v.cola !== 'entregado' },
    { k: 'lint-rojo', t: 'Lint con errores', f: v => (v.lint?.errores ?? 0) > 0 },
  ]
  const cuenta: Record<string, number> = {}
  for (const x of FILTROS) cuenta[x.k] = d.videos.filter(x.f).length
  // Buscador: un número busca ese número de video; un texto busca en código (ROL-019), título e id
  const busca = sinTildes(busqueda.trim())
  const coincide = (v: Video) => {
    if (!busca) return true
    if (/^\d+$/.test(busca)) return String(v.num) === String(Number(busca))
    return sinTildes(`${v.codigo ?? ''} ${v.titulo} ${v.id}`).includes(busca)
  }
  const filtrados = d.videos.filter((FILTROS.find(x => x.k === filtro) ?? FILTROS[0]!).f).filter(coincide)
  // Orden por duración: los más largos primero; a igual duración, por número
  const lista = orden === 'dur' ? [...filtrados].sort((a, b) => (b.dur ?? 0) - (a.dur ?? 0) || a.num - b.num) : filtrados
  const seg = (v: Video | undefined) => `${Math.round((v?.dur ?? 0) * 10) / 10} s`
  const paginas = Math.max(1, Math.ceil(lista.length / PAG))
  const pagina = Math.max(0, Math.min(paginas - 1, paginaGuardada))
  const grupo = lista.slice(pagina * PAG, pagina * PAG + PAG)
  const irPagina = (p: number) => () => update($, paginaA, () => Math.max(0, Math.min(paginas - 1, p)))
  const elegirFiltro = (k: string) => async () => {
    await update($, filtroA, () => k)
    await update($, paginaA, () => 0)
  }
  /** Busca en todos los videos del lote (quita el filtro puesto); vacío = quitar la búsqueda. */
  const buscar = async (texto: string) => {
    await update($, busquedaA, () => texto.trim())
    await update($, paginaA, () => 0)
    if (texto.trim()) await update($, filtroA, () => 'todos')
  }
  /** Abre la pestaña Videos con un filtro puesto (atajos del Resumen). */
  /** Atajo del Resumen: los videos que faltan por generar, del más largo al más corto. */
  const verPorGenerar = async () => {
    await elegirOrden($, 'dur')
    await verFiltro('por-generar')()
  }
  const verFiltro = (k: string) => async () => {
    await update($, busquedaA, () => '')
    await update($, filtroA, () => k)
    await update($, paginaA, () => 0)
    await update($, pestanaA, () => 'videos')
  }
  /** El prompt abierto: como mucho uno (si una versión anterior dejó varios marcados, vale el primero). */
  const abiertoK = Object.keys(ab).find(key => key.startsWith('p-') && ab[key]) ?? null
  /** Solo un prompt abierto a la vez: el panel queda corto y el texto dibujado nunca pasa del límite del motor. */
  const soloAbierto = async (id: string | null) => {
    await update($, vistaA, () => 'prompt')
    await update($, abiertosA, m => {
      const n: Record<string, boolean> = {}
      for (const [key, val] of Object.entries(m ?? {})) if (!key.startsWith('p-')) n[key] = val
      if (id) n[`p-${id}`] = true
      return n
    })
  }
  const alternarPrompt = (v: Video) => async () => {
    const abierta = abiertoK === `p-${v.id}`
    await soloAbierto(abierta ? null : v.id)
    if (!abierta) void textoPrompt($, v)
  }
  /** Salta a un video: pestaña Videos, sin filtro ni búsqueda, su página, su prompt abierto y un destello para ubicarlo. */
  const irAlVideo = async (id: string) => {
    const i = d.videos.findIndex(x => x.id === id)
    if (i < 0) return
    await update($, busquedaA, () => '')
    await update($, filtroA, () => 'todos')
    await update($, paginaA, () => Math.floor(i / PAG))
    await soloAbierto(id)
    await update($, pestanaA, () => 'videos')
    await destellar($, id, 'nuevo')
    void textoPrompt($, d.videos[i]!)
  }
  const idx = d.lotes.indexOf(d.lote)
  const cola = d.cola
  const enLote = (ids: string[]) => ids.filter(id => d.videos.some(v => v.id === id))
  const vnum = (id: string) => {
    const v = d.videos.find(x => x.id === id)
    return v ? v.codigo || `V${v.num}` : `V${id.match(/-v(\d+)/)?.[1] ?? id}`
  }
  const entregados = enLote(cola.entregados)
  const listos = enLote(cola.listos)
  const activos = enLote(cola.activos)

  // Encabezado: siempre a la vista, encima de las pestañas
  const cabecera = Svg ? (
    <Svg
      source={svgCabecera(d.lote, cola.activos.map(vnum).join(', '), cola.listos.length, entregados.length, d.videos.length, !!cola.detenida, tema)}
      alt={`Seedance, lote ${d.lote}. Cola ${cola.detenida ? 'detenida por 429' : 'activa'}. Activo: ${cola.activos.join(', ') || 'ninguno'}. Listos ${cola.listos.length} de 3. Entregados ${entregados.length} de ${d.videos.length}.`}
    />
  ) : (
    <Box flexDirection="column">
      <Text bold size="heading">Seedance · Lote {d.lote}</Text>
      <Text>
        {cola.detenida ? <Text color="red">● Cola detenida por 429</Text> : <Text color="green">● Cola activa</Text>}
        <Text dimColor> · Activo {cola.activos.map(vnum).join(', ') || '—'} · Listos {cola.listos.length}/3 · Entregados {entregados.length}/{d.videos.length}</Text>
      </Text>
    </Box>
  )

  const TABS: { k: Pestana; t: string }[] = [
    { k: 'resumen', t: 'Resumen' },
    { k: 'videos', t: `Videos ${d.videos.length}` },
    { k: 'pendientes', t: pendAbiertos.length ? `Pendientes ${pendAbiertos.length}` : 'Pendientes' },
  ]

  // ── Pestaña Resumen: cómo va el lote, qué espera por ti y las acciones generales ──
  const dibujarResumen = () => {
    const conFid = d.videos.filter(v => v.fidelidad && v.fidelidad.pct !== null)
    const media = conFid.length ? Math.round(conFid.reduce((a, v) => a + (v.fidelidad?.pct ?? 0), 0) / conFid.length) : null
    const lintRojo = cuenta['lint-rojo'] ?? 0
    const nuevos = cuenta['nuevos'] ?? 0
    const sinVer = cuenta['sin-visto'] ?? 0
    const porRehacer = cuenta['por-rehacer'] ?? 0
    const porGenerar = cuenta['por-generar'] ?? 0
    const enVivo = d.videos.filter(v => vivo[v.id])
    const tareas: { k: string; texto: string; boton: string; ir: () => unknown }[] = []
    if (pendAbiertos.length) tareas.push({ k: 'pend', texto: `🟠 ${pendAbiertos.length} ${pendAbiertos.length === 1 ? 'decisión' : 'decisiones'} por tomar`, boton: 'Ver →', ir: irPestana('pendientes') })
    if (pendResueltos.length) tareas.push({ k: 'aplicar', texto: `✔ ${pendResueltos.length} ${pendResueltos.length === 1 ? 'decisión tuya espera' : 'decisiones tuyas esperan'} que Claude la${pendResueltos.length === 1 ? '' : 's'} aplique`, boton: 'Ver →', ir: irPestana('pendientes') })
    if (nuevos) tareas.push({ k: 'nuevos', texto: `🆕 ${nuevos} ${nuevos === 1 ? 'prompt nuevo' : 'prompts nuevos'} sin copiar`, boton: 'Ver →', ir: verFiltro('nuevos') })
    if (porGenerar) tareas.push({ k: 'generar', texto: `🎬 ${porGenerar} ${porGenerar === 1 ? 'video' : 'videos'} por generar (del más largo al más corto)`, boton: 'Ver →', ir: verPorGenerar })
    if (porRehacer) tareas.push({ k: 'rehacer', texto: `🔁 ${porRehacer} ${porRehacer === 1 ? 'video salió' : 'videos salieron'} mal o regular y espera${porRehacer === 1 ? '' : 'n'} corrección`, boton: 'Ver →', ir: verFiltro('por-rehacer') })
    if (lintRojo) tareas.push({ k: 'lint', texto: `🔴 ${lintRojo} con errores de lint`, boton: 'Ver →', ir: verFiltro('lint-rojo') })
    // «Sin ver» solo cuenta como tarea si usas la marca Visto (si no, serían siempre todos)
    if (sinVer && sinVer < d.videos.length) tareas.push({ k: 'visto', texto: `👁 ${sinVer} sin marcar como vistos`, boton: 'Ver →', ir: verFiltro('sin-visto') })
    return (
      <Box flexDirection="column" gap={1}>
        {Svg ? (
          <Svg
            key={`svg-resumen-${d.lote}`}
            source={svgResumen({ lote: d.lote, total: d.videos.length, entregados: entregados.length, listos: listos.length, activos: activos.length, fidelidad: media, conFidelidad: conFid.length, lintRojo }, tema)}
            alt={`Avance del lote ${d.lote}: ${entregados.length} de ${d.videos.length} videos entregados, ${listos.length} listos, ${activos.length} en curso. Fidelidad media ${media === null ? 'sin medir' : media + '%'}.`}
          />
        ) : (
          <Text>
            <Text bold>{entregados.length} de {d.videos.length} entregados</Text>
            <Text dimColor> · {listos.length} listos · {activos.length} en curso · fidelidad media {media === null ? '—' : `${media}%`}</Text>
          </Text>
        )}

        {enVivo.length > 0 && (
          <Box flexDirection="column" gap={0}>
            <Text bold size="body">Ahora mismo</Text>
            {enVivo.map(v => {
              const fase = vivo[v.id]?.fase
              return (
                <Box key={`vivo-${v.id}`} flexDirection="row" justifyContent="space-between" alignItems="center" gap={1}>
                  <Text size="body" color={fase === 'sin-cambios' ? 'red' : 'yellow'}>
                    {fase === 'pedido' ? '🕓 Pedido recibido' : fase === 'editando' ? '✏️ Modificando' : '⚠️ Terminó sin cambios'} · video {v.num} {v.codigo ?? ''}
                  </Text>
                  <Button key={`vivo-ir-${v.id}`} variant="secondary" onPress={() => void irAlVideo(v.id)}><Text size="caption">Ver →</Text></Button>
                </Box>
              )
            })}
          </Box>
        )}

        <Text bold size="body">Para ti ahora</Text>
        {tareas.length === 0 && <Text color="green" size="body">✓ Todo al día: nada espera por ti en este lote.</Text>}
        {tareas.map(t => (
          <Box key={`tarea-${t.k}`} flexDirection="row" justifyContent="space-between" alignItems="center" gap={1} borderStyle="round" borderColor={C.borde} paddingX={1}>
            <Box flexGrow={1} flexShrink={1} minWidth={0}><Text size="body">{t.texto}</Text></Box>
            <Button key={`tarea-ir-${t.k}`} variant="secondary" onPress={() => void t.ir()}><Text size="caption">{t.boton}</Text></Button>
          </Box>
        ))}

        <Text bold size="body">Acciones</Text>
        <Box flexDirection="row" gap={1} flexWrap="wrap">
          <Button key="guardar" variant="primary" onPress={() => void $.prompt.submit({ text: 'Guarda el estado' })}>
            <Text size="body">💾 Guardar estado</Text>
          </Button>
          <Button key="catalogo" variant="secondary" onPress={() => void abrirCatalogo($)}>
            <Text size="body">📇 Abrir catálogo</Text>
          </Button>
        </Box>
        {/* El vidrio es transparente: si la letra no se lee, es que la app no va en el tema que se detectó */}
        <Box flexDirection="row" gap={1} alignItems="center" flexWrap="wrap">
          <Text dimColor size="body">Vidrio para la app en {app}{tinta === 'auto' ? ' (automático, según el tema de la app)' : ' (fijado por ti)'}</Text>
          <Button key="tinta" variant="secondary" onPress={() => void cambiarTinta($, tinta)}><Text size="caption">Cambiar</Text></Button>
        </Box>
        {d.consumo && (
          <Text dimColor size="body">Última sesión: {d.consumo.llamadas} llamadas · {miles(d.consumo.salida)} de salida · {miles(d.consumo.nueva)} nuevos · {miles(d.consumo.cache)} de caché</Text>
        )}
      </Box>
    )
  }

  /** Dentro de un prompt abierto: las frases que cambiaron respecto a lo que copiaste, en español (y la nueva también en inglés). */
  const dibujarCambios = (v: Video) => {
    const clave = `cambios:${v.id}@${v.sha}@${copiados[v.id] ?? ''}`
    const crudo = memoria.get(clave)
    const fallo = fallos.get(clave)
    if (fallo) return <Text color="red" size="body">No se pudieron calcular los cambios: {fallo}</Text>
    if (crudo === undefined) {
      // tras una recarga del mod la vista sigue puesta pero el texto ya no está en memoria: se vuelve a pedir (una sola vez)
      void pedirCambios($, v, copiados[v.id])
      return <Text dimColor size="body">Comparando con lo que copiaste… (la primera vez tarda unos segundos por la traducción)</Text>
    }
    let c: Cambios
    try {
      c = JSON.parse(crudo) as Cambios
    } catch {
      return <Text color="red" size="body">No se pudieron leer los cambios.</Text>
    }
    if (!c.base) return <Text dimColor size="body">{c.aviso || 'No hay una versión anterior con la que comparar.'}</Text>
    if (!c.total) return <Text color="green" size="body">✓ Igual que {c.base}: no cambió nada.</Text>
    return (
      <Box flexDirection="column" gap={1}>
        <Text dimColor size="body">{c.total} {c.total === 1 ? 'cambio' : 'cambios'} respecto a {c.base}{c.aviso ? ` · ${c.aviso}` : ''}</Text>
        {c.cambios.map((g, n) => (
          <Box key={`cam-${v.id}-${n}`} flexDirection="column" borderStyle="round" borderColor={C.borde} paddingX={1} gap={0}>
            {g.antes.map((f, k) => <Text key={`ca-${n}-${k}`} color="red" size="body">− {f.es || f.en}</Text>)}
            {g.ahora.map((f, k) => <Text key={`cn-${n}-${k}`} color="green" size="body">+ {f.es || f.en}</Text>)}
            {g.ahora.filter(f => f.es).map((f, k) => <Text key={`ci-${n}-${k}`} dimColor size="caption">{f.en}</Text>)}
          </Box>
        ))}
        {c.total > c.cambios.length && <Text dimColor size="body">… y {c.total - c.cambios.length} cambios más: mira la hoja de Revisión.</Text>}
      </Box>
    )
  }

  /** Dentro de un prompt abierto: el resumen en español de la entrega (riesgos, plan B, qué quedó sin re-auditar). */
  const dibujarEntrega = (v: Video) => {
    const clave = `entrega:${v.id}`
    const texto = memoria.get(clave)
    const fallo = fallos.get(clave)
    if (fallo) return <Text color="red" size="body">No se pudo leer la entrega: {fallo}</Text>
    if (texto === undefined) {
      void pedirEntrega($, v)
      return <Text dimColor size="body">Leyendo la entrega…</Text>
    }
    return texto.trim() ? <Markdown text={texto} /> : <Text dimColor size="body">Este video todavía no tiene entrega escrita.</Text>
  }

  // ── Pestaña Videos: buscador, filtros, páginas y UNA tarjeta por video (estado + prompt + botones) ──
  const dibujarVideos = () => (
    <Box flexDirection="column" gap={1}>
      <Input key="buscar" placeholder="Buscar: número, código o palabra del título (Enter)" value={busqueda} submitLabel="buscar" onSubmit={(valor: string) => void buscar(valor)} />
      {busca !== '' && (
        <Box flexDirection="row" gap={1} alignItems="center" flexWrap="wrap">
          <Text size="body">«{busqueda}»: {lista.length} {lista.length === 1 ? 'video' : 'videos'}</Text>
          <Button key="buscar-quitar" variant="secondary" onPress={() => void buscar('')}><Text size="caption">✕ Quitar búsqueda</Text></Button>
        </Box>
      )}
      {/* Filtros: solo los que tienen algún video (más «Todos» y el que esté puesto) */}
      <Box flexDirection="row" gap={1} flexWrap="wrap">
        {FILTROS.filter(x => x.k === 'todos' || x.k === filtro || (cuenta[x.k] ?? 0) > 0).map(x => (
          <Button key={`f-${x.k}`} variant={filtro === x.k ? 'primary' : 'secondary'} onPress={() => void elegirFiltro(x.k)()}>
            <Text size="caption">{x.t} {cuenta[x.k] ?? 0}</Text>
          </Button>
        ))}
      </Box>
      {/* Orden de la lista: por número o con los más largos primero */}
      <Box flexDirection="row" gap={1} flexWrap="wrap" alignItems="center">
        <Text dimColor size="caption">Orden:</Text>
        <Button key="orden-num" variant={orden === 'num' ? 'primary' : 'secondary'} onPress={() => void elegirOrden($, 'num')}><Text size="caption">Por número</Text></Button>
        <Button key="orden-dur" variant={orden === 'dur' ? 'primary' : 'secondary'} onPress={() => void elegirOrden($, 'dur')}><Text size="caption">Más largos primero</Text></Button>
      </Box>
      {/* Páginas: cada botón lleva el primer video de esa página (su número o, en orden por duración, sus segundos) */}
      {paginas > 1 && (
        <Box flexDirection="row" gap={1} flexWrap="wrap" alignItems="center">
          <Button key="pag-ant" onPress={irPagina(pagina - 1)}><Text size="caption">◀</Text></Button>
          {Array.from({ length: paginas }, (_, i) => (
            <Button key={`pg-${i}`} variant={i === pagina ? 'primary' : 'secondary'} onPress={irPagina(i)}>
              <Text size="caption">{orden === 'dur' ? seg(lista[i * PAG]) : lista[i * PAG]?.num ?? i + 1}</Text>
            </Button>
          ))}
          <Button key="pag-sig" onPress={irPagina(pagina + 1)}><Text size="caption">▶</Text></Button>
        </Box>
      )}
      {lista.length === 0 ? (
        <Box flexDirection="row" gap={1} alignItems="center" flexWrap="wrap">
          <Text dimColor size="body">{busca ? 'Ningún video coincide con la búsqueda.' : 'Ningún video cumple este filtro.'}</Text>
          {!busca && <Button key="ver-todos" variant="secondary" onPress={() => void elegirFiltro('todos')()}><Text size="caption">Ver todos</Text></Button>}
        </Box>
      ) : (
        <Text dimColor size="body">
          {orden === 'dur' ? `De ${seg(grupo[0])} a ${seg(grupo[grupo.length - 1])}` : `Videos ${grupo[0]?.num}–${grupo[grupo.length - 1]?.num}`} · {lista.length} {busca ? 'encontrados' : 'en este filtro'}
        </Text>
      )}

      {grupo.map(v => {
        const k = `p-${v.id}`
        const abierta = abiertoK === k
        const fase = vivo[v.id]?.fase
        const mini = miniEstado(v, vivo[v.id], copiados[v.id], cambios[v.id])
        const ultimo = cambios[v.id]
        const pedido = vivo[v.id]?.pedido
        const visto = vistos[v.id] === v.sha
        const etq = etiquetaVideo(v)
        const res = etiquetaResultado(v)
        const clave = `${v.id}@${v.sha}`
        const lintTexto = v.lint ? (v.lint.errores > 0 ? `Lint: ${v.lint.errores} errores` : 'Lint sin errores') : 'Lint: calculando…'
        const vista: Vista = abierta && (VISTAS as readonly string[]).includes(vistaGuardada) && (vistaGuardada !== 'entrega' || v.entrega) ? (vistaGuardada as Vista) : 'prompt'
        // El veredicto se ofrece cuando ya copiaste esta versión y aún no dijiste cómo salió; con el prompt abierto, siempre
        const pideVeredicto = abierta || (copiados[v.id] === v.sha && !v.resultado)
        return (
          <Box key={k} flexDirection="column" gap={0}>
            {Svg ? (
              <Svg
                key={`svg-${v.id}`}
                source={svgTarjeta(v, { mini, vivo: fase === 'pedido' || fase === 'editando', visto, ...(destello?.id === v.id ? { destello: destello.tono } : {}) }, tema)}
                alt={`Video ${v.num}, ${v.codigo || `V${v.num}`}, ${nombreCorto(v.titulo)}: ${etq.texto}, proceso ${v.progreso.pct}%, ${textoFidelidad(v.fidelidad)}, ${mini.texto}${res ? `, ${res.texto}` : ''}, ${lintTexto}${v.ediciones ? `, ${v.ediciones} sin re-auditar` : ''}, versión ${v.version}`}
              />
            ) : (
              <Box flexDirection="column" borderStyle="round" borderColor={abierta ? C.violeta : C.borde} paddingX={1}>
                <Text wrap="truncate-end">
                  <Text bold>{v.num}</Text><Text dimColor> · </Text><Text bold>{v.codigo || `V${v.num}`}</Text><Text>  {nombreCorto(v.titulo)}</Text>
                </Text>
                <Text>
                  {barra(v.progreso.pct)} {v.progreso.pct}% · <Text color={colorTexto(etq.tono)}>{etq.texto}</Text>
                  <Text color="cyan"> · {textoFidelidad(v.fidelidad)}</Text>
                </Text>
                <Text>
                  <Text color={colorTexto(mini.tono)}>{mini.icono} {mini.texto}</Text>
                  {res && <Text color={colorTexto(res.tono)}> · {res.texto}</Text>}
                  <Text color={v.lint && v.lint.errores > 0 ? 'red' : 'gray'}> · {lintTexto}</Text>
                  {v.ediciones > 0 && <Text color="yellow"> · {v.ediciones} sin re-auditar</Text>}
                  <Text dimColor> · v{v.version}</Text>
                </Text>
              </Box>
            )}
            {/* Bajo la tarjeta: abrir el prompt a la izquierda; a la derecha los tres botones (bajan de línea si el panel es estrecho) */}
            <Box flexDirection="row" justifyContent="space-between" alignItems="center" gap={1} flexWrap="wrap">
              <Button key={`tg-${k}`} plain onPress={alternarPrompt(v)}>
                <Text size="body">{abierta ? '▾ Ocultar prompt' : '▸ Ver prompt'}</Text>
              </Button>
              <Box flexDirection="row" gap={1} alignItems="center" flexShrink={0}>
                <Button key={`vs-${v.id}`} variant="secondary" onPress={() => void marcarVisto($, v)}><Text size="caption">{visto ? '✓ Visto' : 'Visto'}</Text></Button>
                <Button key={`rv-${v.id}`} variant="secondary" onPress={() => void abrirRevision($, v)}><Text size="caption">Revisión</Text></Button>
                <Button key={`cp-${v.id}`} variant="primary" onPress={(press: { surface?: string }) => void copiar($, v, press.surface)}><Text size="caption">Copiar</Text></Button>
              </Box>
            </Box>
            {/* Cómo salió el video generado: se guarda en el mismo registro que el panel Resultados */}
            {pideVeredicto && (
              <Box flexDirection="row" gap={1} alignItems="center" flexWrap="wrap">
                <Text dimColor size="caption">¿Cómo salió en Higgsfield?</Text>
                {(['bien', 'regular', 'mal'] as const).map(r => (
                  <Button key={`res-${r}-${v.id}`} variant={v.resultado === r && !v.resultado_corregido ? 'primary' : 'secondary'} onPress={() => void ponerVeredicto($, v, r)}>
                    <Text size="caption">{r === 'bien' ? 'Bien' : r === 'regular' ? 'Regular' : 'Mal'}</Text>
                  </Button>
                ))}
              </Box>
            )}
            {pedido && <Text dimColor size="body">Pedido: «{pedido}»</Text>}
            {abierta && (
              <Box flexDirection="column" borderStyle="round" borderColor={C.violeta} paddingX={1} gap={1}>
                <Text dimColor size="body">{v.titulo}</Text>
                {/* Pedir un cambio: el mensaje le llega a Claude con el video ya identificado */}
                <Input key={`pedir-${v.id}-${nPedidos}`} placeholder="Pídele a Claude un cambio en este video (Enter para enviar)" submitLabel="enviar" onSubmit={(valor: string) => void pedirCambio($, v, d.lote, valor)} />
                <Box flexDirection="row" gap={1} flexWrap="wrap" alignItems="center">
                  <Button key={`vista-prompt-${v.id}`} variant={vista === 'prompt' ? 'primary' : 'secondary'} onPress={() => void update($, vistaA, () => 'prompt')}><Text size="caption">Prompt</Text></Button>
                  <Button key={`vista-cambios-${v.id}`} variant={vista === 'cambios' ? 'primary' : 'secondary'} onPress={() => void verCambios($, v, copiados[v.id])}>
                    <Text size="caption">{esNuevo(v) ? '● Qué cambió' : 'Qué cambió'}</Text>
                  </Button>
                  {v.entrega && (
                    <Button key={`vista-entrega-${v.id}`} variant={vista === 'entrega' ? 'primary' : 'secondary'} onPress={() => void verEntrega($, v)}><Text size="caption">Entrega</Text></Button>
                  )}
                  {v.original && (
                    <Button key={`orig-${v.id}`} variant="secondary" onPress={() => void abrirOriginal($, v)}><Text size="caption">▶ Ver original</Text></Button>
                  )}
                </Box>
                {v.lint && v.lint.errores > 0 && (
                  <Box flexDirection="column" gap={0}>
                    <Text color="red" size="body">Lint: {v.lint.errores} errores · {v.lint.avisos} avisos</Text>
                    {v.lint.items.map((it, n) => <Text key={`li-${v.id}-${n}`} color="red" size="body">{it}</Text>)}
                  </Box>
                )}
                {!pedido && ultimo && ultimo.sha === v.sha && (
                  <Text dimColor size="body">Último cambio {hhmm(ultimo.at)}{ultimo.pedido ? ` · «${ultimo.pedido}»` : ''}</Text>
                )}
                {vista === 'cambios' ? dibujarCambios(v) : vista === 'entrega' ? dibujarEntrega(v) : (
                  <Code source={v.prompt || (textos[clave] ? memoria.get(clave) : '') || '(cargando el prompt…)'} language="text" />
                )}
                <Text dimColor size="body">{v.id} · v{v.version} · {v.sha} · sello: {v.estado}</Text>
              </Box>
            )}
          </Box>
        )
      })}
    </Box>
  )

  // ── Pestaña Pendientes: decisiones que esperan tu respuesta ──
  const dibujarPendientes = () => (
    <Box flexDirection="column" gap={1}>
      {pend.length === 0 && <Text color="green" size="body">✓ No hay decisiones pendientes.</Text>}
      {pend.length > 0 && (
        <Text dimColor size="body">{pendAbiertos.length} por decidir{pendResueltos.length ? ` · ${pendResueltos.length} ya decididas, falta aplicarlas` : ''}</Text>
      )}
      {[...pendAbiertos, ...pendResueltos].map(p => (
        <Box key={`pd-${p.id}`} flexDirection="column" borderStyle="round" borderColor={p.estado === 'abierto' ? C.ambar : C.verde} paddingX={1} gap={0}>
          <Text size="body">
            <Text bold>Video {p.num ?? p.video}</Text>
            {p.codigo ? <Text bold> · {p.codigo}</Text> : null}
            {p.titulo ? <Text dimColor>  {nombreCorto(p.titulo)}</Text> : null}
            {p.lote && p.lote !== d.lote ? <Text color="yellow"> · lote {p.lote}</Text> : null}
          </Text>
          <Text size="body">{p.pregunta}</Text>
          {p.estado === 'abierto' ? (
            <Box flexDirection="row" gap={1} flexWrap="wrap">
              {p.opciones.map(o => (
                <Button key={`po-${p.id}-${o.k}`} variant={o.k === p.recomendada ? 'primary' : 'secondary'} onPress={() => void resolverPendiente($, p, o.k)}>
                  <Text size="caption">{o.k} · {o.texto}{o.k === p.recomendada ? ' (recomendada)' : ''}</Text>
                </Button>
              ))}
              {p.original && (
                <Button key={`po-${p.id}-orig`} variant="secondary" onPress={() => void abrirOriginal($, { num: p.num ?? p.video, original: p.original })}>
                  <Text size="caption">▶ Ver video original</Text>
                </Button>
              )}
              <Button key={`po-${p.id}-otra`} variant="secondary" onPress={() => void $.prompt.submit({ text: `Pendiente ${p.id} (video ${p.num ?? p.video}, ${p.codigo ?? ''}): quiero decidir otra cosa, pregúntame.` })}>
                <Text size="caption">Otra…</Text>
              </Button>
            </Box>
          ) : (
            <Text color="green" size="body">✔ Elegiste: {p.respuesta} · falta que Claude lo aplique</Text>
          )}
        </Box>
      ))}
      {pendResueltos.length > 0 && (
        <Button key="aplicar-pend" variant="primary" onPress={() => void $.prompt.submit({ text: 'Aplica las decisiones que tomé en el panel (py tools/pendientes.py listar --sin-aplicar), márcalas como aplicadas y dime qué cambiaste.' })}>
          <Text size="body">Que Claude las aplique</Text>
        </Button>
      )}
    </Box>
  )

  // Con la app en claro el panel lleva un fondo gris perla: sobre blanco puro el vidrio transparente no se vería
  const fondoPanel = tema.vidrio?.fondo
  return (
    <Box key="panel" flexDirection="column" gap={1} {...(fondoPanel ? { backgroundColor: fondoPanel, padding: 1 } : {})}>
      {cabecera}
      <Box flexDirection="row" justifyContent="space-between" alignItems="center">
        <Box flexDirection="row" gap={1}>
          {idx > 0 && <Button key="lote-ant" onPress={() => void refrescar($, d.lotes[idx - 1])}><Text size="body">◀ Lote {d.lotes[idx - 1]}</Text></Button>}
          {idx < d.lotes.length - 1 && <Button key="lote-sig" onPress={() => void refrescar($, d.lotes[idx + 1])}><Text size="body">Lote {d.lotes[idx + 1]} ▶</Text></Button>}
        </Box>
        <Box flexDirection="row" gap={1} alignItems="center">
          <Text dimColor size="body">{hhmm(d.leido)}</Text>
          <Button key="refrescar" onPress={() => void refrescar($)}><Text size="body">⟳</Text></Button>
        </Box>
      </Box>
      {d.error && <Text color="red">No se pudo actualizar: {d.error}</Text>}
      {cola.detenida && (
        <Text color="red">La cola está detenida por un 429 ({cola.detenida.id}): no se lanza nada hasta que autorices reanudar.</Text>
      )}

      {/* Pestañas: la elegida va resaltada */}
      <Box flexDirection="row" gap={1} flexWrap="wrap">
        {TABS.map(t => (
          <Button key={`tab-${t.k}`} variant={pestana === t.k ? 'primary' : 'secondary'} onPress={irPestana(t.k)}>
            <Text size="body" bold>{t.t}</Text>
          </Button>
        ))}
      </Box>

      {pestana === 'resumen' ? dibujarResumen() : pestana === 'videos' ? dibujarVideos() : dibujarPendientes()}
    </Box>
  )
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const ran = await next(e)
    // Se busca el script también en carpetas superiores (la sesión puede abrirse en una subcarpeta del proyecto).
    const ruta = await rutaScript($)
    try {
      await $.fs.stat(ruta)
    } catch {
      return ran // no es el proyecto Seedance
    }
    try {
      const copiados = await storeMap<string>($, 'copiados')
      const cambios = await storeMap<Cambio>($, 'cambios')
      const vistosGuardados = await storeMap<string>($, 'vistos')
      if ((await $.store.get('orden')) === 'dur') await update($, ordenA, () => 'dur')
      const tintaGuardada = await $.store.get('tinta')
      if (tintaGuardada === 'oscuro' || tintaGuardada === 'claro') await update($, tintaA, () => tintaGuardada)
      await update($, vistosA, () => vistosGuardados)
      await update($, copiadosA, () => copiados)
      await update($, cambiosA, () => cambios)
    } catch (err) {
      await update($, errorA, () => `No se pudo leer lo guardado: ${String(err)}`)
    }
    await $.command.register({ name: 'seedance', description: 'Abre el panel del proyecto Seedance (cola, auditorías y prompts)' })
    await $.tool.register({
      name: TOOL,
      description:
        'Panel Seedance: llámala al EMPEZAR a atender un pedido del usuario de cambiar uno o varios prompts (antes de editar), ' +
        'para que el panel muestre «Pedido recibido» en ese video. ids: los id de prompts/ (p. ej. lote6-v7-r); pedido: el pedido en pocas palabras, en español.',
      inputSchema: {
        type: 'object',
        properties: {
          ids: { type: 'array', items: { type: 'string' } },
          pedido: { type: 'string' },
        },
        required: ['ids', 'pedido'],
      },
      isDeferred: false,
    })
    await refrescarYLint($)
    try {
      await $.ui.open({ id: PANE, title: TITLE })
    } catch {
      // sin superficie al arrancar (sesión sin panel): /seedance lo abre después
    }
    $.clock.every(30_000, () => {
      if (!refrescoEnCurso) void refrescarYLint($)
    })
    return ran
  })

  on('command.run', { command: 'seedance' }, async $ => {
    await refrescar($)
    await $.ui.open({ id: PANE, title: TITLE })
    return { text: 'Panel Seedance abierto.' }
  })

  on('tool.call', { tool: 'mcp__seedance-panel__marcar_edicion' }, async ($, e) => {
    const input = e.input as { ids?: unknown; pedido?: unknown }
    const ids = Array.isArray(input.ids) ? input.ids.map(String) : []
    const pedido = String(input.pedido ?? '').slice(0, 140)
    const now = Date.now()
    await update($, vivoA, m => {
      const n = { ...m }
      for (const id of ids) n[id] = { fase: 'pedido', pedido, at: now }
      return n
    })
    return { result: `Marcado en el panel: ${ids.join(', ')}` }
  }).catch(() => ({ result: 'El panel no pudo marcar el pedido (sigue con la edición).' }))

  on('tool.call', async ($, e, next) => {
    const ids = idsEditados(e.tool, e as { file_path?: unknown; command?: unknown })
    if (ids.length) await marcarEditando($, ids)
    const ran = await next(e)
    if (ids.length || (e.tool === 'Bash' && /ciclo\.py/.test(String((e as { command?: unknown }).command ?? '')))) {
      // sin esperar a la respuesta del `py` (no frena la herramienta) y como mucho cada 10 s (los subagentes disparan este hook sin parar)
      if (ids.length || Date.now() - ultimoRefresco > 10_000) void refrescarYLint($)
    }
    return ran
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const ran = await next(e)
    if (e.agentId === undefined) await cerrarTurno($)
    return ran
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    try {
      return await dibujar($, e)
    } catch (err) {
      const { Text } = $.ui.resolve(e)
      return <Text color="red">Error al dibujar el panel: {String(err)}</Text>
    }
  })
}
