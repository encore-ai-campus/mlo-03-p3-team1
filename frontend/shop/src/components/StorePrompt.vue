<script setup>
import { computed } from 'vue'

const props = defineProps({ stores: Array, preferredId: String, confirmedId: String, busy: Boolean, shareUrl: String })
const emit = defineEmits(['confirm', 'locate', 'share'])
const candidate = computed(() => props.stores.find(store => store.i === (props.confirmedId || props.preferredId)))
</script>

<template>
  <section class="storePrompt" aria-labelledby="preferred-store-question">
    <div class="storePromptText">
      <small>MY STORE</small>
      <h2 id="preferred-store-question">{{ candidate ? `관심 매장은 ${candidate.name}입니다` : '현재 관심 매장이 맞나요?' }}</h2>
      <p>{{ candidate ? '방문할 매장이 맞는지 확인해 주세요.' : '현재 위치에서 가까운 매장을 찾아 지정할 수 있어요.' }}</p>
    </div>
    <div class="storeActions">
      <button v-if="candidate && !confirmedId" :disabled="busy" class="confirmStore" @click="emit('confirm', candidate.i)">이 매장 확인</button>
      <button :disabled="busy" @click="emit('locate')">{{ candidate ? '매장 변경' : '현재 위치로 찾기' }}</button>
      <button v-if="candidate && shareUrl" type="button" class="shareStore" @click="emit('share')">관심 매장 링크 복사</button>
    </div>
  </section>
</template>

<style scoped>
.storePrompt{display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:290px;max-width:440px;padding:13px 16px;background:#075c46;border:1px solid #064e3d;border-radius:15px;color:white;box-shadow:0 5px 14px #064e3d24}
.storePrompt small{font-size:10px;font-weight:800;letter-spacing:.12em;color:#a7e4ca}.storePrompt h2{font-size:15px;line-height:1.35;margin:3px 0 4px;letter-spacing:-.035em}.storePrompt p{margin:0;font-size:11px;color:#dcf2e7}.storeActions{display:flex;flex-direction:column;align-items:stretch;gap:5px;flex-shrink:0}.storeActions button{background:white;border:1px solid #d7eee3;border-radius:8px;padding:6px 9px;font:inherit;font-size:11px;font-weight:700;color:#075c46;cursor:pointer;white-space:nowrap}.storeActions .confirmStore{background:#b8f0d4;border-color:#b8f0d4}.storeActions .shareStore{background:transparent;border-color:#6ba88e;color:white}
.storeActions .shareStore:hover{background:#0a7256;color:white}
.storePrompt button:focus-visible{outline:3px solid #f4a65c;outline-offset:3px}
@media(max-width:1100px){.storePrompt{min-width:0;max-width:none;width:100%;order:4}}
@media(max-width:620px){.storePrompt{align-items:flex-start;padding:12px}.storeActions{align-items:flex-end}.storePrompt h2{font-size:14px}}
</style>
