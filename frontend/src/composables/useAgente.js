// Composable para comunicarse con el servicio del agente (:8001).
// Sigue el mismo patron de errores que useApi.js.

import { AGENT_URL } from '../config.js'
import { buildMessageForm } from '../lib/agente.js'

const THREAD_KEY = 'vigia_agent_thread_id'

async function request(path, options) {
  let response
  try {
    response = await fetch(`${AGENT_URL}${path}`, options)
  } catch {
    throw new Error('No se pudo conectar con el asistente. Verifica que el servicio esté encendido en el puerto 8001.')
  }
  if (!response.ok) {
    let detail
    try {
      detail = (await response.json()).detail
    } catch {
      detail = null
    }
    const err = new Error(typeof detail === 'string' ? detail : `El asistente respondió ${response.status}.`)
    err.status = response.status
    throw err
  }
  return response.json()
}

export function useAgente() {
  function getThreadId() {
    try { return sessionStorage.getItem(THREAD_KEY) || '' } catch { return '' }
  }

  function setThreadId(id) {
    try { sessionStorage.setItem(THREAD_KEY, id) } catch { /* storage no disponible */ }
  }

  function newThread() {
    try { sessionStorage.removeItem(THREAD_KEY) } catch { /* ok */ }
  }

  async function sendMessage(text, file) {
    const threadId = getThreadId()
    const fd = buildMessageForm(text, threadId, file)
    const reply = await request('/agente/mensaje', { method: 'POST', body: fd })
    if (reply.thread_id) setThreadId(reply.thread_id)
    return reply
  }

  async function decide(decision) {
    const threadId = getThreadId()
    const body = { thread_id: threadId, ...decision }
    const reply = await request('/agente/decision', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    return reply
  }

  function incidents(period = 'week') {
    return request(`/agente/incidentes?period=${encodeURIComponent(period)}`)
  }

  function pending() {
    const threadId = getThreadId()
    if (!threadId) return Promise.resolve({ paused: false, draft: null })
    return request(`/agente/pendiente?thread_id=${encodeURIComponent(threadId)}`)
  }

  function health() {
    return request('/agente/salud')
  }

  return { sendMessage, decide, incidents, pending, health, getThreadId, newThread }
}
