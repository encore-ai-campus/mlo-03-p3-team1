<script setup>
import { computed, ref } from 'vue'
import { products, byId, stores, storeList, quantity } from '../services/catalog'
import { sections, faq, orderStatus } from '../services/account'
import OrderHistory from './OrderHistory.vue'
import Icon from '../components/ShopIcon.vue'
import '../styles/account.css'

const props = defineProps({
  page: String, account: Object, orders: Array, likes: Array, count: Number,
  store: Number, current: Object, user: Object, busy: Boolean, error: String,
})
const emit = defineEmits(['go','product','store','login','withdraw','like','action'])
const account = computed(()=>props.account)
const name = ref(account.value.name)
const email = ref('')
const password = ref('')
const message = ref('')
const subject = ref('')
const filter = ref('')
const product = ref(props.current.id)
const address = ref({ recipient:'', zip:'', street:'', detail:'' })
const edit = ref(-1)
const confirmed = ref(false)

const maxStores=ref(50)
const matching=computed(()=>storeList.filter(b=>(b.name+b.code).toLowerCase().replaceAll(' ','').includes(filter.value.trim().toLowerCase().replaceAll(' ','')))
  .sort((a,b)=>Number(account.value.favorites.includes(b.i))-Number(account.value.favorites.includes(a.i))) )
const topic = computed(() => props.page === '상품 Q&A 내역')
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
  emit('action','inquiry',{title:subject.value.trim(),body:message.value.trim(),product:topic.value?product.value:null})
  subject.value=message.value=''
}
function favorite(i) {
  account.value.favorites=account.value.favorites.includes(i)?account.value.favorites.filter(n=>n!==i):[...account.value.favorites,i]
}
</script>

<template>
  <section v-if="page==='로그인'" class="acLogin">
    <form v-if="!user" @submit.prevent="signIn">
      <label>이메일<input type="email" autocomplete="username" v-model="email" required maxlength="254" placeholder="이메일 주소를 입력해 주세요"></label>
      <label>비밀번호<input type="password" autocomplete="current-password" v-model="password" required maxlength="128" placeholder="비밀번호"></label>
      <p v-if="error" role="alert">{{error}}</p>
      <button class="primary" :disabled="busy">{{busy?'로그인 중…':'로그인'}}</button>
      <button class="acBtn full" type="button" @click="$emit('go','회원가입')">이메일로 회원가입</button>
    </form>
    <button v-else class="primary" @click="$emit('go','마이페이지')">마이페이지로 이동</button>
  </section>
  <section v-else-if="page==='고객센터'" class="acSupport">
    <div class="acHero"><div><h3>무엇을 도와드릴까요?</h3>
      <input type="search" aria-label="자주 묻는 질문 검색" placeholder="주문, 배송, 반품 등으로 검색" v-model="filter"></div>
      <div class="acFilters"><button @click="$emit('go','1:1 문의내역')">1:1 문의</button>
      <button @click="$emit('go','상품 Q&A 내역')">상품 Q&A</button></div>
    </div>
    <h3>자주 묻는 질문</h3>
    <details v-for="[q,a] in faq.filter(row=>row.join(' ').includes(filter.trim()))" :key="q">
      <summary>{{q}}</summary><p>{{a}}</p>
    </details>
    <p v-if="!faq.some(row=>row.join(' ').includes(filter.trim()))">일치하는 질문이 없습니다.</p>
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
      <template v-if="!user && !['마이페이지','좋아요','주문/배송 조회','취소/반품/교환 내역','거래증빙서류 확인'].includes(page)">
        <div class="acEmpty">로그인 후 이용할 수 있어요.<button class="primary" @click="$emit('go','로그인')">로그인</button></div>
      </template>
      <template v-else-if="page==='마이페이지'">
        <p class="acEmpty" v-if="!orders.length">최근 주문이 없어요.</p>
        <button class="row store" v-for="o in orders.slice(0,3)" :key="o.id||o.date" @click="$emit('go','주문/배송 조회')">{{o.date}} · {{byId[Object.keys(o.items)[0]].name}} <b>{{orderStatus(o)}}</b></button>
        <button class="acBtn" @click="$emit('go','주문/배송 조회')">주문 전체보기</button>
        <h3 class="acTitle">자주 찾는 서비스</h3>
        <div class="acShortcuts"><button v-for="link in ['배송지','관심 매장 관리','재입고 알림','고객센터']" :key="link" @click="$emit('go',link)">{{link}} <Icon name="next"/></button></div>
      </template>
      <OrderHistory @action="(...args)=>$emit('action',...args)" v-else-if="sections.쇼핑활동.slice(0,3).includes(page)" :page="page" :orders="orders" :account="account" @product="$emit('product',$event)"/>
      <template v-else-if="page==='좋아요'">
        <p class="acEmpty" v-if="!likes.length">좋아요를 누른 상품이 없어요.</p>
        <div class="acLine" v-for="id in likes" :key="id">
          <button @click="$emit('product',byId[id])"><span class="pack" :style="byId[id].photo"></span>{{byId[id].name}}</button>
          <button class="acBtn" @click="$emit('like',id)">삭제</button>
        </div>
      </template>
      <template v-else-if="page==='리뷰'">
        <p class="acEmpty" v-if="!account.reviews.length">배송 완료된 상품의 리뷰를 작성해 보세요.</p>
        <button class="acBtn" @click="$emit('go','주문/배송 조회')">구매 상품 보기</button>
        <article v-for="(r,i) in account.reviews" :key="r.order+r.id" class="acRecord">
          <b>{{byId[r.id].name}} · {{r.stars}}점</b><p>{{r.body}}</p>
          <button class="acBtn" @click="$emit('action','review',{...r,remove:true})">리뷰 삭제</button>
        </article>
      </template>
      <template v-else-if="page==='재입고 알림'">
        <p v-if="!account.alerts.length" class="acEmpty">매장 품절 상품의 상세 페이지에서 신청할 수 있어요.</p>
        <div v-for="(a,i) in account.alerts" :key="a.id+'-'+a.store" class="acLine">
          <button @click="$emit('product',byId[a.id])">{{byId[a.id].name}} · {{stores[a.store]}}</button>
          <b>{{quantity(a.id,a.store)?'입고됨':'입고 대기'}}</b>
          <button class="acBtn" @click="account.alerts.splice(i,1)">신청 취소</button>
        </div>
      </template>
      <form v-else-if="page==='회원정보 수정'" @submit.prevent="account.name=name.trim()">
        <label>가입 이메일<input readonly :value="user.email"></label>
        <label>닉네임<input v-model="name" required maxlength="24"></label>
        <button class="primary" :disabled="!name.trim()||busy">변경사항 저장</button>
      </form>
      <template v-else-if="page==='배송지'">
        <div v-for="(a,i) in account.addresses" :key="i" class="acRecord">
          <b>{{i===0?'기본 배송지 · ':''}}{{a.recipient}}</b><p>({{a.zip}}) {{a.street}} {{a.detail}}</p>
          <div class="acFilters" v-if="edit<0">
            <button v-if="i" @click="account.addresses.unshift(...account.addresses.splice(i,1))">기본으로</button>
            <button @click="address={...a};edit=i">수정</button><button @click="account.addresses.splice(i,1)">삭제</button>
          </div>
        </div>
        <form @submit.prevent="addAddress">
          <label>받는 분<input v-model="address.recipient" maxlength="30" required></label>
          <label>우편번호<input v-model="address.zip" pattern="[0-9]{5}" maxlength="5" inputmode="numeric" required></label>
          <label>기본주소<input v-model="address.street" maxlength="120" required></label>
          <label>상세주소<input v-model="address.detail" maxlength="100"></label>
          <button class="primary">{{edit<0?'배송지 추가':'배송지 수정 완료'}}</button>
        </form>
      </template>
      <template v-else-if="page==='관심 매장 관리'">
        <input type="search" v-model="filter" placeholder="지역, 매장명 또는 ST 코드로 검색">
        <div class="acLine" v-for="{name:v,i,code} in matching.slice(0,maxStores)" :key="i">
          <button @click="$emit('store',i)">{{v}} · {{code}} {{i===store?'· 선택됨':''}}</button>
          <button class="acBtn" :aria-pressed="account.favorites.includes(i)" @click="favorite(i)">{{account.favorites.includes(i)?'관심 해제':'관심 등록'}}</button>
        </div>
        <button v-if="matching.length>maxStores" class="acBtn" @click="maxStores+=50">매장 더 보기</button>
      </template>
      <template v-else-if="page==='개인정보 이용·제공 내역'">
        <p>회원 서비스에서 기록된 처리 내역입니다. 외부 제공 내역 조회는 지원하지 않습니다.</p>
        <div class="acLine" v-for="(a,i) in account.activity" :key="i">{{a.event}}<span>{{a.date}}</span></div>
      </template>
      <form v-else-if="page==='회원탈퇴'" @submit.prevent="$emit('withdraw',password);password=''">
        <p>탈퇴하면 계정과 회원 데이터가 삭제되며 복구할 수 없습니다.</p>
        <label>현재 비밀번호<input type="password" autocomplete="current-password" required v-model="password"></label>
        <label><input type="checkbox" v-model="confirmed" required> 데이터 삭제에 동의합니다.</label>
        <button class="primary" :disabled="!confirmed||busy">회원탈퇴</button>
      </form>
      <template v-else-if="page==='1:1 문의내역' || topic">
        <form @submit.prevent="ask">
          <label v-if="topic">상품<select v-model="product"><option v-for="p in products" :key="p.id" :value="p.id">{{p.brand}} {{p.name}}</option></select></label>
          <label>제목<input v-model="subject" required maxlength="80"></label>
          <label>문의 내용<textarea v-model="message" required maxlength="1000" placeholder="비밀번호 등 민감한 정보는 입력하지 마세요."></textarea></label>
          <button class="primary" :disabled="!subject.trim()||!message.trim()">문의 등록</button>
        </form>
        <h4>문의 {{questions.length}}건</h4>
        <details v-for="(q,i) in questions" :key="i">
          <summary>{{q.title}} · {{q.answer?'답변 완료':'접수'}} · {{q.date}}</summary>
          <b v-if="topic">{{byId[q.product].name}}</b><p>{{q.body}}</p><p v-if="q.answer">{{q.answer}}</p>
        </details>
      </template>
    </div>
  </section>
</template>
