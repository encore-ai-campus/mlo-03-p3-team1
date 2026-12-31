<script setup>
import { computed } from 'vue'
import Icon from './ShopIcon.vue'

const props = defineProps({
  page: { type: Number, required: true },
  pageCount: { type: Number, required: true },
  busy: Boolean,
})
defineEmits(['select'])

const groupSize = 10
const first = computed(() => Math.floor((props.page - 1) / groupSize) * groupSize + 1)
const lastInGroup = computed(() => Math.min(first.value + groupSize - 1, props.pageCount - 1))
const pages = computed(() => Array.from({ length: lastInGroup.value - first.value + 1 }, (_, index) => first.value + index))
</script>

<template>
  <nav class="productPagination" aria-label="상품 목록 페이지">
    <button v-if="first > 1" type="button" class="pageJump" aria-label="이전 페이지 묶음" :disabled="busy"
      @click="$emit('select', first - groupSize)">
      <Icon name="prev" /><Icon name="prev" />
    </button>
    <button v-if="page > 1" type="button" aria-label="이전 페이지" :disabled="busy"
      @click="$emit('select', page - 1)">
      <Icon name="prev" />
    </button>
    <button v-for="number in pages" :key="number" type="button" :aria-label="number + '페이지'"
      :aria-current="number === page ? 'page' : undefined" :disabled="busy"
      @click="$emit('select', number)">
      {{ number }}
    </button>
    <div class="pageForward">
      <template v-if="pageCount > 1">
        <button type="button" aria-label="다음 페이지" :disabled="busy || page === pageCount"
          @click="$emit('select', page + 1)">
          <Icon name="next" />
        </button>
        <button type="button" class="pageJump" aria-label="다음 페이지 묶음" :disabled="busy || first + groupSize > pageCount"
          @click="$emit('select', first + groupSize)">
          <Icon name="next" /><Icon name="next" />
        </button>
      </template>
      <button type="button" class="lastPage" :aria-label="'마지막 페이지, ' + pageCount + '페이지'"
        :aria-current="page === pageCount ? 'page' : undefined" :disabled="busy"
        @click="$emit('select', pageCount)">
        {{ pageCount }}
      </button>
    </div>
  </nav>
</template>
