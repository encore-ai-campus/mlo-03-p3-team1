<script setup>
defineProps({ site: { type: Object, required: true } })
</script>

<template>
  <section class="store-preview" aria-labelledby="store-preview-title">
    <div class="preview-header">
      <h3 id="store-preview-title">{{ site.name }} 3D 매장</h3>
      <RouterLink :to="{ name: 'store-simulations', query: { facility: site.id } }">시뮬레이션 설정</RouterLink>
    </div>
    <iframe :src="'/assets/offline_store.html?warehouse_id=' + encodeURIComponent(site.id)"
      :title="site.name + ' 3D 매장'" loading="lazy" allowfullscreen></iframe>
  </section>
</template>

<style scoped>
.store-preview { margin-top: 24px; }
.preview-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
h3 { margin: 0; font-size: 18px; }
iframe { display: block; width: 100%; height: clamp(380px, 62dvh, 640px); border: 1px solid #d8e2d5; border-radius: 14px; background: #edf1eb; }
</style>
