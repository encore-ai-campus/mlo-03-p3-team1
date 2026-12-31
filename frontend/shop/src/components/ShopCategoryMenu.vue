<script setup>
import { ref } from 'vue'
import Icon from './ShopIcon.vue'
import { categories } from '../services/catalog'

defineProps({ rail: Boolean })
defineEmits(['browse'])

const activeIndex = ref(-1)

function showChildren(index, event) {
  if (event.pointerType === 'mouse' || event.target.matches(':focus-visible')) {
    activeIndex.value = index
  }
}

function clearChildren(event) {
  if (!event.currentTarget.contains(event.relatedTarget)) activeIndex.value = -1
}

function leaveWithPointer(event) {
  if (event.pointerType === 'mouse' && !event.currentTarget.querySelector(':focus-visible')) {
    activeIndex.value = -1
  }
}
</script>

<template>
  <section class="categoryMenu" :class="{ categoryRail: rail }" aria-label="상품 카테고리"
    @pointerleave="leaveWithPointer" @focusout="clearChildren">
    <ul class="categoryGroups">
      <li v-for="(category, index) in categories" :key="category.id"
        @pointerenter="showChildren(index, $event)">
        <div class="categoryRow" :class="{ current: activeIndex === index }">
          <button type="button" class="categoryName" @focus="showChildren(index, $event)"
            @click="$emit('browse', category.name, index)">
            {{ category.name }}
          </button>
          <button v-if="category.subs.length" type="button" class="categoryExpand"
            :aria-label="category.name + ' 하위 카테고리'"
            :aria-expanded="activeIndex === index" :aria-controls="'shop-category-' + category.id"
            @click="activeIndex = activeIndex === index ? -1 : index">
            <Icon name="next" />
          </button>
        </div>
        <ul v-if="category.subs.length" v-show="activeIndex === index" :id="'shop-category-' + category.id"
          class="categoryChildren" :aria-label="category.name + ' 하위 카테고리'">
          <li v-for="child in category.subs" :key="child">
            <button type="button" @click="$emit('browse', category.name, index, child)">{{ child }}</button>
          </li>
        </ul>
      </li>
    </ul>
  </section>
</template>
