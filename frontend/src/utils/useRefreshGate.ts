import { computed, ref } from 'vue'
import { cooldownSeconds, refreshDeadline } from './refresh'
import { useClock } from './useClock'

// Keep one gate per public route family. SMS quota is per client, not per number.
const state = {
  directory: { until: ref(0), inFlight: ref(false), limitedUntil: ref(0) },
  inbox: { until: ref(0), inFlight: ref(false), limitedUntil: ref(0) },
}
export function useRefreshGate(scope: keyof typeof state) {
  const { until, inFlight, limitedUntil } = state[scope]
  const now = useClock()
  function defer(delay: number, limited = false) {
    until.value = refreshDeadline(until.value, delay, Date.now())
    if (limited) limitedUntil.value = until.value
  }
  function begin(force = false) {
    const now = Date.now()
    if (inFlight.value || limitedUntil.value > now || (!force && now < until.value)) return false
    inFlight.value = true
    return true
  }
  return {
    until,
    inFlight,
    limited: computed(() => limitedUntil.value > now.value),
    seconds: computed(() => cooldownSeconds(until.value, Math.max(now.value, Date.now()))),
    begin,
    defer,
    end: () => { inFlight.value = false },
  }
}
