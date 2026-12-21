<script setup>
import { computed, ref } from 'vue'
import { byId as products } from '../services/catalog'
import { stages, orderStatus, orderLabel, shortTitle } from '../services/account'

const props = defineProps({ page: String, orders: Array, account: Object })
const emit=defineEmits(['product','action'])
const expanded = ref(null)
const filter = ref('전체')
const claims = computed(() => props.page === '취소/반품/교환 내역')

const list = computed(() => props.orders.filter(o => {
  if (claims.value) return o.cancelled || o.claim

  return filter.value === '전체' || filter.value === orderStatus(o)
}))
const review = ref(null)
const stars = ref(5)
const body = ref('')
const money = n=>n.toLocaleString('ko-KR')+'원'
const first = o=>products[Object.keys(o.items)[0]]
function toggle(id){
  expanded.value=expanded.value===id?null:id
  review.value=null
}
function postReview() {
  if (!body.value.trim() || !review.value) return
  emit('action','review',{ ...review.value, stars: stars.value, body: body.value.trim() })
  review.value = null
  body.value = ''
}
</script>

<template>
  <div class="ordersPanel">
    <div v-if="!claims && page!=='마이페이지'" class="acFilters">
      <button v-for="s in ['전체', ...stages, '취소 완료']" :key="s" :class="{on:filter===s}" @click="filter=s">{{s}}</button>
    </div>
    <p class="acEmpty" v-if="!list.length">{{page}}에 표시할 내역이 없습니다.</p>
    <div v-else class="orderScroll">
      <table class="orderTable">
        <thead><tr><th>주문일자</th><th>상품</th><th>수량</th><th>주문금액</th><th>상태</th></tr></thead>
        <tbody v-for="o in list" :key="o.id">
          <tr class="summaryRow" @click="toggle(o.id)">
            <td><strong>{{orderLabel(o).day}}</strong>
              <span class="orderNo">{{orderLabel(o).number}}</span>
              <button class="orderToggle" :aria-expanded="expanded===o.id" @click.stop="toggle(o.id)">{{expanded===o.id?'접기':'상세보기'}}</button>
            </td>
            <td><button class="orderTitle" @click.stop="toggle(o.id)" :aria-expanded="expanded===o.id">
              <span class="pack" :style="first(o).photo"></span>
              {{shortTitle(first(o).name,Object.keys(o.items).length)}}
            </button></td>
            <td>{{Object.values(o.items).reduce((a,b)=>a+b,0)}}개</td>
            <td><strong>{{money(o.amount)}}</strong></td>
            <td>{{orderStatus(o)}}</td>
          </tr>
          <tr v-if="expanded===o.id"><td colspan="5" class="orderDetails">
      <div v-for="(n,id) in o.items" :key="id" class="acLine">
        <button @click="$emit('product',products[id])">
          <span class="pack" :style="products[id].photo"></span>
          {{products[id].name}} · {{n}}개 · {{money(o.prices[id]*n)}}
        </button>
        <button v-if="!claims && orderStatus(o)===stages[3] && !account.reviews.some(r=>r.order===(o.id||o.date)&&r.id===Number(id))"
          class="acBtn" @click="review={order:o.id||o.date,id:Number(id)};body='';stars=5">리뷰 작성</button>
      </div>
      <p>배송비 {{money(o.amount-Object.entries(o.items).reduce((sum,[id,n])=>sum+o.prices[id]*n,0))}} · 주문금액 {{money(o.amount)}}</p>
      <template v-if="!claims && !o.cancelled && !o.claim">
        <ol class="acSteps"><li v-for="(s,i) in stages" :key="s" :class="{on:i<=(o.stage||0)}">{{s}}</li></ol>
        <div class="acFilters">
          <button v-if="(o.stage||0)<2" @click="emit('action','claim',{order:o.id,action:'주문 취소'})">주문 취소</button>
          <template v-else-if="o.stage===3">
            <button v-for="type in ['반품','교환']" :key="type" @click="emit('action','claim',{order:o.id,action:type});review=null">{{type}} 신청</button>
          </template>
        </div>
        <form v-if="review?.order===(o.id||o.date)" @submit.prevent="postReview">
          <label>{{products[review.id].name}} 평점<select v-model="stars"><option v-for="n in 5" :key="n" :value="n">{{n}}점</option></select></label>
          <textarea aria-label="리뷰 내용" v-model="body" maxlength="500" required placeholder="사용 후기를 남겨주세요"></textarea>
          <button class="primary" :disabled="!body.trim()">리뷰 등록</button>
        </form>
      </template>
          </td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>