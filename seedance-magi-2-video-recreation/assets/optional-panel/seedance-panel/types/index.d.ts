export type Progreso = { iter: number; max: number; pct: number; etapa: string }

/** Fidelidad al video según la tabla AFIRMACIONES del último informe del auditor (null sin informe). */
export type Fidelidad = {
  pct: number | null
  auditada: boolean
  iter: number
  evaluadas: number
  respaldadas: number
  contradichas: number
  insuficientes: number
  no_verificables: number
  no_auditadas: number
  corregidas: number
}

export type Video = {
  id: string
  lote: number
  num: number
  codigo?: string
  titulo: string
  estado: 'APROBADO' | 'APROBADO*' | 'NO APROBADO' | 'SIN AUDITAR'
  sello: string
  ediciones: number
  cola: string
  progreso: Progreso
  fidelidad: Fidelidad | null
  sha: string
  version: number
  mtime: number
  prompt: string
  /** Resultado del lint para este texto exacto (null = aún sin calcular). */
  lint: { sha: string; errores: number; avisos: number; items: string[] } | null
  /** Hay un resumen de entrega escrito (evidencia/<id>/entrega.md). */
  entrega?: boolean
  /** Ruta del video original si el archivo sigue en su sitio; vacío si no. */
  original?: string
  /** Cómo salió el video generado en Higgsfield (registro del panel Resultados); vacío si aún no se marcó. */
  resultado?: 'bien' | 'regular' | 'mal' | ''
  /** El prompt ya se corrigió después de ese veredicto: falta regenerar el video. */
  resultado_corregido?: boolean
  /** Segundos del video que se genera (lo que declara el prompt). */
  dur?: number
}

/** Decisión que espera el usuario (pendientes.json; tools/pendientes.py). */
export type Pendiente = {
  id: string
  video: string
  pregunta: string
  opciones: { k: string; texto: string }[]
  recomendada: string
  estado: 'abierto' | 'resuelto'
  respuesta: string
  aplicado: boolean
  /** Datos del video para identificarlo (los rellena panel_estado.py). */
  lote?: number
  num?: number
  codigo?: string
  titulo?: string
  /** Ruta del video original si el archivo sigue en disco (meta.json → source); vacío si no. */
  original?: string
}

export type Datos = {
  lote: number
  lotes: number[]
  max_iter: number
  cola: {
    activos: string[]
    listos: string[]
    entregados: string[]
    fallidos: Record<string, string>
    detenida: { id: string; fecha: string } | null
  }
  videos: Video[]
  pendientes?: Pendiente[]
  consumo?: { llamadas: number; salida: number; nueva: number; cache: number } | null
  /** Tema de la app Claude (o el de Windows si la app sigue al sistema): el vidrio elige la letra con esto en automático. */
  tema_app?: 'oscuro' | 'claro'
  leido: number
  error?: string
}

/** Lo que pasa ahora con un prompt durante el turno en curso. */
export type Vivo = { fase: 'pedido' | 'editando' | 'sin-cambios'; pedido: string; at: number }

/** La tarjeta que destella porque acabas de pulsar algo de ese video. */
export type Destello = { id: string; tono: 'ok' | 'vivo' | 'nuevo' | 'error' | 'neutro'; at: number }

/** El último cambio terminado de un prompt (se guarda entre sesiones). */
export type Cambio = { at: number; pedido: string; sha: string }

declare module 'claude-code' {
  interface PluginState {
    'seedance-panel': {
      datos: Datos | null
      abiertos: Record<string, boolean>
      /** Pestaña a la vista del panel: 'resumen' | 'videos' | 'pendientes'. */
      pestana: string
      /** Texto del buscador de la pestaña Videos. */
      busqueda: string
      /** Qué se ve dentro del prompt abierto: 'prompt' | 'cambios' | 'entrega'. */
      vista: string
      /** Para qué tema de la app se dibuja el vidrio: 'auto' | 'oscuro' | 'claro'. */
      tinta: string
      /** Orden de la lista de videos: 'num' (por número) o 'dur' (los más largos primero). */
      orden: string
      /** Última tarjeta sobre la que se pulsó algo (destella una vez). */
      destello: Destello | null
      vivo: Record<string, Vivo>
      copiados: Record<string, string>
      cambios: Record<string, Cambio>
      /** Marca de qué textos de prompt ya están en memoria (el texto vive en memoria, no aquí). */
      'textos-v2': Record<string, number>
      /** Página del bloque de estado (0 = primera). */
      pagina: number
      /** Filtro activo de la lista de videos. */
      filtro: string
      /** Videos que el usuario marcó como vistos (id → sha del texto visto). */
      vistos: Record<string, string>
      /** Último error al leer el estado del proyecto (null si la última lectura salió bien). */
      error: string | null
    }
  }
}
