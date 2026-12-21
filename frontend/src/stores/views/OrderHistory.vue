<script setup>
import { computed, ref } from 'vue'
import { byId as products } from '../services/catalog'
import { stages, orderStatus } from '../services/account'

const props = defineProps({ page: String, orders: Array, account: Object })
const emit=defineEmits(['product','action'])
const receipt = ref(null)
const filter = ref('전체')
const claims = computed(() => props.page === '취소/반품/교환 내역')
const proof = computed(() => props.page === '거래증빙서류 확인')
const list = computed(() => props.orders.filter(o => {
  if (claims.value) return o.cancelled || o.claim
  if (proof.value) return !o.cancelled
  return filter.value === '전체' || filter.value === orderStatus(o)
}))
const review = ref(null)
const stars = ref(5)
const body = ref('')
const printReceipt = () => window.print()
function postReview() {
  if (!body.value.trim() || !review.value) return
  emit('action','review',{ ...review.value, stars: stars.value, body: body.value.trim() })
  review.value = null
  body.value = ''
}
</script>

<template>
  <div class="ordersPanel">
    <div v-if="!claims && !proof" class="acFilters">
      <button v-for="s in ['전체', ...stages, '취소 완료']" :key="s" :class="{on:filter===s}" @click="filter=s">{{s}}</button>
    </div>
    <p class="acEmpty" v-if="!list.length">{{page}}에 표시할 내역이 없습니다.</p>
    <article v-for="o in list" :key="o.id || o.date" class="acRecord" :class="{printing:receipt===o}">
      <div class="row"><strong>{{o.date}}</strong><b>{{orderStatus(o)}}</b></div>
      <p v-if="o.id" class="hint">주문번호 {{o.id}}</p>
      <div v-for="(n,id) in o.items" :key="id" class="acLine">
        <button @click="$emit('product',products[id])">
          <span class="pack" :style="products[id].photo"></span>
          {{products[id].brand}} {{products[id].name}} · {{n}}개
        </button>
        <button v-if="!proof && !claims && orderStatus(o)===stages[3] && !account.reviews.some(r=>r.order===(o.id||o.date)&&r.id===Number(id))"
          class="acBtn" @click="review={order:o.id||o.date,id:Number(id)};body='';stars=5">리뷰 작성</button>
      </div>
      <strong>주문 금액 {{o.amount.toLocaleString()}}원</strong>
      <template v-if="proof">
        <button class="acBtn" @click="receipt=receipt===o?null:o">거래명세서 {{receipt===o?'접기':'보기'}}</button>
        <section v-if="receipt===o" class="acProof">
          <h4>거래명세서</h4>
          <p v-for="(n,id) in o.items" :key="id">{{products[id].name}} × {{n}} · {{((o.prices?.[id] ?? products[id].price)*n).toLocaleString()}}원</p>
          <p>배송비 포함 합계 {{o.amount.toLocaleString()}}원</p>
          <p>세금계산서 및 현금영수증으로 사용할 수 없습니다.</p>
          <button class="acBtn" @click="printReceipt">인쇄 / PDF 저장</button>
        </section>
      </template>
      <template v-else-if="!claims && !o.cancelled && !o.claim">
        <ol class="acSteps"><li v-for="(s,i) in stages" :key="s" :class="{on:i<=(o.stage||0)}">{{s}}</li></ol>
        <div class="acFilters">
          <button v-if="(o.stage||0)<2" @click="emit('action','claim',{order:o.id,action:'주문 취소'})">주문 취소</button>
          <template v-else>
            <button v-for="type in ['반품','교환']" :key="type" @click="emit('action','claim',{order:o.id,action:type});review=null">{{type}} 신청</button>
          </template>
        </div>
        <form v-if="review?.order===(o.id||o.date)" @submit.prevent="postReview">
          <label>{{products[review.id].name}} 평점<select v-model="stars"><option v-for="n in 5" :key="n" :value="n">{{n}}점</option></select></label>
          <textarea aria-label="리뷰 내용" v-model="body" maxlength="500" required placeholder="사용 후기를 남겨주세요"></textarea>
          <button class="primary" :disabled="!body.trim()">리뷰 등록</button>
        </form>
      </template>
    </article>
  </div>
</template>