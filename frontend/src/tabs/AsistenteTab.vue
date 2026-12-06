<script setup>
import { onMounted, ref } from 'vue'
import DraftCard from '../components/DraftCard.vue'
import { useAgente } from '../composables/useAgente.js'
import { isAwaitingDecision, labelText, segmentText } from '../lib/agente.js'

const agent = useAgente()

const messages = ref([])
const inputText = ref('')
const videoFile = ref(null)
const sending = ref(false)
const error = ref('')
const paused = ref(false)
const pendingDraft = ref(null)
const agentHealth = ref(null)
const incidents = ref(null)

// Estado del agente al montar
onMounted(async () => {
  // Salud del agente
  try { agentHealth.value = await agent.health() } catch { agentHealth.value = null }

  // Recuperar pausa pendiente si hay thread guardado
  try {
    const p = await agent.pending()
    if (p.paused && p.draft) {
      paused.value = true
      pendingDraft.value = p.draft
      messages.value.push({
        role: 'agent', kind: 'approval_required',
        text: p.draft.summary + '\n\n¿Lo registro? Puedes aprobarlo, corregirlo o rechazarlo.',
        draft: p.draft,
      })
    }
  } catch { /* sin hilo guardado */ }

  // Incidentes de la semana
  try { incidents.value = await agent.incidents('week') } catch { incidents.value = null }
})

function onFileChange(e) {
  videoFile.value = e.target.files?.[0] || null
}

async function send() {
  const text = inputText.value.trim()
  if (!text) return
  error.value = ''
  sending.value = true

  messages.value.push({ role: 'user', text, fileName: videoFile.value?.name })
  inputText.value = ''
  const file = videoFile.value
  videoFile.value = null

  try {
    const reply = await agent.sendMessage(text, file)
    const msg = { role: 'agent', kind: reply.kind, text: reply.message, run_id: reply.run_id }

    if (reply.analysis) msg.analysis = reply.analysis
    if (reply.incidents) msg.incidents = reply.incidents
    if (reply.model_info) msg.model_info = reply.model_info
    if (reply.error_code) msg.error_code = reply.error_code
    if (reply.incident_id) msg.incident_id = reply.incident_id

    if (isAwaitingDecision(reply)) {
      msg.draft = reply.draft
      paused.value = true
      pendingDraft.value = reply.draft
    }

    messages.value.push(msg)
  } catch (e) {
    error.value = e.message
    messages.value.push({ role: 'agent', kind: 'error', text: e.message })
  } finally {
    sending.value = false
  }
}

async function handleDecision(decision) {
  error.value = ''
  sending.value = true
  try {
    const reply = await agent.decide(decision)
    paused.value = false
    pendingDraft.value = null
    messages.value.push({
      role: 'agent', kind: reply.kind, text: reply.message,
      run_id: reply.run_id, incident_id: reply.incident_id,
    })
  } catch (e) {
    error.value = e.message
  } finally {
    sending.value = false
  }
}

function startNew() {
  agent.newThread()
  messages.value = []
  paused.value = false
  pendingDraft.value = null
  error.value = ''
}

function verdictBadge(analysis) {
  if (!analysis) return null
  return analysis.verdict === 'suspicious' ? 'suspicious' : 'normal'
}
</script>

<template>
  <section class="tab-content">
    <div class="section-heading">
      <div><p class="eyebrow">Vigía Asistente</p><h2>Chat con el agente</h2></div>
      <div class="agent-status">
        <span v-if="agentHealth" class="badge" :class="agentHealth.vigia_api?.reachable ? 'normal' : 'suspicious'">
          API: {{ agentHealth.vigia_api?.reachable ? 'conectada' : 'sin conexión' }}
        </span>
        <span v-if="agentHealth" class="badge" :class="agentHealth.llm_configured ? 'normal' : 'suspicious'">
          LLM: {{ agentHealth.llm_configured ? agentHealth.llm_model : 'no configurado' }}
        </span>
        <span v-if="!agentHealth" class="badge suspicious">Agente: sin conexión</span>
      </div>
    </div>

    <!-- Mensajes -->
    <div class="chat-messages">
      <div v-for="(msg, i) in messages" :key="i"
           class="chat-msg" :class="msg.role">
        <div class="chat-bubble">
          <!-- Insignia del veredicto -->
          <span v-if="msg.analysis" class="badge" :class="verdictBadge(msg.analysis)">
            {{ msg.analysis.verdict === 'suspicious' ? 'Revisar' : 'Sin alerta' }}
          </span>

          <!-- Tramos señalados -->
          <div v-if="msg.analysis?.flagged_segments?.length" class="chat-segments">
            <small v-for="(seg, j) in msg.analysis.flagged_segments" :key="j" class="muted">
              {{ segmentText(seg) }}
            </small>
          </div>

          <p v-if="msg.fileName" class="muted chat-filename">📎 {{ msg.fileName }}</p>
          <p class="chat-text" v-html="formatMessage(msg.text)" />

          <!-- Error -->
          <p v-if="msg.kind === 'error'" class="chat-error-hint muted">
            Puedes intentar de nuevo o escribir «intenta de nuevo».
          </p>

          <!-- Tarjeta de aprobación -->
          <DraftCard
            v-if="msg.draft && paused && i === messages.length - 1"
            :draft="msg.draft"
            @decide="handleDecision"
          />

          <!-- Registro -->
          <small v-if="msg.run_id" class="muted chat-run-id">registro {{ msg.run_id }}</small>
          <small v-if="msg.incident_id" class="muted"> · incidente #{{ msg.incident_id }}</small>
        </div>
      </div>
      <div v-if="sending" class="chat-msg agent">
        <div class="chat-bubble"><span class="spinner" /> Pensando…</div>
      </div>
    </div>

    <!-- Aviso de pausa -->
    <p v-if="paused && !sending" class="chat-pause-hint muted">
      Decide sobre el reporte para seguir.
    </p>

    <!-- Barra de entrada -->
    <div class="chat-input-bar">
      <input
        v-model="inputText"
        type="text"
        maxlength="1000"
        placeholder="Escribe un mensaje…"
        :disabled="paused || sending"
        @keydown.enter.prevent="send"
      />
      <label class="chat-attach" :class="{ disabled: paused || sending }">
        📎
        <input type="file" accept=".mp4,.avi,.mov" hidden
               :disabled="paused || sending" @change="onFileChange" />
      </label>
      <span v-if="videoFile" class="muted chat-file-name">{{ videoFile.name }}</span>
      <button type="button" class="button" :disabled="paused || sending || !inputText.trim()" @click="send">
        Enviar
      </button>
      <button type="button" class="button chat-new-btn" @click="startNew">Nueva conversación</button>
    </div>

    <!-- Incidentes de la semana (recortable) -->
    <details v-if="incidents && incidents.total > 0" class="chat-incidents">
      <summary class="muted">Incidentes de la semana: {{ incidents.total }}</summary>
      <div class="chat-incidents-grid">
        <div v-for="inc in incidents.latest" :key="inc.id" class="card">
          <strong>#{{ inc.id }}</strong>
          <span class="badge" :class="inc.label === 'confirmed' ? 'suspicious' : 'normal'">{{ labelText(inc.label) }}</span>
          <span class="muted">{{ inc.mode }} · {{ inc.camera || '(sin cámara)' }}</span>
        </div>
      </div>
    </details>
  </section>
</template>

<script>
export default {
  methods: {
    formatMessage(text) {
      if (!text) return ''
      return text
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>')
    },
  },
}
</script>

<style scoped>
.agent-status { display: flex; gap: 8px; flex-wrap: wrap; }
.chat-messages { min-height: 200px; max-height: 60vh; overflow-y: auto; padding: 12px 0; display: flex; flex-direction: column; gap: 10px; }
.chat-msg { display: flex; }
.chat-msg.user { justify-content: flex-end; }
.chat-msg.agent { justify-content: flex-start; }
.chat-bubble { max-width: 80%; padding: 10px 14px; border-radius: 10px; font-size: 14px; line-height: 1.5; }
.chat-msg.user .chat-bubble { background: #d7e7c5; }
.chat-msg.agent .chat-bubble { background: var(--surface); border: 1px solid var(--border); }
.chat-text { margin: 4px 0; }
.chat-filename { font-size: 12px; margin: 2px 0; }
.chat-segments { display: flex; flex-direction: column; gap: 2px; margin: 6px 0; }
.chat-error-hint { font-size: 12px; font-style: italic; }
.chat-run-id { font-size: 11px; }
.chat-pause-hint { text-align: center; font-style: italic; padding: 8px; }
.chat-input-bar { display: flex; align-items: center; gap: 8px; padding: 10px 0; flex-wrap: wrap; }
.chat-input-bar input[type="text"] { flex: 1; min-width: 200px; padding: 8px 12px; border: 1px solid var(--border); border-radius: 8px; font: inherit; }
.chat-attach { cursor: pointer; font-size: 18px; }
.chat-attach.disabled { opacity: 0.4; pointer-events: none; }
.chat-file-name { font-size: 12px; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chat-new-btn { background: transparent; border-color: var(--muted); color: var(--muted); font-size: 13px; }
.chat-incidents { margin-top: 20px; }
.chat-incidents summary { cursor: pointer; font-weight: 600; }
.chat-incidents-grid { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.chat-incidents-grid .card { padding: 10px; display: flex; align-items: center; gap: 8px; font-size: 13px; }

.badge { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 12px; font-weight: 600; }
.badge.suspicious { background: #fce4e4; color: #a33; }
.badge.normal { background: #e4f5e4; color: #2a7a2a; }
</style>
