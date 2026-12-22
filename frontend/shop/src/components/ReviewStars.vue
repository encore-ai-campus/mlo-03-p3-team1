<script setup>
import { ref } from 'vue'

defineProps({ modelValue: Number, editable: Boolean, disabled: Boolean })
defineEmits(['update:modelValue'])
const preview = ref(0)
</script>

<template>
  <div class="reviewStars" :role="editable ? 'radiogroup' : 'img'"
    :aria-label="editable ? '별점' : `5점 만점에 ${modelValue}점`" @mouseleave="preview = 0">
    <template v-for="score in 5" :key="score">
      <label v-if="editable" @pointerenter="event => { if (event.pointerType === 'mouse') preview = score }">
        <input type="radio" name="stars" :value="score" :aria-label="score + '점'"
          :checked="modelValue === score" :disabled="disabled" @change="preview = 0; $emit('update:modelValue', score)">
        <span aria-hidden="true" :class="{ filled: score <= (preview || modelValue) }">★</span>
      </label>
      <span v-else aria-hidden="true" :class="{ filled: score <= modelValue }">★</span>
    </template>
    <b aria-hidden="true">{{ modelValue }}점</b>
  </div>
</template>

<style scoped>
.reviewStars {
  display: flex;
  align-items: center;
  gap: 2px;
  margin: 7px 0;
  color: #dbe0de;
  font-size: 20px;
  line-height: 1;
}
.reviewStars .filled { color: #ff781f; }
.reviewStars b { font-size: 14px; margin-left: 6px; color: #39453f; }
.shop .reviewStars label { position: relative; cursor: pointer; padding: 4px 2px; margin: 0; font-size: 28px; }
.shop .reviewStars input { position: absolute; inset: 0; height: 100%; opacity: 0; margin: 0; cursor: pointer; }
.reviewStars input:focus-visible + span { outline: 2px solid #008566; outline-offset: 2px; }
</style>
