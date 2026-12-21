<script setup>
import {ref} from 'vue'
defineEmits(['buy','cart'])
const open=ref(false)
</script>
<template>
  <div class="buyChoice" @mouseleave="open=false" @keydown.esc="open=false"
    @focusout="e=>{if(!e.currentTarget.contains(e.relatedTarget))open=false}">
    <button class="buyNow" :aria-expanded="open" @click="open=true" @pointerenter="e=>{if(e.pointerType==='mouse')open=true}">주문하기</button>
    <div class="buyMenu" v-if="open" @click="open=false">
      <button @click="$emit('buy')">이 상품만 주문</button>
      <button @click="$emit('cart')">장바구니로 이동</button>
    </div>
  </div>
</template>
