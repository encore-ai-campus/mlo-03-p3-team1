<script setup>
import ReviewForm from '../components/ReviewForm.vue'
import ReviewStars from '../components/ReviewStars.vue'
import ProfileEditor from '../components/ProfileEditor.vue'
import AddressLookup from '../components/AddressLookup.vue'
import {regionalStores} from '../services/regions'
import { computed, ref, watch } from 'vue'
import { byId, stores, gyeonggiCities, rememberProducts } from '../services/catalog'
import { sections, koreaDay, orderLabel } from '../services/account'
import { useSearch } from '../services/search'
import OrderDetail from './OrderDetail.vue'
import OrderHistory from './OrderHistory.vue'
import Icon from '../components/ShopIcon.vue'
import '../styles/account.css'

const props = defineProps({
  page: String, account: Object, orders: Array, likes: Array, count: Number,
  store: String, current: Object, user: Object, busy: Boolean, error: String,
  orderId: Number, orderSource: String, sessionReady: Boolean, askProduct: Number, reviewProduct: Number, saveReview: Function,
})
const emit = defineEmits(['go','product','store','login','withdraw','like','action','detail'])
const selectedOrder=computed(()=>props.orders.find(order=>order.id===props.orderId))
const backToList=computed(()=>props.orderSource==='claims'?'취소/반품/교환 내역':'주문/배송 조회')
const account = computed(()=>props.account)

const email = ref('')
const password = ref('')
const message = ref('')
const subject = ref('')
const filter = ref('')
// 상품 상세의 "질문하기"로 들어오면 그 상품을 미리 고른다.
const product = ref(props.askProduct && byId[props.askProduct] ? props.askProduct : null)
const term=ref(product.value ? byId[product.value].name : '')
// 상품 Q&A를 상품 상세에 공개할지. 기본은 비공개다.
const isPublic=ref(false)
const category=ref('')
const region=ref('')
const city=ref('')
const topic = computed(() => props.page === '상품 Q&A 내역')
const {results, pending: searchingProducts, failed: productsFailed,
  hasMore: moreProducts, loadMore: loadProducts, retry: retryProducts} =
  useSearch('search/products', () => {
    const q = term.value.trim()
    return topic.value && !product.value && q.replaceAll(' ', '').length >= 2
      ? { q, include_categories: false, sort: 'id' } : null
  }, 200, rememberProducts)
const {results: faq, pending: searchingFaq, failed: faqFailed, retry: retryFaq} =
  useSearch('search/faq', () => props.page === '고객센터' ? { q: filter.value.trim() } : null, 150)
watch(()=>props.account.questions.length,(n,old)=>{
  if(n>old)subject.value=message.value=term.value=category.value=''
  if(n>old)product.value=null
  // 등록에 성공하면 다음 문의가 의도치 않게 공개되지 않도록 비공개로 되돌린다. 실패하면 선택을 유지한다.
  if(n>old)isPublic.value=false
})
const address = ref({ recipient:'', zip:'', street:'', detail:'' })
const edit = ref(-1)
const editingReview = ref(null)
const deletingReview = ref(null)
const reviewQuery = ref('')
const reviewOrderNumber = order => {
  const found = props.orders.find(item => item.id === order)
  return found ? orderLabel(found).number : String(order)
}
const visibleReviews = computed(() => {
  const query = reviewQuery.value.trim().toLocaleLowerCase()
  return !query ? account.value.reviews : account.value.reviews.filter(review =>
    [review.body, byId[review.id]?.name, reviewOrderNumber(review.order)]
      .some(value => String(value || '').toLocaleLowerCase().includes(query)))
})
const confirmed = ref(false)

const maxStores=ref(50)
const {results: storeIds, pending: searchingStores, failed: storesFailed,
  hasMore: moreStores, loadMore: loadStores, retry: retryStores} =
  useSearch('search/stores', () => props.page === '관심 매장 관리' && region.value && filter.value.trim()
    ? { q: filter.value.trim(), region: region.value, city: city.value, page_size: 50 } : null, 200)
const matching = computed(() => {
  const stores = (regionalStores[region.value] || []).filter(b => !city.value || b.city === city.value)
  const matches = new Set(storeIds.value)
  return stores.filter(b => !filter.value.trim() || matches.has(b.i))
    .sort((a,b)=>Number(account.value.favorites.includes(b.i))-Number(account.value.favorites.includes(a.i)))
})
const questions = computed(() => account.value.questions.filter(q => (q.product != null) === topic.value))
const metrics = computed(() => [
  ['주문/배송 조회', props.orders.filter(o=>!o.cancelled).length],
  ['장바구니',props.count], ['좋아요',props.likes.length], ['리뷰',account.value.reviews.length],
])
function signIn() {
  emit('login', email.value.trim(), password.value)
  password.value=''
}
function addAddress() {
  const a=address.value
  if (!a.recipient.trim() || !a.street.trim()) return
  if (edit.value<0) account.value.addresses.push({...a})
  else account.value.addresses.splice(edit.value,1,{...a})
  address.value={recipient:'',zip:'',street:'',detail:''}
  edit.value=-1
}
function ask() {
  if (!subject.value.trim() || !message.value.trim()) return
  emit('action','inquiry',{category:category.value,title:subject.value.trim(),body:message.value.trim(),
    product:topic.value?product.value:null,public:topic.value&&isPublic.value})
}
function favorite(i) {
  if (i === account.value.preferred_store_id) return
  account.value.favorites=account.value.favorites.includes(i)?account.value.favorites.filter(n=>n!==i):[...account.value.favorites,i]
}
</script>

<template>
  <p v-if="!sessionReady && page!=='고객센터'" role="status">회원 정보를 확인하고 있어요.</p>
  <section v-else-if="page==='로그인'" class="acLogin">
    <form v-if="!user" @submit.prevent="signIn">
      <label>이메일<input type="email" autocomplete="username" v-model="email" required maxlength="254" placeholder="이메일 주소를 입력해 주세요"></label>
      <label>비밀번호<input type="password" autocomplete="current-password" v-model="password" required maxlength="128" placeholder="비밀번호"></label>
      <p class="hint">신규 가입 비밀번호는 영문·특수문자 포함 8자 이상입니다.</p>
      <p v-if="error" role="alert">{{error}}</p>
      <button class="primary" :disabled="busy">{{busy?'로그인 중…':'로그인'}}</button>
      <button class="acBtn full" type="button" @click="$emit('go','회원가입')">이메일로 회원가입</button>
    </form>
    <button v-else class="primary" @click="$emit('go','마이페이지')">마이페이지로 이동</button>
  </section>
  <section v-else-if="page==='고객센터'" class="acSupport">
    <div class="acHero"><div><h3>무엇을 도와드릴까요?</h3>
      <input type="search" aria-label="자주 묻는 질문 검색" placeholder="주문, 배송, 반품 등으로 검색" maxlength="100" v-model="filter"></div>
      <div class="acFilters"><button @click="$emit('go','1:1 문의내역')">1:1 문의</button>
      <button @click="$emit('go','상품 Q&A 내역')">상품 Q&A</button></div>
    </div>
    <h3>자주 묻는 질문</h3>
    <details v-for="[q,a] in faq" :key="q">
      <summary>{{q}}</summary><p>{{a}}</p>
    </details>
    <p v-if="searchingFaq" role="status">질문을 검색하고 있어요.</p>
    <p v-else-if="faqFailed" role="alert">질문 검색에 실패했어요. <button class="acBtn" @click="retryFaq">다시 시도</button></p>
    <p v-else-if="!faq.length">일치하는 질문이 없습니다.</p>
  </section>
  <section v-else class="account">
    <aside>
      <button class="acHead" @click="$emit('go','마이페이지')">마이페이지</button>
      <div v-for="(links,group) in sections" :key="group">
        <strong>{{group}}</strong>
        <button v-for="link in links" :key="link" :aria-current="link===page?'page':undefined" @click="$emit('go',link)">
          {{link}}{{link==='리뷰'?' ('+account.reviews.length+')':''}}
        </button>
      </div>
    </aside>
    <div class="acContent">
      <div v-if="page==='마이페이지'" class="acHero">
        <div><h3>{{user?(account.name||user.email.split('@')[0])+'님, 반가워요':'엄니도영에 오신 걸 환영해요'}}</h3>
          <button @click="$emit('go',user?'회원정보 수정':'로그인')">{{user?'회원정보 수정':'로그인하고 내 정보 확인하기'}} <Icon name="next"/></button></div>
        <div class="acMetrics"><button v-for="[link,n] in metrics" :key="link" @click="$emit('go',link)"><b>{{n}}</b>{{link}}</button></div>
      </div>
      <h3 class="acTitle">{{page==='마이페이지'?'최근 주문':page}} {{page==='리뷰'?'('+account.reviews.length+')':''}}</h3>
      <p v-if="error" role="alert">{{error}}</p>
      <template v-if="page==='주문 상세'">
        <p v-if="!sessionReady" role="status">주문 내역을 불러오는 중이에요.</p>
        <OrderDetail v-else-if="selectedOrder" :key="selectedOrder.id" :order="selectedOrder" :account="account" :busy="busy" :save-review="saveReview" :review-product="reviewProduct"
          @product="$emit('product',$event)" @action="(...args)=>$emit('action',...args)" @back="$emit('go',backToList)" @ask="$emit('go','1:1 문의내역')" />
        <div v-else class="acEmpty">조회할 수 있는 주문이 없어요.
          <button class="acBtn" @click="$emit('go',user?backToList:'로그인')">{{user?'목록으로':'로그인'}}</button>
        </div>
      </template>
      <template v-else-if="!user && !['마이페이지','좋아요'].includes(page)">
        <div class="acEmpty">{{['주문/배송 조회','취소/반품/교환 내역'].includes(page)?'로그인 후 주문 내역을 확인할 수 있어요.':'로그인 후 이용할 수 있어요.'}}<button class="primary" @click="$emit('go','로그인')">로그인</button></div>
      </template>
      <template v-else-if="page==='마이페이지'">
        <OrderHistory :page="page" :orders="orders.slice(0,3)"
          @detail="(...args)=>$emit('detail',...args)" />
        <button class="acBtn" @click="$emit('go','주문/배송 조회')">주문 전체보기</button>
        <h3 class="acTitle">자주 찾는 서비스</h3>
        <div class="acShortcuts"><button v-for="link in ['배송지','관심 매장 관리','고객센터']" :key="link" @click="$emit('go',link)">{{link}} <Icon name="next"/></button></div>
      </template>
      <OrderHistory @detail="(...args)=>$emit('detail',...args)" v-else-if="sections.쇼핑활동.slice(0,2).includes(page)" :page="page" :orders="orders" />
      <template v-else-if="page==='좋아요'">
        <p class="acEmpty" v-if="!likes.length">좋아요를 누른 상품이 없어요.</p>
        <div class="acLine favoriteRow" v-for="id in likes.filter(id=>byId[id])" :key="id">
          <button class="favoriteProduct" @click="$emit('product',byId[id])"><span class="pack" :style="byId[id].photo"></span><span>{{byId[id].name}}</span></button>
          <button class="acBtn" @click="$emit('like',id)">삭제</button>
        </div>
      </template>
      <template v-else-if="page==='리뷰'">
        <p class="acEmpty" v-if="!account.reviews.length">배송 완료된 상품의 리뷰를 작성해 보세요.</p>
        <button class="acBtn" @click="$emit('go','주문/배송 조회')">구매 상품 보기</button>
        <label v-if="account.reviews.length" class="reviewSearch">내 리뷰 검색<input type="search" v-model="reviewQuery" placeholder="내 리뷰, 상품명, 주문번호 검색" aria-label="내 리뷰, 상품명, 주문번호 검색"></label>
        <p v-if="account.reviews.length && !visibleReviews.length" class="acEmpty">검색 결과가 없어요.</p>
        <article v-for="r in visibleReviews" :key="r.order+'-'+r.id" class="acRecord">
          <div class="reviewProductRow">
            <button v-if="byId[r.id]" class="reviewProductLink" @click="$emit('product',byId[r.id])">
              <span class="pack" :style="byId[r.id].photo"></span><b>{{byId[r.id].name}}</b>
            </button>
            <b v-else>상품 정보 없음</b>
          </div>
          <small>주문번호 {{reviewOrderNumber(r.order)}}</small>
          <ReviewStars :model-value="r.stars" />
          <template v-if="editingReview?.order===r.order && editingReview?.id===r.id">
            <ReviewForm :review="editingReview" :save="saveReview" :busy="busy" @close="editingReview=null" />
          </template>
          <template v-else>
            <p>{{r.body}}</p>
            <div class="acFilters">
              <button class="acBtn" :disabled="busy || !!editingReview" @click="deletingReview=null;editingReview={...r}">리뷰 수정</button>
              <button class="acBtn" :disabled="busy || !!editingReview" @click="deletingReview={order:r.order,id:r.id}">리뷰 삭제</button>
            </div>
            <div v-if="deletingReview?.order===r.order && deletingReview?.id===r.id" class="reviewDeleteConfirm" role="group" aria-label="리뷰 삭제 확인">
              <p>정말 삭제할까요?</p>
              <button class="acBtn" @click="deletingReview=null">취소</button>
              <button class="acBtn" :disabled="busy" @click="$emit('action','review',{...r,remove:true});deletingReview=null">삭제</button>
            </div>
          </template>
        </article>
      </template>
      <ProfileEditor v-else-if="page==='회원정보 수정'" :account="account" :busy="busy" @action="(...args)=>$emit('action',...args)" />
      <template v-else-if="page==='배송지'">
        <div v-for="(a,i) in account.addresses" :key="i" class="acRecord">
          <b>{{i===0?'기본 배송지 · ':''}}{{a.recipient}}</b><p>({{a.zip}}) {{a.street}} {{a.detail}}</p>
          <div class="acFilters" v-if="edit<0">
            <button v-if="i" @click="account.addresses.unshift(...account.addresses.splice(i,1))">기본으로</button>
            <button @click="address={...a};edit=i">수정</button><button @click="account.addresses.splice(i,1)">삭제</button>
          </div>
        </div>
        <h4>내 배송지 추가</h4>
        <form @submit.prevent="addAddress">
          <label>받는 분<input v-model="address.recipient" maxlength="30" required></label>
          <AddressLookup auto-open @select="data=>{address.zip=data.zonecode;address.street=data.address;address.detail=''}" />
          <label>우편번호<input v-model="address.zip" pattern="[0-9]{5}" maxlength="5" inputmode="numeric" required></label>
          <label>기본주소<input v-model="address.street" maxlength="120" required></label>
          <label>상세주소<input v-model="address.detail" maxlength="100"></label>
          <button class="primary">{{edit<0?'내 배송지 추가':'배송지 수정 완료'}}</button>
        </form>
      </template>
      <template v-else-if="page==='관심 매장 관리'">
        <p>기본 관심 매장 · {{stores[account.preferred_store_id]||'미지정'}} <button class="acBtn" @click="$emit('go','회원정보 수정')">변경</button></p>
        <div class="areaTabs"><button v-for="(items,r) in regionalStores" :key="r" :aria-pressed="region===r" @click="region=r;city='';filter='';maxStores=50">{{r}} <small>{{items.length}}</small></button></div>
        <label v-if="region==='경기'">시 선택<select v-model="city" @change="maxStores=50">
          <option value="">전체 시</option><option v-for="v in gyeonggiCities" :key="v">{{v}}</option>
        </select></label>
        <input v-if="region" type="search" v-model="filter" maxlength="100" placeholder="지역, 매장명 또는 ST 코드로 검색">
        <p v-if="searchingStores" role="status">매장을 검색하고 있어요.</p>
        <p v-else-if="storesFailed" role="alert">매장 검색에 실패했어요. <button class="acBtn" @click="retryStores">다시 시도</button></p>
        <p v-else-if="region&&!matching.length">해당 권역에 일치하는 매장이 없어요.</p>
        <div class="acLine" v-for="{name:v,i,code} in filter.trim() ? matching : matching.slice(0,maxStores)" :key="i">
          <button :disabled="i===account.preferred_store_id" :aria-pressed="account.favorites.includes(i)" @click="favorite(i)">{{v}} · {{code}}</button>
          <button class="acBtn" :disabled="i===account.preferred_store_id" :aria-pressed="account.favorites.includes(i)" @click="favorite(i)">{{i===account.preferred_store_id?'기본 매장':account.favorites.includes(i)?'관심 해제':'관심 등록'}}</button>
        </div>
        <button v-if="moreStores && !searchingStores && !storesFailed" class="acBtn" @click="loadStores">매장 더 보기</button>
        <button v-else-if="!filter.trim() && matching.length>maxStores" class="acBtn" @click="maxStores+=50">매장 더 보기</button>
      </template>
      <template v-else-if="page==='개인정보 이용·제공 내역'">
        <p>회원 서비스에서 기록된 처리 내역입니다. 외부 제공 내역 조회는 지원하지 않습니다.</p>
        <div class="acLine" v-for="(a,i) in account.activity" :key="i">{{a.event}}<span>{{a.date}}</span></div>
      </template>
      <form v-else-if="page==='회원탈퇴'" @submit.prevent="$emit('withdraw',password);password=''">
        <p>탈퇴하면 계정과 회원 데이터가 삭제되며 복구할 수 없습니다.</p>
        <p>배송이 끝나지 않았거나 반품·교환을 처리 중인 주문이 있으면 탈퇴할 수 없습니다.</p>
        <label>현재 비밀번호<input type="password" autocomplete="current-password" required v-model="password"></label>
        <label><input type="checkbox" v-model="confirmed" required> 데이터 삭제에 동의합니다.</label>
        <button class="primary" :disabled="!confirmed||busy">회원탈퇴</button>
      </form>
      <template v-else-if="page==='1:1 문의내역' || topic">
        <form @submit.prevent="ask">
          <label>문의 유형<select required v-model="category">
            <option disabled value="">문의 유형을 선택해 주세요</option>
            <option v-for="v in topic?['상품 정보','사용법','성분','재입고','옵션','기타']:['주문','배송','취소','반품','교환','회원','기타']" :key="v">{{v}}</option>
          </select></label>
          <template v-if="topic">
            <label>문의 상품<input type="search" v-model="term" maxlength="150" @input="product=null" placeholder="브랜드 또는 상품명 두 글자 이상 입력"></label>
            <div class="suggestions" v-if="!product && term.trim().length>=2">
              <button type="button" v-for="p in results" :key="p.id" @click="product=p.id;term=p.name"><span class="pack" :style="p.photo"></span>{{p.name}}</button>
              <p v-if="searchingProducts" role="status">상품을 검색하고 있어요.</p>
              <p v-else-if="productsFailed" role="alert">상품 검색에 실패했어요. <button type="button" class="acBtn" @click="retryProducts">다시 시도</button></p>
              <p v-else-if="!results.length">일치하는 상품이 없어요.</p>
              <button v-if="moreProducts && !searchingProducts && !productsFailed" type="button" class="acBtn" @click="loadProducts">상품 더 보기</button>
            </div>
            <p v-if="product">선택 상품 · {{byId[product].name}}</p>
          </template>
          <label>제목<input v-model="subject" required maxlength="80"></label>
          <label>문의 내용<textarea v-model="message" required maxlength="1000" placeholder="비밀번호 등 민감한 정보는 입력하지 마세요."></textarea></label>
          <label v-if="topic" class="publicChoice"><input type="checkbox" v-model="isPublic">
            다른 고객에게 공개 <small>상품 상세 Q&amp;A에 제목·내용·답변이 표시되고, 작성자는 이메일 아이디를 최대 두 글자까지 표시합니다.</small></label>
          <button class="primary" :disabled="busy || !category || (topic&&!product) || !subject.trim()||!message.trim()">문의 등록</button>
        </form>
        <h4>문의 {{questions.length}}건</h4>
        <details v-for="(q,i) in questions" :key="i">
          <summary>{{q.category?'['+q.category+'] ':''}}{{q.title}} · {{q.answer?'답변 완료':'접수'}}{{topic?(q.public?' · 공개':' · 비공개'):''}} · {{q.date.slice(0,10).replaceAll('-','.')}}</summary>
          <b v-if="topic">{{byId[q.product].name}}</b><p>{{q.body}}</p><p v-if="q.answer" class="qAnswer"><b>답변{{q.answered?' · '+koreaDay(q.answered):''}}</b>{{q.answer}}</p>
        </details>
      </template>
    </div>
  </section>
</template>
