<script setup>
import {onMounted,ref} from 'vue'
const props=defineProps({autoOpen:{type:Boolean,default:false}})
const emit=defineEmits(['select'])
const loading=ref(false), searching=ref(false), failed=ref(false), finder=ref()
async function findAddress() {
  if (loading.value) return
  failed.value=false
  searching.value = loading.value = true
  const container = finder.value
  container.replaceChildren()
  try {
    if (!window.kakao?.Postcode && !window.daum?.Postcode) await new Promise((resolve,reject)=>{
      const script=document.createElement('script')
      const timeout=setTimeout(reject,10000)
      script.src='https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js'
      script.onload=()=>{clearTimeout(timeout);resolve()}
      script.onerror=()=>{clearTimeout(timeout);reject()}
      document.head.appendChild(script)
    })
    if (!searching.value || finder.value!==container) return
    new (window.kakao?.Postcode || window.daum.Postcode)({
      width:'100%',height:'100%',
      oncomplete(data){
        if(!searching.value || finder.value!==container) return
        searching.value=false
        emit('select',data)
      }
    }).embed(container)
  } catch {
    if(finder.value===container){
      searching.value=false
      failed.value=true
    }
  } finally { loading.value=false }
}
onMounted(()=>{if(props.autoOpen)findAddress()})
</script>
<template>
  <button type="button" class="acBtn" @click="searching?searching=false:findAddress()">{{searching?'검색 닫기':'다음 주소 검색'}}</button>
  <div v-show="searching"><p v-if="loading">불러오는 중…</p><div ref="finder" class="postcodeBox"></div></div>
  <p v-if="failed">주소 서비스에 연결되지 않았어요. 직접 입력해 주세요.</p>
</template>
