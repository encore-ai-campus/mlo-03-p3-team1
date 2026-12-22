<script setup>
import { provinces, view } from './korea_shape'

defineProps({
  label: { type: String, required: true },
  fill: { type: String, default: '#dbe6f7' },
  stroke: { type: String, default: '#9fb6dc' },
})
</script>

<template>
  <svg class="korea" :viewBox="`0 0 ${view.width} ${view.height}`" role="img" :aria-label="label">
    <path v-for="p in provinces" :key="p.d.length + p.region" :d="p.d" :fill="fill" :stroke="stroke"
      stroke-width="0.8" stroke-linejoin="round" fill-rule="evenodd"/>
    <slot :view="view"/>
  </svg>
</template>
