<script setup>
import {computed,onMounted,ref} from 'vue'
import {products,byId} from '../services/catalog'
const props=defineProps({product:Object,account:Object})
defineEmits(['select'])
const popular=[...products].sort((a,b)=>b.reviews-a.reviews)
const related=computed(()=>popular.filter(p=>p.id!==props.product.id && p.paths.some(c=>c.group===props.product.group && c.sub===props.product.sub)).slice(0,12))
const peers=computed(()=>(props.account.age_picks||[]).map(id=>byId[id]).filter(p=>p && p.id!==props.product.id))
const fallback=computed(()=>{
  const n=props.account.age
  const pattern=!n?/.*/:n<20?/틴트|패치|클렌징/:n<30?/메이크업|립|마스크팩/:n<40?/세럼|에센스|선케어/:/보습|탄력|크림/
  const used=new Set(related.value.map(p=>p.id))
  return popular.filter(p=>!used.has(p.id)&&p.id!==props.product.id&&pattern.test(p.keywords)).slice(0,12)
})
const rows=computed(()=>[
  [props.product.sub+' 추천',related.value,''],
  [props.account.age?'비슷한 연령대 추천':'연령대별 추천', peers.value.length?peers.value:fallback.value,
    peers.value.length?'같은 연령대의 구매가 많은 상품이에요.':props.account.age?'구매 통계가 부족해 연령대에 맞는 인기 상품을 골랐어요.':'회원정보에서 나이를 선택하면 맞춤 추천을 받을 수 있어요. 지금은 인기 상품을 보여드려요.']
])
const railIndex=ref({})
function railStep(track){
  const card=track?.querySelector('button')
  return card?card.getBoundingClientRect().width+(parseFloat(getComputedStyle(track).columnGap)||0):0
}
function setRailPosition(track,index,count){
  if(track) track.style.transform=`translateX(${-(count+index)*railStep(track)}px)`
}
onMounted(()=>{
  document.querySelectorAll('.suggestCarousel').forEach(carousel=>{
    const section=carousel.closest('.suggestRail')
    const track=carousel.querySelector('.suggestTrack')
    const count=track?.querySelectorAll('button').length/3
    if(section&&track&&count) setRailPosition(track,0,count)
  })
})
function moveRail(event,key,count,direction){
  if(!count) return
  const track=event.currentTarget.parentElement.querySelector('.suggestTrack')
  if(!track) return
  const index=railIndex.value[key]||0
  const next=(index+direction+count)%count
  railIndex.value={...railIndex.value,[key]:next}
  setRailPosition(track,next,count)
}
</script>
<template>
  <section class="suggestRail" v-for="[title,items,hint] in rows" :key="title">
    <h3>{{title}}</h3><p v-if="hint">{{hint}}</p>
    <div class="suggestCarousel" :aria-label="title">
      <button v-if="items.length>1" class="suggestArrow" :aria-label="title+' 이전 상품'" @click="moveRail($event,title,items.length,-1)">‹</button>
      <div class="suggestViewport">
        <div class="suggestTrack">
          <button v-for="(p,index) in [...items,...items,...items]" :key="index" @click="$emit('select',p)">
            <span class="pack" :style="p.photo"></span><strong>{{p.brand}}</strong>
            <span class="railName">{{p.name}}</span><b>{{p.price.toLocaleString()}}원</b>
          </button>
        </div>
      </div>
      <button v-if="items.length>1" class="suggestArrow" :aria-label="title+' 다음 상품'" @click="moveRail($event,title,items.length,1)">›</button>
    </div>
  </section>
</template>
