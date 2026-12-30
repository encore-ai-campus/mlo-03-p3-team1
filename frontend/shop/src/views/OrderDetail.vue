<script setup>
import ReviewForm from '../components/ReviewForm.vue'
import {computed,ref} from 'vue'
import {byId as products} from '../services/catalog'
import {canCancel,orderLabel,orderStatus,reviewableOrder,stages} from '../services/account'

const props=defineProps({order:Object,account:Object,busy:Boolean,saveReview:Function,reviewProduct:Number})
const emit=defineEmits(['product','action','back','ask'])
// 상품 상세의 "리뷰 쓰기"로 들어오면 그 상품의 리뷰 작성 칸을 바로 연다.
const review=ref(reviewableOrder([props.order],props.account.reviews,props.reviewProduct)===props.order.id
  ?{order:props.order.id,id:props.reviewProduct}:null)
const money=n=>n.toLocaleString('ko-KR')+'원'
const subtotal=computed(()=>Object.entries(props.order.items)
  .reduce((sum,[id,n])=>sum+props.order.prices[id]*n,0))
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
      <div v-for="(n,id) in order.items" :key="id" class="orderItem">
        <div class="acLine orderItemRow">
          <button v-if="products[id]" class="orderProduct" @click="$emit('product',products[id])">
            <span class="pack" :style="products[id].photo"></span>
            <span>{{products[id].name}} · {{n}}개 · {{money(order.prices[id]*n)}}</span>
          </button>
          <span v-else>상품 정보 없음 · {{n}}개</span>
          <button v-if="orderStatus(order)===stages[3] && !account.reviews.some(r=>r.order===(order.id)&&r.id===Number(id))"
            class="acBtn" :disabled="busy || !!review" @click="review={order:order.id,id:Number(id)}">리뷰 작성</button>
          <span v-else-if="account.reviews.some(r=>r.order===(order.id)&&r.id===Number(id))">리뷰 작성 완료</span>
        </div>
        <ReviewForm v-if="review?.order===order.id && review?.id===Number(id) && orderStatus(order)===stages[3]" :review="review" :save="saveReview" :busy="busy" @close="review=null" />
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
        <p v-if="(order.stage||0)<2 && !canCancel(order)" class="orderPayment">상품 준비를 시작해 직접 취소할 수 없어요. 취소를 원하시면 1:1 문의로 알려 주세요.</p>
        <div class="acFilters">
          <button :disabled="busy" v-if="canCancel(order)" @click="emit('action','claim',{order:order.id,action:'주문 취소'})">주문 취소</button>
          <button v-else-if="(order.stage||0)<2" @click="emit('ask')">1:1 문의하기</button>
          <template v-else-if="order.stage===3">
            <button :disabled="busy" v-for="type in ['반품','교환']" :key="type" @click="emit('action','claim',{order:order.id,action:type});review=null">{{type}} 신청</button>
          </template>
        </div>
      </template>
  </section>
</template>
