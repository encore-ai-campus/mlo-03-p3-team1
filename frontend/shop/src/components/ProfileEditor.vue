<script setup>
import {ref,watch,onMounted} from 'vue'
import {stores,gyeonggiCities} from '../services/catalog'
import {regionFor,regionalStores,locateStore} from '../services/regions'
import {validNewPassword} from '../services/password'

const props=defineProps({account:Object,busy:Boolean})
const emit=defineEmits(['action'])
const profile=ref({})
const region=ref('')
const city=ref('')
function currentCity(id){
  return regionalStores['경기'].find(b=>b.i===id)?.city||''
}
const locationStatus=ref('')
const current=ref(''), next=ref(''), confirm=ref('')
const passwordError=ref('')
const locating=ref(false)
const auto=ref(false)
watch(()=>props.account,a=>{
  const {name,age,gender,preferred_store_id}=a
  profile.value={name,age,gender,preferred_store_id}
  region.value=regionFor(preferred_store_id)
  city.value=currentCity(preferred_store_id)
},{immediate:true})
async function locate(){
  locating.value=true
  locationStatus.value=''
  try{
    const id=await locateStore()
    if(!id)throw Error()
    region.value=regionFor(id)
    city.value=currentCity(id)
    profile.value.preferred_store_id=id
    locationStatus.value='IP 기반으로 추천한 매장이에요. 실제 현재 위치와 다를 수 있으니 매장을 확인한 뒤 저장해 주세요.'

  }catch(error){
    locationStatus.value=/[가-힣]/.test(error.message)?error.message:'위치를 확인하지 못했어요. 권역과 매장을 직접 선택해 주세요.'
  }finally{locating.value=false}
}
onMounted(()=>{
  try{
    auto.value=localStorage.getItem('omni:region-auto:'+props.account.user_id)==='yes'
    if(!profile.value.preferred_store_id && auto.value)locate()
  } catch {}
})
function optIn(){
  try {localStorage.setItem('omni:region-auto:'+props.account.user_id,auto.value?'yes':'no')} catch {}
  if(auto.value)locate()
}
function save(){
  emit('action','profile',{...profile.value,age:profile.value.age||null})
}
function changePassword(){
  passwordError.value=''
  if(next.value!==confirm.value)return
  if(!validNewPassword(next.value)){
    passwordError.value='비밀번호는 영문과 특수문자를 포함해 8자 이상으로 입력해 주세요.'
    return
  }
  emit('action','password',{current:current.value,new_password:next.value},'로그인')
  next.value=confirm.value=current.value=''
}
</script>
<template>
  <form @submit.prevent="save" class="profileForm">
    <label>가입 이메일<input readonly :value="account.email"></label>
    <label>닉네임<input v-model.trim="profile.name" maxlength="24"></label>
    <div class="fieldPair">
      <label>나이 (선택)<input type="number" min="1" max="120" v-model.number="profile.age" placeholder="만 나이"></label>
      <label>성별 (선택)<select v-model="profile.gender"><option :value="null">선택 안 함</option>
        <option>여성</option><option>남성</option><option>기타</option></select></label>
    </div>
    <h4>기본 관심 매장</h4>
    <div class="fieldPair">
      <select aria-label="권역 선택" v-model="region" :disabled="locating" @change="city='';profile.preferred_store_id=null">
        <option value="">권역 선택</option><option v-for="(_,r) in regionalStores" :key="r">{{r}}</option>
      </select>
      <select v-if="region==='경기'" aria-label="시 선택" v-model="city" @change="profile.preferred_store_id=null">
        <option value="">전체 시</option><option v-for="v in gyeonggiCities" :key="v">{{v}}</option>
      </select>
      <select aria-label="기본 관심 매장" v-model="profile.preferred_store_id" :disabled="!region||locating">
        <option :value="null">선택 안 함</option>
        <option v-for="b in (regionalStores[region]||[]).filter(s=>!city||s.city===city)" :value="b.i" :key="b.i">{{stores[b.i]}} · {{b.code}}</option>
      </select>
    </div>
    <p class="hint">자동 선택 시 ipapi.co에 접속 IP가 전달됩니다. 대략적인 위치로 매장을 찾으며 위치 좌표는 저장하지 않습니다.</p>
    <label><input type="checkbox" v-model="auto" @change="optIn"> 이 기기에서 매장 미지정 시 자동 선택</label>
    <button type="button" class="acBtn" :disabled="locating" @click="locate">IP 위치로 가까운 매장 자동 선택</button>
    <p role="status" v-if="locationStatus">{{locationStatus}}</p>
    <button class="primary" :disabled="busy||locating">변경사항 저장</button>
  </form>
  <form @submit.prevent="changePassword" class="profileForm">
    <h3>비밀번호 변경</h3>
    <label>현재 비밀번호<input autocomplete="current-password" v-model="current" type="password" required maxlength="128"></label>
    <label>새 비밀번호<input autocomplete="new-password" v-model="next" type="password" required minlength="8" maxlength="128" placeholder="영문·특수문자 포함 8자 이상"></label>
    <label>새 비밀번호 확인<input autocomplete="new-password" v-model="confirm" type="password" required maxlength="128"></label>
    <p v-if="confirm && confirm!==next" role="alert">새 비밀번호가 일치하지 않아요.</p>
    <p v-if="passwordError" role="alert">{{passwordError}}</p>
    <p class="hint">변경하면 모든 기기에서 로그아웃됩니다.</p>
    <button class="primary" :disabled="busy||next!==confirm">비밀번호 변경</button>
  </form>
</template>
