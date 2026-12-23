<script setup>
import { onMounted, ref } from 'vue'
import { koreaDay } from '../services/account'
import { boardPage, appendBoard, fetchBoard } from '../services/product_board'

const props = defineProps({ product: Object })
defineEmits(['ask'])
const items = ref([])
const total = ref(0)
const loading = ref(false)
const failed = ref('')

async function load(more = false) {
  loading.value = true
  failed.value = ''
  try {
    const offset = more ? items.value.length : 0
    const data = props.product.question_board ? boardPage(props.product.question_board, offset)
      : await fetchBoard('questions', props.product.id, offset)
    items.value = more ? appendBoard(items.value, data.items, q => q.id) : data.items
    total.value = data.total
  } catch (e) {
    failed.value = e.message
  } finally { loading.value = false }
}
onMounted(() => load())
</script>

<template>
  <section class="productBoard" aria-labelledby="product-questions-title">
    <div class="boardHead">
      <h3 id="product-questions-title">상품 Q&amp;A <b>{{ total.toLocaleString() }}</b></h3>
      <button class="acBtn" @click="$emit('ask')">질문하기</button>
    </div>
    <p class="boardHint">작성자가 공개를 선택한 질문만 보여요.</p>
    <p v-if="failed" role="alert">{{ failed }} <button class="acBtn" @click="load(items.length > 0)">다시 시도</button></p>
    <p v-else-if="!loading && !items.length" class="boardEmpty">아직 공개된 질문이 없어요.</p>
    <details v-for="q in items" :key="q.id" class="boardItem">
      <summary>{{ q.category ? '[' + q.category + '] ' : '' }}{{ q.title }}
        <span>{{ q.answer ? '답변 완료' : '답변 대기' }} · {{ q.author }} · {{ koreaDay(q.date) }}</span></summary>
      <p>{{ q.body }}</p>
      <p v-if="q.answer" class="qAnswer"><b>답변{{ q.answered ? ' · ' + koreaDay(q.answered) : '' }}</b>{{ q.answer }}</p>
    </details>
    <details v-if="product.examples?.question" class="boardItem">
      <summary>예시 질문 · {{ product.examples.question.title }}</summary>
      <p class="qAnswer"><b>예시 답변</b>{{ product.examples.question.answer }}</p>
    </details>
    <p v-if="loading" role="status">질문을 불러오고 있어요.</p>
    <button v-else-if="items.length < total && !failed" class="acBtn" @click="load(true)">
      질문 더 보기 · {{ items.length }}/{{ total }}
    </button>
  </section>
</template>
