<script setup>
defineProps({ info: Object, state: String })
defineEmits(['retry'])

const fields = [
  ['volume_or_weight', '용량 또는 중량'],
  ['product_specification', '제품 주요 사양'],
  ['shelf_life', '사용기한 또는 개봉 후 사용기간'],
  ['directions', '사용 방법'],
  ['manufacturer', '제조업자'],
  ['responsible_seller', '책임판매업자'],
  ['customized_seller', '맞춤형화장품 판매업자'],
  ['country_of_origin', '제조국'],
  ['ingredients', '전성분'],
  ['functional_cosmetic_status', '기능성 화장품 여부'],
  ['precautions', '사용할 때의 주의사항'],
  ['quality_guarantee', '품질보증기준'],
  ['customer_service_phone', '소비자 상담 전화번호'],
]
</script>

<template>
  <details class="productBoard productAccordion disclosure" aria-labelledby="disclosure-title">
    <summary><h3 id="disclosure-title">상품정보제공고시</h3></summary>
    <p v-if="state === 'loading'" class="boardHint" role="status">상세 정보를 불러오는 중이에요.</p>
    <p v-else-if="state === 'error'" class="boardEmpty" role="alert">
      상세 정보를 불러오지 못했어요. <button type="button" @click="$emit('retry')">다시 시도</button>
    </p>
    <p v-else-if="!info" class="boardEmpty">아직 등록된 상세 정보가 없어요.</p>
    <template v-else>
      <p v-if="info.is_example !== false" class="boardHint">화면용 예시 정보입니다. 실제 성분과 사용법은 제품 포장에서 확인해 주세요.</p>
      <dl>
        <div v-for="[key, label] in fields" :key="key">
          <dt>{{ label }}</dt>
          <dd>{{ info[key] || '정보 없음' }}</dd>
        </div>
      </dl>
    </template>
  </details>
</template>

<style scoped>
.disclosure { grid-column:1/-1; min-width:0; text-align:left }
.disclosure dl { margin:16px 0 0; border-top:1px solid #cbd6d2; font-size:14px; line-height:1.65 }
.disclosure dl div { display:grid; grid-template-columns: minmax(150px,22%) minmax(0,1fr); border-bottom:1px solid #e4e8e7 }
.disclosure dt, .disclosure dd { margin:0; padding:12px 16px; overflow-wrap:anywhere }
.disclosure dt { font-weight:650; background:#f5f8f7; word-break:keep-all }
.disclosure dd { white-space:pre-line; color:#404a47 }
.disclosure button { color:#00795c; text-decoration:underline }
@media (max-width:600px) {
  .disclosure dl div { grid-template-columns:minmax(0,1fr) }
  .disclosure dt { background:none; padding:12px 0 3px }
  .disclosure dd { padding:0 0 12px }
}
</style>
