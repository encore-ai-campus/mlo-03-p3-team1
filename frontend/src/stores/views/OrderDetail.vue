<script setup>
import {computed,ref} from 'vue'
import {byId as products} from '../services/catalog'
import {orderLabel,orderStatus,stages} from '../services/account'

const props=defineProps({order:Object,account:Object,busy:Boolean})
const emit=defineEmits(['product','action','back'])
const review=ref(null), stars=ref(5), body=ref('')
const money=n=>n.toLocaleString('ko-KR')+'원'
const subtotal=computed(()=>Object.entries(props.order.items)
  .reduce((sum,[id,n])=>sum+props.order.prices[id]*n,0))
function postReview(){
  if(!body.value.trim()||!review.value||props.busy)return
  emit('action','review',{...review.value,stars:stars.value,body:body.value.trim()})
  review.value=null
}
</script>
<template>
  <section class="orderDetail">
    <button class="acBtn" @click="emit('back')">‹ 목록으로</button>
    <div class="orderDetailHead">
      <strong>{{orderLabel(order).day}}</strong>
      <span class="orderNo">{{orderLabel(order).number}}</span>
      <b>{{orderStatus(order)}}</b>
    </div>
    <h4>주문 상품</h4>
      <div v-for="(n,id) in order.items" :key="id" class="acLine">
        <button @click="$emit('product',products[id])">
          <span class="pack" :style="products[id].photo"></span>
          {{products[id].name}} · {{n}}개 · {{money(order.prices[id]*n)}}
        </button>
        <button v-if="orderStatus(order)===stages[3] && !account.reviews.some(r=>r.order===(order.id)&&r.id===Number(id))"
          class="acBtn" @click="review={order:order.id,id:Number(id)};body='';stars=5">리뷰 작성</button>
      </div>
      <p>배송비 {{money(order.amount-subtotal)}} · 주문금액 {{money(order.amount)}}</p>
      <p v-if="order.payment" class="orderPayment">
        결제수단 {{order.payment.method}} (모의 결제) · 승인번호 {{order.payment.approval}}
        <b v-if="order.payment.refunded_at"> · 환불 완료</b>
      </p>
      <p v-if="order.claim?.endsWith('거절')" class="orderPayment">{{order.claim.split(' ')[0]}} 신청이 거절되었어요. 자세한 내용은 1:1 문의로 남겨 주세요.</p>
      <p v-else-if="order.claim==='교환 완료'" class="orderPayment">회수한 상품을 확인하고 같은 상품으로 교환해 보내 드렸어요.</p>
      <template v-if="!order.cancelled && !order.claim">
        <ol class="acSteps"><li v-for="(s,i) in stages" :key="s" :class="{on:i<=(order.stage||0)}">{{s}}</li></ol>
        <div class="acFilters">
          <button :disabled="busy" v-if="(order.stage||0)<2" @click="emit('action','claim',{order:order.id,action:'주문 취소'})">주문 취소</button>
          <template v-else-if="order.stage===3">
            <button :disabled="busy" v-for="type in ['반품','교환']" :key="type" @click="emit('action','claim',{order:order.id,action:type});review=null">{{type}} 신청</button>
          </template>
        </div>
        <form v-if="review?.order===(order.id)" @submit.prevent="postReview">
          <label>{{products[review.id].name}} 평점<select v-model="stars"><option v-for="n in 5" :key="n" :value="n">{{n}}점</option></select></label>
          <textarea aria-label="리뷰 내용" v-model="body" maxlength="500" required placeholder="사용 후기를 남겨주세요"></textarea>
          <button class="primary" :disabled="busy||!body.trim()">리뷰 등록</button>
        </form>
      </template>
  </section>
</template>
