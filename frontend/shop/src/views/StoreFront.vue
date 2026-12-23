<script setup>
import {ref} from 'vue'
import BeautyShop from './BeautyShop.vue'
import {useRoute} from 'vue-router'
import {installCatalog, installStores} from '../services/catalog'
const route = useRoute()
const ready=ref(false), error=ref(false)
async function load(){
  error.value=false
  try {
    const url = route.query.page === '상품 상세' ? '/api/v1/user/products?detail=true' : '/api/v1/user/products'
    const response=await fetch(url,{cache:'no-store'})
    if (!response.ok) throw Error()
    const {data} = await response.json()
    installCatalog(data)
    if (data.stores) installStores(data.stores)
    ready.value=true
  } catch { error.value=true }
}
load()
</script>
<template>
  <BeautyShop v-if="ready"/>
  <main v-else class="shop" style="padding:12vh 5%;text-align:center" role="status">
    <h2>엄니도영</h2>
    <p v-if="error">상품을 불러오지 못했습니다. <button @click="load">다시 시도</button></p>
    <p v-else>상품을 불러오는 중입니다.</p>
  </main>
</template>
