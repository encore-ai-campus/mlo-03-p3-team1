<script setup>
import { computed, ref } from 'vue'
import ReviewStars from './ReviewStars.vue'

const props = defineProps({ review: Object, busy: Boolean, save: Function })
const emit = defineEmits(['close'])
const stars = ref(props.review.stars ?? 5)
const body = ref(props.review.body ?? '')
const editing = props.review.body != null
const saving = ref(false)
const failure = ref(false)
const unchanged = computed(() => stars.value === props.review.stars && body.value.trim() === props.review.body)

async function submit() {
  if (saving.value || props.busy || !body.value.trim() || unchanged.value) return
  saving.value = true
  failure.value = false
  try {
    const { order, id } = props.review
    const saved = await props.save({ order, id, stars: stars.value, body: body.value.trim(), edit: editing })
    if (saved) emit('close')
    else failure.value = true
  } catch {
    failure.value = true
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form class="reviewForm" @submit.prevent="submit">
    <p v-if="failure" role="alert">리뷰를 저장하지 못했어요. 입력한 내용을 확인하고 다시 시도해 주세요.</p>
    <ReviewStars editable v-model="stars" :disabled="busy || saving" />
    <textarea v-model="body" aria-label="리뷰 내용" required maxlength="500" :disabled="busy || saving"
      placeholder="사용 후기를 남겨주세요"></textarea>
    <div class="acFilters">
      <button type="button" :disabled="busy || saving" @click="emit('close')">취소</button>
      <button type="submit" :disabled="busy || saving || !body.trim() || unchanged">
        {{ editing ? '수정 저장' : '리뷰 등록' }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.shop .reviewForm button[type=submit] { background: #008566; color: white; border-color: #008566; }
</style>
