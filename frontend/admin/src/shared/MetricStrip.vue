<script setup>
import { format } from './simulation'
defineProps({ items: { type: Array, required: true } })
</script>

<template>
  <dl class="metrics panel">
    <div v-for="[label, value, unit] in items" :key="label">
      <dt>{{ label }}</dt>
      <dd>{{ format(value) }} <small v-if="value != null">{{ unit }}</small></dd>
    </div>
  </dl>
</template>

<style scoped>
.metrics { display:grid; grid-template-columns:repeat(4,1fr); padding:16px 0; gap:12px 0 }
.metrics div { padding:0 8%; border-left:1px solid var(--line) }
.metrics div:first-child { border:none }
dd { margin:2px 0 0; font-size:25px; font-weight:700 }
small { font-size:13px; font-weight:500 }
@media(max-width:680px){ .metrics {grid-template-columns:1fr 1fr} }
</style>
