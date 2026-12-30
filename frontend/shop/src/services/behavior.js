// One collector for actions completed in several APIs and in the guest's browser.
// Bounded, best-effort delivery. The API acknowledges only after Kafka broker ack.
import { findBanner } from './banner_catalog.js'
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

export function createBehaviorTracker({ storage = globalThis.localStorage,
  sessionStorage = globalThis.sessionStorage, send = globalThis.fetch?.bind(globalThis),
  uuid = () => globalThis.crypto.randomUUID(), now = () => Date.now(),
  schedule = (fn, ms) => setTimeout(fn, ms), cancel = id => clearTimeout(id) } = {}) {
  function identity(store, key) {
    let value
    try { value = store?.getItem(key) } catch {}
    if (!uuidPattern.test(value || '')) {
      value = uuid()
      try { store?.setItem(key, value) } catch {}
    }
    return value
  }
  const anonymousId = identity(storage, 'omni:behavior:anonymous')
  const sessionId = identity(sessionStorage, 'omni:behavior:session')
  let attribution = null
  try {
    const saved = JSON.parse(sessionStorage?.getItem('omni:behavior:banner') || 'null')
    if (findBanner(saved?.id) && Number.isFinite(saved?.at)) attribution = saved
  } catch {}
  let queue = [], timer, sending = false, stopped = false
  let region = { region_id: null, region_source: 'unknown', region_is_generated: false }
  function setRegion(id, source = 'unknown') {
    region = [1, 2, 3, 4, 5, 6].includes(id) && ['confirmed_store', 'delivery_address'].includes(source)
      ? { region_id: id, region_source: source, region_is_generated: false }
      : { region_id: null, region_source: 'unknown', region_is_generated: false }
  }
  function banner() {
    return attribution && now() - attribution.at < 30 * 60 * 1000 && now() >= attribution.at ? attribution.id : null
  }
  function setBanner(id) {
    attribution = findBanner(id) ? { id, at: now() } : null
    try { sessionStorage?.setItem('omni:behavior:banner', JSON.stringify(attribution)) } catch {}
  }
  function plan() {
    if (!stopped && !timer && queue.length) timer = schedule(() => { timer = null; void flush() }, 700)
  }
  function track(eventType, details = {}) {
    if (stopped || !send || queue.length >= 100) return
    const activeBanner = findBanner(banner())
    queue.push({ attempts: 0, event: { ...region, ...details,
      ...(activeBanner ? { banner_id: activeBanner.id, banner_name: activeBanner.name } : {}),
      schema_version: 1, event_id: uuid(),
      event_time: new Date(now()).toISOString(), anonymous_id: anonymousId, session_id: sessionId,
      event_type: eventType, data_source: 'shop' } })
    plan()
  }
  async function flush() {
    if (sending || !queue.length || !send) return
    if (timer) { cancel(timer); timer = null }
    sending = true
    const batch = queue.splice(0, 20)
    try {
      const response = await send('/api/v1/user/auth/behavior', {
        method: 'POST', credentials: 'same-origin', keepalive: true,
        headers: { 'Content-Type': 'application/json', 'X-Omni-Request': '1' },
        body: JSON.stringify({ events: batch.map(entry => entry.event) }),
        signal: AbortSignal.timeout(12000),
      })
      if (!response.ok) {
        if (response.status >= 500 || response.status === 429) throw Error('Collection unavailable')
        return // Invalid batches are not endlessly retried.
      }
      const result = await response.json()
      const accepted = new Set(result.data?.accepted_event_ids || [])
      for (const entry of batch) if (!accepted.has(entry.event.event_id) && entry.attempts++ < 2) queue.push(entry)
    } catch {
      for (const entry of batch) if (entry.attempts++ < 2) queue.push(entry)
    } finally {
      sending = false
      plan()
    }
  }
  function stop() { stopped = true; if (timer) cancel(timer); timer = null; void flush() }
  return { track, flush, stop, setBanner, banner, setRegion }
}

let tracker
export function behaviorTracker() {
  try { return tracker ??= createBehaviorTracker() } catch { return null }
}
