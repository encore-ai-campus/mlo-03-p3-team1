<script setup>
import { computed, nextTick, ref } from 'vue'
import { adminToken } from '../shared/admin_api'
import { accessError, authorize, options, registerProduct, republish } from './product_api'
import { disclosureFields, emptyDisclosure } from './disclosure_fields'
import { inputError, serverErrors } from './form_errors'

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
const formEl = ref(null)
const errors = ref({})
const invalidPrice = computed(() => form.value.list_price !== '' && form.value.sale_price > form.value.list_price)

async function login() {
  busy.value = true
  try { await authorize() } finally { busy.value = false }
}

// 입력란 공통 속성. name으로 오류를 연결한다.
const field = name => ({ name, 'aria-invalid': errors.value[name] ? 'true' : undefined })

function errorSummary() {
  const count = Object.keys(errors.value).length
  return count ? `입력 오류 ${count}건을 확인해 주세요.` : ''
}

async function showErrors(found) {
  errors.value = found
  error.value = errorSummary()
  await nextTick()
  // 화면 순서상 첫 오류 입력란으로 이동한다.
  const first = [...formEl.value.elements].find(el => found[el.name])
  first?.focus()
}

function clearError(event) {
  if (!errors.value[event.target.name]) return
  delete errors.value[event.target.name]
  error.value = errorSummary()
}

async function submit() {
  if (busy.value || invalidPrice.value || result.value?.published) return
  if (!result.value) {
    const found = {}
    for (const el of formEl.value.elements) {
      const message = el.name && inputError(el)
      if (message) found[el.name] = message
    }
    if (Object.keys(found).length) return showErrors(found)
  }
  errors.value = {}
  let rejected = null
  busy.value = true
  error.value = ''
  try {
    result.value = result.value ? await republish(result.value.product_id) : await registerProduct(form.value)
  } catch (e) {
    if (e.status === 401) options.value = null
    rejected = e.status === 422 ? serverErrors(e.details) : null
    error.value = e.status === 422 ? '입력한 값과 이미지 주소, 상품정보제공고시를 확인해 주세요.'
      : e.status ? e.message : '서버 응답을 확인하지 못했습니다. 상품 코드를 유지한 채 다시 시도해 주세요.'
  } finally {
    busy.value = false
  }
  // 처리 중에는 입력란이 비활성이라, 다시 활성화된 뒤에 표시하고 이동한다.
  if (rejected && Object.keys(rejected).length) await showErrors(rejected)
}

function reset() {
  form.value = emptyForm()
  result.value = null
  error.value = ''
  errors.value = {}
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
    <form v-else ref="formEl" class="split" novalidate @submit.prevent="submit" @input="clearError">
      <fieldset class="panel pad fields" :disabled="busy || !!result">
        <h2 class="wide">상품 정보</h2>
        <label>상품 코드<input v-bind="field('source_goods_no')" v-model.trim="form.source_goods_no" required maxlength="30" placeholder="고유 코드 입력">
          <span v-if="errors.source_goods_no" class="fieldError">{{ errors.source_goods_no }}</span>
        </label>
        <label>브랜드<input v-bind="field('brand_name')" v-model.trim="form.brand_name" required maxlength="100">
          <span v-if="errors.brand_name" class="fieldError">{{ errors.brand_name }}</span>
        </label>
        <label class="wide">상품명<input v-bind="field('product_name')" v-model.trim="form.product_name" required maxlength="300">
          <span v-if="errors.product_name" class="fieldError">{{ errors.product_name }}</span>
        </label>
        <label class="wide">카테고리
          <select v-model="form.category_id" v-bind="field('category_id')" required>
            <option disabled value="">카테고리 선택</option>
            <option v-for="c in options.categories" :key="c.category_id" :value="c.category_id">
              {{ c.parent_name }} › {{ c.name }}
            </option>
          </select>
          <span v-if="errors.category_id" class="fieldError">{{ errors.category_id }}</span>
        </label>
        <label>정상가 (원)<input v-bind="field('list_price')" v-model="form.list_price" type="number" required min="1" max="4294967295">
          <span v-if="errors.list_price" class="fieldError">{{ errors.list_price }}</span>
        </label>
        <label>판매가 (원)<input v-bind="field('sale_price')" v-model="form.sale_price" type="number" required min="1" max="4294967295">
          <span v-if="errors.sale_price" class="fieldError">{{ errors.sale_price }}</span>
        </label>
        <p v-if="invalidPrice" class="wide" role="alert">판매가는 정상가 이하여야 합니다.</p>
        <label class="wide">이미지 주소 (선택)
          <input v-bind="field('image_url')" v-model.trim="form.image_url" type="url" maxlength="500" pattern="https?://.+" placeholder="https://">
          <span v-if="errors.image_url" class="fieldError">{{ errors.image_url }}</span>
        </label>
        <label class="wide">상품 태그 (선택)
          <input v-bind="field('flags')" v-model.trim="form.flags" maxlength="200" placeholder="쉼표로 구분해 입력하세요. 예) 세일,증정">
          <span v-if="errors.flags" class="fieldError">{{ errors.flags }}</span>
        </label>
        <h2 class="wide">상품정보제공고시</h2>
        <small class="wide">13개 항목을 모두 입력해 주세요. 해당하지 않는 항목은 ‘해당 없음’으로 입력합니다.</small>
        <label v-for="f in disclosureFields" :key="f.key" :class="{ wide: f.long }">{{ f.label }}
          <textarea v-if="f.long" v-bind="field('disclosure.' + f.key)" v-model.trim="form.disclosure[f.key]" required rows="3"
                    :maxlength="f.max" :placeholder="f.placeholder"></textarea>
          <input v-else v-bind="field('disclosure.' + f.key)" v-model.trim="form.disclosure[f.key]" required
                 :maxlength="f.max" :placeholder="f.placeholder">
          <span v-if="errors['disclosure.' + f.key]" class="fieldError">{{ errors['disclosure.' + f.key] }}</span>
        </label>
      </fieldset>
      <div class="panel pad stock">
        <fieldset :disabled="busy || !!result">
          <h2>초기 재고</h2>
          <label>입고 물류센터
            <select v-model="form.warehouse_id" v-bind="field('warehouse_id')" required>
              <option disabled value="">물류센터 선택</option>
              <option v-for="w in options.centers" :key="w.warehouse_id" :value="w.warehouse_id">
                {{ w.name }} ({{ w.warehouse_id }})
              </option>
            </select>
            <span v-if="errors.warehouse_id" class="fieldError">{{ errors.warehouse_id }}</span>
          </label>
          <label>입고 수량 (개)<input v-bind="field('quantity')" v-model="form.quantity" type="number" min="0" max="1000000" required>
            <span v-if="errors.quantity" class="fieldError">{{ errors.quantity }}</span>
          </label>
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
[role=alert], .fieldError { color:#b03222 }
.fieldError { font-size:13px }
.registration [aria-invalid=true] { border-color:#b03222 }
[role=status] { padding:12px; background:#edf8e9; border-radius:8px }
@media(min-width:901px) { .stock { position:sticky; top:20px } }
@media(max-width:600px) { .registration .fields { grid-template-columns:1fr } }
</style>
