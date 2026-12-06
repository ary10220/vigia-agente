import { describe, expect, it } from 'vitest'
import { buildMessageForm, isAwaitingDecision, labelText, segmentText } from './agente.js'

describe('buildMessageForm', () => {
  it('incluye text y thread_id', () => {
    const fd = buildMessageForm('hola', 'abc123', null)
    expect(fd.get('text')).toBe('hola')
    expect(fd.get('thread_id')).toBe('abc123')
    expect(fd.get('video')).toBeNull()
  })

  it('omite thread_id si es vacio', () => {
    const fd = buildMessageForm('hola', '', null)
    expect(fd.has('thread_id')).toBe(false)
  })

  it('incluye video si se pasa', () => {
    const file = new File(['data'], 'clip.mp4', { type: 'video/mp4' })
    const fd = buildMessageForm('revisa', 'abc', file)
    expect(fd.get('video')).toBeTruthy()
  })
})

describe('labelText', () => {
  it('confirmed → Confirmado', () => {
    expect(labelText('confirmed')).toBe('Confirmado')
  })
  it('false_alarm → Falsa alarma', () => {
    expect(labelText('false_alarm')).toBe('Falsa alarma')
  })
  it('unclear → Dudoso', () => {
    expect(labelText('unclear')).toBe('Dudoso')
  })
  it('desconocido pasa como esta', () => {
    expect(labelText('otro')).toBe('otro')
  })
})

describe('segmentText', () => {
  it('formatea un tramo con coma decimal', () => {
    const text = segmentText({ start: 4.0, end: 10.0, max_score: 0.81 })
    expect(text).toContain('4')
    expect(text).toContain('10')
    expect(text).toContain('0,8')
    expect(text).toContain('s')
    expect(text).toContain('puntuación')
  })
})

describe('isAwaitingDecision', () => {
  it('true cuando kind=approval_required', () => {
    expect(isAwaitingDecision({ kind: 'approval_required' })).toBe(true)
  })
  it('false cuando kind=answer', () => {
    expect(isAwaitingDecision({ kind: 'answer' })).toBe(false)
  })
  it('false para null', () => {
    expect(isAwaitingDecision(null)).toBe(false)
  })
})
