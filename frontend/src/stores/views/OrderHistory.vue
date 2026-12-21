<script setup>
import {computed,ref} from 'vue'
import {byId as products, rememberProducts} from '../services/catalog'
import {stages,orderStatus,orderLabel,shortTitle,orderPeriod} from '../services/account'
import {useSearch} from '../services/search'

const props=defineProps({page:String,orders:Array})
const emit=defineEmits(['detail'])
const claims=computed(()=>props.page==='취소/반품/교환 내역')
const claimStatuses=['취소 완료','반품 신청','반품 완료','반품 거절','교환 신청','교환 완료','교환 거절']
const statuses=computed(()=>claims.value?claimStatuses:[...stages,...claimStatuses])
const preset=ref(1)
const start=ref(''),end=ref(''),keyword=ref(''),status=ref('전체')
const query=ref(null)
function search(){
  query.value={
    ...(start.value ? {start:start.value} : {}),
    ...(end.value ? {end:end.value} : {}),
    keyword:keyword.value.trim(),status:status.value,claims:claims.value,page_size:20,
  }
}
function setPeriod(months){
  preset.value=months
  const period=orderPeriod(months)
  start.value=period.start
  end.value=period.end
}
if(props.page!=='마이페이지'){
  setPeriod(1)
  search()
}
const {results, total, pending, failed, hasMore, loadMore, retry} =
  useSearch('auth/orders/search', () => query.value, 0, orders => {
    // 주문 상품 정보를 최신 값으로 반영해, 첫 화면 이후 바뀌거나 추가된 상품도 이름·이미지가 보이게 한다.
    orders.forEach(order => rememberProducts(order.products))
    return orders
  })
const list=computed(()=>props.page==='마이페이지' ? props.orders : results.value)
const first=o=>products[Object.keys(o.items)[0]]
const money=n=>n.toLocaleString('ko-KR')+'원'
function openOrder(id){
  emit('detail',id,claims.value?'claims':'orders')
}
</script>

<template>
  <div class="ordersPanel">
    <form v-if="page!=='마이페이지'" class="orderSearch" @submit.prevent="search">
      <div class="orderSearchFields">
        <div class="orderFilterRow">
          <span>조회 기간</span>
          <div class="orderPresets">
            <button type="button" v-for="n in [1,3,6,12]" :key="n" :aria-pressed="preset===n" @click="setPeriod(n)">{{n}}개월</button>
            <button type="button" :aria-pressed="preset===0" @click="setPeriod(0)">전체</button>
          </div>
        </div>
        <div class="orderFilterRow">
          <span>직접 선택</span>
          <div class="orderDates">
            <input type="date" aria-label="조회 시작일" v-model="start" :max="end||undefined" @change="preset=null">
            <span>~</span>
            <input type="date" aria-label="조회 종료일" v-model="end" :min="start||undefined" @change="preset=null">
          </div>
        </div>
        <div class="orderFilterRow">
          <label for="order-keyword">검색어</label>
          <div class="orderTerms">
            <select v-model="status" aria-label="주문 상태">
              <option>전체</option><option v-for="s in statuses" :key="s">{{s}}</option>
            </select>
            <input id="order-keyword" type="search" v-model="keyword" placeholder="주문번호 또는 상품명" maxlength="100">
          </div>
        </div>
      </div>
      <button class="orderSearchSubmit">조회</button>
    </form>
    <p v-if="pending" role="status">주문 내역을 조회하고 있어요.</p>
    <p v-else-if="failed" role="alert">주문 내역 조회에 실패했어요. <button class="acBtn" @click="retry">다시 시도</button></p>
    <p v-else-if="!list.length" class="acEmpty">{{page}}에 표시할 내역이 없습니다.</p>
    <div v-if="list.length" class="orderScroll">
      <table class="orderTable">
        <thead><tr><th>주문일자</th><th>상품</th><th>수량</th><th>주문금액</th><th>상태</th></tr></thead>
        <tbody v-for="o in list" :key="o.id">
          <tr class="summaryRow" @click="openOrder(o.id)">
            <td><strong>{{orderLabel(o).day}}</strong>
              <span class="orderNo">{{orderLabel(o).number}}</span>
              <button class="orderToggle" @click.stop="openOrder(o.id)">상세보기</button>
            </td>
            <td><button class="orderTitle" @click.stop="openOrder(o.id)">
              <span class="pack" :style="first(o)?.photo"></span>
              {{shortTitle(first(o)?.name||'상품 정보 없음',Object.keys(o.items).length)}}
            </button></td>
            <td>{{Object.values(o.items).reduce((a,b)=>a+b,0)}}개</td>
            <td><strong>{{money(o.amount)}}</strong></td>
            <td>{{orderStatus(o)}}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="hasMore && !pending && !failed" class="acBtn" @click="loadMore">주문 더 보기 · {{list.length}} / {{total}}</button>
  </div>
</template>
