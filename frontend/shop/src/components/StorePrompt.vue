<script setup>
import { computed, ref } from 'vue'

const props = defineProps({ stores: Array, preferredId: String, confirmedId: String, busy: Boolean })
const emit = defineEmits(['confirm', 'locate'])
const dialog = ref()
const region = ref(''), city = ref(''), selected = ref('')
const candidate = computed(() => props.stores.find(store => store.i === (props.confirmedId || props.preferredId)))
const regions = computed(() => [...new Set(props.stores.map(store => store.region))])
const cities = computed(() => [...new Set(props.stores.filter(store => store.region === region.value).map(store => store.city).filter(Boolean))])
const choices = computed(() => props.stores.filter(store => store.region === region.value && (!city.value || store.city === city.value)))
function open() {
  region.value = candidate.value?.region || ''
  city.value = candidate.value?.city || ''
  selected.value = candidate.value?.i || ''
  dialog.value.showModal()
}
function confirm() {
  if (!props.stores.some(store => store.i === selected.value)) return
  emit('confirm', selected.value)
  dialog.value.close()
}
</script>

<template>
  <section class="storePrompt" aria-labelledby="preferred-store-question">
    <div><small>MY STORE</small><h2 id="preferred-store-question">현재 관심 매장이 맞나요?</h2>
      <p v-if="candidate"><strong>{{ candidate.name }}</strong> <span>{{ confirmedId ? '직접 확인한 관심 매장' : '저장된 매장 · 확인이 필요해요' }}</span></p>
      <p v-else>가까운 매장을 선택하고 방문 전 재고를 확인하세요.</p>
    </div>
    <div class="storeActions">
      <button v-if="candidate && !confirmedId" :disabled="busy" class="confirmStore" @click="emit('confirm', candidate.i)">이 매장 확인</button>
      <button :disabled="busy || !stores.length" @click="open">{{ candidate ? '매장 변경' : '관심 매장 선택' }}</button>
      <button class="locateStore" @click="emit('locate')">현재 위치로 가까운 매장 찾기 ↗</button>
    </div>
  </section>
  <dialog ref="dialog" class="storePicker" aria-labelledby="store-picker-title">
    <form @submit.prevent="confirm">
      <h3 id="store-picker-title">관심 매장 선택</h3>
      <p>직접 고른 매장만 관심 매장으로 기록합니다.</p>
      <label>지역<select v-model="region" @change="city='';selected=''" required>
        <option value="">지역을 선택해 주세요</option><option v-for="value in regions" :key="value">{{ value }}</option>
      </select></label>
      <label v-if="cities.length">시<select v-model="city" @change="selected=''">
        <option value="">전체 시</option><option v-for="value in cities" :key="value">{{ value }}</option>
      </select></label>
      <label>매장<select v-model="selected" required>
        <option value="">매장을 선택해 주세요</option><option v-for="store in choices" :value="store.i" :key="store.i">{{ store.name }}</option>
      </select></label>
      <div class="pickerActions"><button type="button" @click="dialog.close()">취소</button><button class="confirmStore" :disabled="!selected || busy">이 매장으로 확인</button></div>
    </form>
  </dialog>
</template>

<style scoped>
.storePrompt{display:flex;align-items:center;justify-content:space-between;gap:24px;margin-top:22px;padding:22px 26px;background:#edf7f1;border:1px solid #a8d4bb;border-radius:18px;color:#164936}
.storePrompt small{font-size:11px;font-weight:800;letter-spacing:.12em;color:#46785b}.storePrompt h2{font-size:23px;margin:5px 0 9px;letter-spacing:-.04em}.storePrompt p{margin:0;font-size:14px}.storePrompt strong{font-size:16px}.storePrompt p span{display:block;font-size:12px;color:#5c7366;margin-top:4px}
.storeActions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px}.storeActions button,.pickerActions button{background:white;border:1px solid #96b9a5;border-radius:9px;padding:10px 14px;font:inherit;font-size:13px;font-weight:650;color:#164936;cursor:pointer}.storeActions .confirmStore,.pickerActions .confirmStore{background:#146946;color:white;border-color:#146946}.storeActions .locateStore{flex-basis:100%;background:transparent;border:0;text-align:right;padding:4px 0;color:#416b54;font-size:12px}
.storePicker{width:min(430px,calc(100% - 32px));border:1px solid #c4d8cb;border-radius:20px;padding:26px;color:#163e2b}.storePicker::backdrop{background:#10271e66}.storePicker h3{font-size:23px;margin:0 0 10px}.storePicker p{font-size:13px;color:#5c7366}.storePicker label{display:grid;gap:6px;margin:14px 0;font-size:13px}.storePicker select{width:100%;padding:12px;border:1px solid #bccfc2;border-radius:8px;background:white;font:inherit}.pickerActions{display:flex;justify-content:flex-end;gap:8px;margin-top:22px}.storePrompt button:focus-visible,.storePicker button:focus-visible{outline:3px solid #2a8e68;outline-offset:3px}
@media(max-width:620px){.storePrompt{align-items:flex-start;flex-direction:column;gap:16px;padding:20px}.storeActions{width:100%;justify-content:flex-start}.storeActions .locateStore{text-align:left}.storePrompt h2{font-size:21px}}
</style>
