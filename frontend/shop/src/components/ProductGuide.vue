<script setup>
import { FREE_SHIPPING_MIN, SHIPPING_FEE } from '../services/catalog'

// 실제 주문 처리 규칙만 적는다. 규칙이 바뀌면 고객센터 FAQ(backend search_service.py)도 함께 고친다.
const won = n => n.toLocaleString('ko-KR') + '원'
const guides = [
  ['배송비', `상품 합계 ${won(FREE_SHIPPING_MIN)} 이상은 무료, 미만은 ${won(SHIPPING_FEE)}이에요.`],
  ['주문 취소', '상품 준비를 시작하기 전까지 주문 상세에서 바로 취소할 수 있어요. 준비를 시작한 뒤에는 1:1 문의로 알려 주세요.'],
  ['반품·교환', '배송 완료 후 주문 상세에서 주문 단위로 신청해요. 신청 내용을 확인한 뒤 완료 또는 거절로 처리해요.'],
  ['환불', '주문 취소는 바로, 반품은 반품이 완료되면 결제 금액을 환불해요.'],
]
</script>

<template>
  <section class="productBoard productGuide" aria-labelledby="product-guide-title">
    <h3 id="product-guide-title">배송·교환·반품 안내</h3>
    <dl><template v-for="[title, text] in guides" :key="title"><dt>{{ title }}</dt><dd>{{ text }}</dd></template></dl>
  </section>
</template>
