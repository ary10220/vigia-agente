<script setup>
import { ref } from 'vue'
import { labelText, segmentText } from '../lib/agente.js'

const props = defineProps({
  draft: { type: Object, required: true },
})

const emit = defineEmits(['decide'])

const label = ref('confirmed')
const note = ref('')
const notifySupervisor = ref(false)
const editedSummary = ref(props.draft.summary || '')
const loading = ref(false)

function approve() {
  loading.value = true
  emit('decide', {
    decision: 'approve',
    notify: notifySupervisor.value,
  })
}

function correct() {
  loading.value = true
  emit('decide', {
    decision: 'correct',
    label: label.value,
    note: note.value || undefined,
    summary: editedSummary.value !== props.draft.summary ? editedSummary.value : undefined,
    notify: notifySupervisor.value,
  })
}

function reject() {
  loading.value = true
  emit('decide', { decision: 'reject' })
}
</script>

<template>
  <div class="card draft-card">
    <p class="eyebrow">Borrador de incidente</p>

    <div class="draft-meta">
      <span v-if="draft.camera"><strong>Cámara:</strong> {{ draft.camera }}</span>
      <span><strong>Modo:</strong> {{ draft.mode_label }}
        <em v-if="draft.mode === 'exterior'" class="muted"> (evaluación no concluyente)</em>
      </span>
      <span><strong>Duración:</strong> {{ draft.duration_s.toFixed(1) }} s</span>
    </div>

    <div v-if="draft.flagged_segments?.length" class="draft-segments">
      <p class="muted"><strong>Tramos señalados para revisión:</strong></p>
      <ul>
        <li v-for="(seg, i) in draft.flagged_segments" :key="i">
          {{ segmentText(seg) }}
        </li>
      </ul>
    </div>

    <p v-if="draft.model_reason" class="muted"><strong>Motivo del modelo:</strong> {{ draft.model_reason }}</p>

    <label class="draft-summary-label">
      <strong>Resumen (editable):</strong>
      <textarea v-model="editedSummary" rows="3" maxlength="1000" :disabled="loading" />
    </label>

    <fieldset class="draft-label-picker" :disabled="loading">
      <legend>Etiqueta (para corregir):</legend>
      <label v-for="val in ['confirmed', 'false_alarm', 'unclear']" :key="val">
        <input type="radio" v-model="label" :value="val" /> {{ labelText(val) }}
      </label>
    </fieldset>

    <label class="draft-note-label">
      <strong>Nota (opcional):</strong>
      <input v-model="note" type="text" maxlength="500" placeholder="Observaciones adicionales..." :disabled="loading" />
    </label>

    <label class="draft-notify">
      <input type="checkbox" v-model="notifySupervisor" :disabled="loading" />
      Avisar al encargado
    </label>

    <div class="draft-actions">
      <button type="button" class="button draft-btn-approve" @click="approve" :disabled="loading">Aprobar</button>
      <button type="button" class="button draft-btn-correct" @click="correct" :disabled="loading">Corregir</button>
      <button type="button" class="button draft-btn-reject" @click="reject" :disabled="loading">Rechazar</button>
    </div>
  </div>
</template>

<style scoped>
.draft-card { border-left: 4px solid #e67e22; padding: 20px; }
.draft-meta { display: flex; flex-wrap: wrap; gap: 16px; margin: 10px 0; font-size: 14px; }
.draft-segments ul { margin: 4px 0 12px 20px; font-size: 14px; }
.draft-summary-label { display: block; margin: 10px 0; }
.draft-summary-label textarea { width: 100%; font: inherit; padding: 8px; border: 1px solid var(--border); border-radius: 6px; resize: vertical; }
.draft-label-picker { border: 1px solid var(--border); border-radius: 8px; padding: 10px; margin: 10px 0; }
.draft-label-picker legend { font-weight: 600; padding: 0 6px; }
.draft-label-picker label { margin-right: 16px; cursor: pointer; }
.draft-note-label { display: block; margin: 10px 0; }
.draft-note-label input { width: 100%; font: inherit; padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; }
.draft-notify { display: flex; align-items: center; gap: 6px; margin: 8px 0; cursor: pointer; }
.draft-actions { display: flex; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
.draft-btn-approve { background: var(--accent); color: #fff; }
.draft-btn-correct { background: #e67e22; color: #fff; }
.draft-btn-reject { background: transparent; border-color: var(--muted); color: var(--muted); }
</style>
