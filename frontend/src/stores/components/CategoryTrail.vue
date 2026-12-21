<script setup>
import Icon from './ShopIcon.vue'
import {computed,ref} from 'vue'
import {categories} from '../services/catalog'
const props=defineProps({group:Number,sub:String})
const emit=defineEmits(['browse'])
const open=ref('')
const groupName=computed(()=>categories[props.group]?.name)
function select(i,v=''){
  open.value=''
  emit('browse',categories[i].name,i,v)
}
</script>
<template>
  <span class="trail" @keydown.esc="open=''" @mouseleave="open=''" @focusout="e=>{if(!e.currentTarget.contains(e.relatedTarget))open=''}">
    <span class="trailLevel">
      <button @click="open=open==='group'?'':'group'" :aria-expanded="open==='group'">{{groupName}}<Icon name="down" /></button>
      <span v-if="open==='group'" class="trailMenu">
        <button v-for="(c,i) in categories" :key="c.id" @click="select(i)">{{c.name}}</button>
      </span>
    </span>
    <Icon name="next" />
    <span class="trailLevel">
      <button @click="open=open==='sub'?'':'sub'" :aria-expanded="open==='sub'">{{sub||'전체'}}<Icon name="down" /></button>
      <span v-if="open==='sub'" class="trailMenu">
        <button v-for="v in ['',...categories[group].subs]" :key="v" @click="select(group,v)">{{v||'전체'}}</button>
      </span>
    </span>
  </span>
</template>
