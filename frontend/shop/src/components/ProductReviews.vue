<script setup>
import { onMounted, ref } from 'vue'
import { koreaDay } from '../services/account'
import { reviewCount } from '../services/catalog'
import { boardPage, appendBoard, fetchBoard } from '../services/product_board'

// summary는 상품 상세 위쪽과 같은 최신 누적 리뷰 수(reviews, reviews_capped)다.
const props = defineProps({ product: Object, summary: Object, notice: String })
defineEmits(['write'])
const items = ref([])
const total = ref(0)
const average = ref(null)
const loading = ref(false)
const failed = ref('')

async function load(more = false) {
  loading.value = true
  failed.value = ''
  try {
    const offset = more ? items.value.length : 0
    const data = props.product.review_board ? boardPage(props.product.review_board, offset)
      : await fetchBoard('reviews', props.product.id, offset)
    items.value = more ? appendBoard(items.value, data.items, r => r.id) : data.items
    total.value = data.total
    average.value = data.average
  } catch (e) {
    failed.value = e.message
  } finally { loading.value = false }
}
onMounted(() => load())
</script>

<template>
  <section class="productBoard" aria-labelledby="product-reviews-title">
    <div class="boardHead">
      <h3 id="product-reviews-title">회원 리뷰 <b>{{ total.toLocaleString() }}</b>
        <span v-if="average" class="boardScore">회원 평점 ★ {{ average.toFixed(1) }}</span></h3>
      <span class="reviewWriteWrap"><button class="acBtn" @click="$emit('write')">리뷰 쓰기</button>
        <span v-if="notice" class="reviewWriteNotice" role="status">{{notice}}</span></span>
    </div>
    <p v-if="summary.reviews > total" class="boardHint">
      누적 리뷰 {{ reviewCount(summary) }}건 중 이 쇼핑몰 회원이 작성한 리뷰만 보여요. 회원 평점도 이 리뷰만으로 계산해요.
    </p>
    <p v-if="failed" role="alert">{{ failed }} <button class="acBtn" @click="load(items.length > 0)">다시 시도</button></p>
    <p v-else-if="!loading && !items.length" class="boardEmpty">아직 작성된 회원 리뷰가 없어요.</p>
    <article v-for="r in items" :key="r.id" class="boardItem">
      <header><span class="stars" :aria-label="`별점 ${r.stars}점`">{{ '★'.repeat(r.stars) }}{{ '☆'.repeat(5 - r.stars) }}</span>
        <span>{{ r.author }} · {{ koreaDay(r.date) }}</span></header>
      <p>{{ r.body }}</p>
    </article>
    <article v-if="product.examples?.review" class="boardItem">
      <header>예시 리뷰 · 회원 평점에 미포함</header>
      <p>{{ '★'.repeat(product.examples.review.stars) }} {{ product.examples.review.body }}</p>
    </article>
    <p v-if="loading" role="status">리뷰를 불러오고 있어요.</p>
    <button v-else-if="items.length < total && !failed" class="acBtn" @click="load(true)">
      리뷰 더 보기 · {{ items.length }}/{{ total }}
    </button>
  </section>
</template>
