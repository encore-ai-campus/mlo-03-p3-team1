<script setup>
import { computed, ref } from 'vue'
import { adminToken } from '../shared/admin_api'
import { accessError, authorize, options, registerProduct, republish } from './product_api'
import { disclosureFields, emptyDisclosure } from './disclosure_fields'

function emptyForm() {
  return {
    source_goods_no: '', product_name: '', brand_name: '', category_id: '',
    image_url: '', flags: '', list_price: '', sale_price: '', warehouse_id: '', quantity: 0,
    disclosure: emptyDisclosure(),
  }
}

const form = ref(emptyForm())
const busy = ref(false)
const error = ref('')
const result = ref(null)
const invalidPrice = computed(() => form.value.list_price !== '' && form.value.sale_price > form.value.list_price)

async function login() {
  busy.value = true
  try { await authorize() } finally { busy.value = false }
}

async function submit() {
  if (busy.value || invalidPrice.value || result.value?.published) return
  busy.value = true
  error.value = ''
  try {
    result.value = result.value ? await republish(result.value.product_id) : await registerProduct(form.value)
  } catch (e) {
    if (e.status === 401) options.value = null
    error.value = e.status === 422 ? '입력한 값과 이미지 주소, 상품정보제공고시를 확인해 주세요.'
      : e.status ? e.message : '서버 응답을 확인하지 못했습니다. 상품 코드를 유지한 채 다시 시도해 주세요.'
  } finally {
    busy.value = false
  }
}

function reset() {
  form.value = emptyForm()
  result.value = null
  error.value = ''
}
</script>

<template>
  <section class="registration">
    <h1>상품 등록</h1>
    <form v-if="!options" class="panel pad access" @submit.prevent="login">
      <h2>관리자 인증</h2>
      <p>관리자 토큰을 입력하면 상품 정보와 초기 재고를 등록할 수 있습니다.</p>
      <div class="credentials">
        <input v-model="adminToken" type="password" aria-label="관리자 토큰" autocomplete="off"
               placeholder="관리자 토큰" required maxlength="256" :disabled="busy">
        <button class="action" :disabled="busy || !adminToken">{{ busy ? '확인 중…' : '확인' }}</button>
      </div>
      <p v-if="accessError" role="alert">{{ accessError }}</p>
    </form>
    <form v-else class="split" @submit.prevent="submit">
      <fieldset class="panel pad fields" :disabled="busy || !!result">
        <h2 class="wide">상품 정보</h2>
        <label>상품 코드<input v-model.trim="form.source_goods_no" required maxlength="30" placeholder="고유 코드 입력"></label>
        <label>브랜드<input v-model.trim="form.brand_name" required maxlength="100"></label>
        <label class="wide">상품명<input v-model.trim="form.product_name" required maxlength="300"></label>
        <label class="wide">카테고리
          <select v-model="form.category_id" required>
            <option disabled value="">카테고리 선택</option>
            <option v-for="c in options.categories" :key="c.category_id" :value="c.category_id">
              {{ c.parent_name }} › {{ c.name }}
            </option>
          </select>
        </label>
        <label>정상가 (원)<input v-model="form.list_price" type="number" required min="1" max="4294967295"></label>
        <label>판매가 (원)<input v-model="form.sale_price" type="number" required min="1" max="4294967295"></label>
        <p v-if="invalidPrice" class="wide" role="alert">판매가는 정상가 이하여야 합니다.</p>
        <label class="wide">이미지 주소 (선택)
          <input v-model.trim="form.image_url" type="url" maxlength="500" pattern="https?://.+" placeholder="https://">
        </label>
        <label class="wide">상품 태그 (선택)
          <input v-model.trim="form.flags" maxlength="200" placeholder="쉼표로 구분해 입력하세요. 예) 세일,증정">
        </label>
        <h2 class="wide">상품정보제공고시</h2>
        <small class="wide">13개 항목을 모두 입력해 주세요. 해당하지 않는 항목은 ‘해당 없음’으로 입력합니다.</small>
        <label v-for="f in disclosureFields" :key="f.key" :class="{ wide: f.long }">{{ f.label }}
          <textarea v-if="f.long" v-model.trim="form.disclosure[f.key]" required rows="3"
                    :maxlength="f.max" :placeholder="f.placeholder"></textarea>
          <input v-else v-model.trim="form.disclosure[f.key]" required :maxlength="f.max" :placeholder="f.placeholder">
        </label>
      </fieldset>
      <div class="panel pad stock">
        <fieldset :disabled="busy || !!result">
          <h2>초기 재고</h2>
          <label>입고 물류센터
            <select v-model="form.warehouse_id" required>
              <option disabled value="">물류센터 선택</option>
              <option v-for="w in options.centers" :key="w.warehouse_id" :value="w.warehouse_id">
                {{ w.name }} ({{ w.warehouse_id }})
              </option>
            </select>
          </label>
          <label>입고 수량 (개)<input v-model="form.quantity" type="number" min="0" max="1000000" required></label>
          <small>0개로 등록하면 입고 이력이 생성되지 않습니다.</small>
        </fieldset>
        <p v-if="result" role="status">상품 #{{ result.product_id }} 등록 완료 ·
          {{ result.published ? 'Kafka 발행 완료' : 'Kafka 발행 미확인' }}
        </p>
        <p v-if="error" role="alert">{{ error }}</p>
        <button v-if="!result?.published" class="action" :disabled="busy || invalidPrice">
          {{ busy ? '처리 중…' : result ? '메시지만 다시 발행' : '상품 등록' }}
        </button>
        <button v-if="result" type="button" :disabled="busy" @click="reset">새 상품 등록</button>
      </div>
    </form>
    <p v-if="!options && error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.registration h1 { margin:0 0 20px }
.registration fieldset { min-width:0 }
.registration .fields { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:20px }
.wide { grid-column:1/-1 }
.stock, .access, .stock fieldset, label { display:grid; gap:16px; align-self:start }
.stock fieldset { padding:0; border:0; margin:0 }
.stock .action { margin-top:8px }
.registration label { gap:8px; font-weight:600; min-width:0 }
.registration :is(input,select) { width:100%; height:42px; font-weight:400 }
.registration textarea { width:100%; padding:10px; border:1px solid #ccd7e6; border-radius:8px; color:inherit; font:inherit; font-weight:400; line-height:1.6; resize:vertical }
.registration :is(input,select,textarea):focus { outline:2px solid var(--blue); outline-offset:1px }
.registration .action:hover { background:#195015 }
.registration button:disabled { opacity:.55; cursor:default }
.registration p { line-height:1.6; margin:0 }
.access { max-width:600px }
.credentials { display:grid; grid-template-columns:1fr 90px; gap:10px }
[role=alert] { color:#b03222 }
[role=status] { padding:12px; background:#edf8e9; border-radius:8px }
@media(min-width:901px) { .stock { position:sticky; top:20px } }
@media(max-width:600px) { .registration .fields { grid-template-columns:1fr } }
</style>
