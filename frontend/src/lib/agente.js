// Funciones puras del cliente del agente: no dependen del DOM ni de Vue.

/**
 * Arma un FormData para POST /agente/mensaje.
 * No pone Content-Type a mano: el navegador agrega el boundary.
 */
export function buildMessageForm(text, threadId, file) {
  const fd = new FormData()
  fd.append('text', text)
  if (threadId) fd.append('thread_id', threadId)
  if (file) fd.append('video', file)
  return fd
}

const _LABELS = {
  confirmed: 'Confirmado',
  false_alarm: 'Falsa alarma',
  unclear: 'Dudoso',
}

/** Texto en español de una etiqueta de incidente. */
export function labelText(label) {
  return _LABELS[label] ?? label
}

/**
 * Texto legible de un tramo señalado: "4,0–10,0 s · puntuación 0,81".
 * Usa coma decimal (es-BO).
 */
export function segmentText({ start, end, max_score }) {
  const fmt = (n) => n.toLocaleString('es-BO', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${fmt(start)}–${fmt(end)} s · puntuación ${fmt(max_score)}`
}

/** Verifica si una respuesta del agente espera decisión del operador. */
export function isAwaitingDecision(reply) {
  return reply?.kind === 'approval_required'
}
