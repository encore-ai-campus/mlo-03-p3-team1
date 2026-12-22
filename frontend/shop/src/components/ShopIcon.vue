<script setup>
defineProps({name:String})
const paths = {
  search:'M20.8 20.8l-5-5 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
  pin:'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 0 1 16 0 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  heart:'M20.7 5.7A5.6 5.6 0 0 0 12 6.9 5.6 5.6 0 0 0 3.3 5.7C-1 10.5 5 16 12 21c7-5 13-10.5 8.7-15.3Z',
  bag:'M4 7h16l1 14H3L4 7zM8 9V6a4 4 0 0 1 8 0v3',
  join:'M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 21c0-9 14-9 14 0M16 10h7M19.5 6.5v7',
  user:'M16.5 7a4.5 4.5 0 1 1-9 0 4.5 4.5 0 1 1 9 0M3.5 21c0-9 17-9 17 0',
  menu:'M3 5h18M3 12h18M3 19h18',
  down:'M6 9l6 6 6-6',
  close:'M5 5l14 14M19 5L5 19',next:'M9 5l7 7-7 7',prev:'M15 5l-7 7 7 7',
  arrow:'M3 12h17M14 6l6 6-6 6', plus:'M5 12h14M12 5v14',minus:'M5 12h14'
}
</script>
<template>
  <svg aria-hidden="true" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="paths[name]"/></svg>
</template>
