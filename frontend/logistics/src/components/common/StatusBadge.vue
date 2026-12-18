<script setup>
import { statusLabels } from '../../stores/logistics.js'

defineProps({ status: String, label: String })
</script>

<template>
  <span class="status-badge" :data-status="status"><span></span>{{ label ?? statusLabels[status] ?? status }}</span>
</template>
