<script setup>
defineProps({ name: { type: String, required: true } })

const marks = {
  dashboard: '▦', cube: '◇', warehouse: '⌂', clipboard: '▤', inbound: '↓',
  outbound: '↑', layers: '▱', truck: '⇢', return: '↶', search: '⌕', calendar: '▦',
  chevron: '›', down: '⌄', warning: '!', check: '✓', clock: '◷',
  logout: '↪', menu: '☰', close: '×', plus: '+', arrow: '→', activity: '↗',
}
</script>

<template>
  <span class="app-icon" :class="`icon-${name}`" aria-hidden="true">{{ marks[name] }}</span>
</template>

<style scoped>
.app-icon { width: 1.25em; height: 1.25em; flex: 0 0 1.25em; display: inline-grid; place-items: center; line-height: 1; font-family: 'Segoe UI Symbol', system-ui, sans-serif; font-size: 1.18em; font-weight: 600; }
.icon-search { font-size: 1.45em; }
</style>
