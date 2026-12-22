<script setup>
import { computed, ref } from 'vue'
import KoreaShape from './KoreaShape.vue'
import { regionCenters } from './korea_shape'
import {
  BUDGET, LIMITS, clampField, initialPlan, isValidPeriod, regionColors, regionNames, slices, summarizePlan,
} from './plan_metrics'

const plan = ref(initialPlan())
let nextId = plan.value.length + 1

const result = computed(() => summarizePlan(plan.value))
const pie = computed(() => slices(result.value.byRegion, 'target'))
const donut = computed(() => slices(result.value.byRegion, 'cost'))
const bubbles = computed(() => {
  const top = Math.max(1, ...result.value.byRegion.map(r => r.target))
  return result.value.byRegion.map(r => {
    const [x, y] = regionCenters[r.region]
    return { ...r, x, y, r: 18 + Math.sqrt(r.target / top) * 34 }
  })
})
// 시상대는 2위 · 1위 · 3위 순서로 놓는다.
const podium = computed(() => [1, 0, 2].map(i => result.value.ranking[i] && { ...result.value.ranking[i], rank: i + 1 }).filter(Boolean))
const hasInvalid = computed(() => plan.value.some(r => !isValidPeriod(r)))

const won = v => v == null ? '—' : Math.round(v).toLocaleString('ko-KR')
const short = v => v >= 100_000_000 ? `${(v / 100_000_000).toFixed(2)}억` : `${Math.round(v / 10_000).toLocaleString('ko-KR')}만`
const months = Array.from({ length: 12 }, (_, i) => i + 1)

function setNumber(row, key, event) {
  row[key] = clampField(key, event.target.value)
  event.target.value = row[key] // 범위를 벗어난 입력은 보정된 값으로 다시 보여준다.
}
function addRow() {
  plan.value.push({ id: nextId++, name: '새 거점', region: regionNames[0], start: `${result.value.year}-07-01`, end: `${result.value.year}-09-30`, target: 10000, cost: 1000, score: 3 })
}
function removeRow(id) {
  plan.value = plan.value.filter(r => r.id !== id)
}
function reset() {
  plan.value = initialPlan()
  nextId = plan.value.length + 1
}
</script>

<template>
  <div class="dash plan">
    <p class="notice">
      {{ result.year }}년 거점 운영 계획입니다. 표의 칸을 눌러 값을 고치거나 행을 추가·삭제하면 아래 A~F 차트가 바로 다시 계산됩니다.
      <small>계획 값은 화면에서만 바뀌며 저장되지 않습니다.</small>
    </p>

    <div class="board two">
      <section class="panel">
        <div class="row pad">
          <h2>운영 계획 그리드 · {{ plan.length }}건</h2>
          <div class="row">
            <button type="button" @click="reset">초기값으로</button>
            <button type="button" class="primary" @click="addRow">+ 행 추가</button>
          </div>
        </div>
        <div class="scroll">
          <table class="plan-table">
            <thead>
              <tr>
                <th scope="col">No</th><th scope="col">① 거점명</th><th scope="col">② 권역</th>
                <th scope="col">③ 시작일</th><th scope="col">③ 종료일</th>
                <th scope="col">④ 목표 처리량 (개)</th><th scope="col">⑤ 개당 물류비 (원)</th>
                <th scope="col">⑥ 서비스 평가</th><th scope="col">삭제</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in plan" :key="row.id" :class="{ invalid: !isValidPeriod(row) }">
                <td>{{ i + 1 }}</td>
                <td><input v-model.trim="row.name" :aria-label="`${i + 1}행 거점명`" maxlength="30"></td>
                <td>
                  <select v-model="row.region" :aria-label="`${i + 1}행 권역`">
                    <option v-for="name in regionNames" :key="name" :value="name">{{ name }}</option>
                  </select>
                </td>
                <td><input v-model="row.start" type="date" :aria-label="`${i + 1}행 시작일`"></td>
                <td><input v-model="row.end" type="date" :aria-label="`${i + 1}행 종료일`" :aria-invalid="!isValidPeriod(row)"></td>
                <td><input type="number" :value="row.target" :min="LIMITS.target[0]" :max="LIMITS.target[1]" step="1000"
                  :aria-label="`${i + 1}행 목표 처리량`" @change="setNumber(row, 'target', $event)"></td>
                <td><input type="number" :value="row.cost" :min="LIMITS.cost[0]" :max="LIMITS.cost[1]" step="50"
                  :aria-label="`${i + 1}행 개당 물류비`" @change="setNumber(row, 'cost', $event)"></td>
                <td><input type="number" :value="row.score" :min="LIMITS.score[0]" :max="LIMITS.score[1]" step="1"
                  :aria-label="`${i + 1}행 서비스 평가`" @change="setNumber(row, 'score', $event)"></td>
                <td><button type="button" class="remove" :aria-label="`${i + 1}행 삭제`" @click="removeRow(row.id)">✕</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="hasInvalid" class="pad warn">기간이 비었거나 종료일이 시작일보다 빠른 행은 차트 A에서 빠집니다.</p>
      </section>

      <section class="panel pad card">
        <h2><b>C</b>물류비 예산 집행</h2>
        <small>④ 목표 처리량 × ⑤ 개당 물류비 합계를 예산 {{ won(BUDGET) }}원과 비교합니다.</small>
        <div class="budget">
          <div class="ring">
            <svg viewBox="0 0 120 120" role="img" :aria-label="`예산 대비 ${result.budgetRate.toFixed(1)}%`">
              <circle cx="60" cy="60" r="48" class="track"/>
              <circle cx="60" cy="60" r="48" class="value" :class="{ over: result.budgetRate > 100 }" pathLength="100"
                :stroke-dasharray="`${Math.min(100, result.budgetRate)} 100`" transform="rotate(-90 60 60)"/>
            </svg>
            <div><strong>{{ result.budgetRate.toFixed(1) }}<small>%</small></strong><span>예산 대비</span></div>
          </div>
          <div class="total">
            <span>예상 물류비 합계</span>
            <strong>{{ won(result.totalCost) }} <small>원</small></strong>
            <span>목표 처리량 {{ won(result.totalTarget) }}개</span>
          </div>
        </div>
        <div class="sub">
          <h3>평균 서비스 평가</h3>
          <div class="row start">
            <svg class="gauge" viewBox="0 0 160 90" role="img" :aria-label="`평균 서비스 평가 ${result.averageScore?.toFixed(1) ?? '없음'}점`">
              <path d="M15 80 A65 65 0 0 1 145 80" class="track"/>
              <path d="M15 80 A65 65 0 0 1 145 80" class="value" pathLength="100" :stroke-dasharray="`${(result.averageScore ?? 0) * 20} 100`"/>
              <text x="80" y="76" text-anchor="middle">{{ result.averageScore?.toFixed(1) ?? '—' }}</text>
            </svg>
            <small>5점 만점 · ⑥ 서비스 평가의 평균</small>
          </div>
        </div>
      </section>
    </div>

    <div class="charts">
      <section class="panel pad card">
        <h2><b>A</b>거점별 운영 기간</h2>
        <small>① 거점명, ③ 시작일·종료일 · {{ result.year }}년 (눈금: 월)</small>
        <div class="gantt">
          <div v-for="g in result.gantt" :key="g.id" class="gantt-row">
            <span>{{ g.name || '(이름 없음)' }}</span>
            <div class="track"><i :style="{ left: g.left + '%', width: g.width + '%', background: regionColors[g.region] }" :title="`${g.start} ~ ${g.end}`"></i></div>
          </div>
          <div class="gantt-row months"><span></span><div><small v-for="m in months" :key="m">{{ m }}</small></div></div>
        </div>
      </section>

      <section class="panel pad card">
        <h2><b>B</b>권역별 목표 처리량</h2>
        <small>② 권역, ④ 목표 처리량 · 원 크기가 처리량</small>
        <div class="bubble-map">
          <KoreaShape label="권역별 목표 처리량 지도" fill="#eef3fb" stroke="#b9c8ea">
            <g v-for="b in bubbles" :key="b.region">
              <circle :cx="b.x" :cy="b.y" :r="b.r" :fill="b.color" fill-opacity="0.85" stroke="#fff" stroke-width="2.5">
                <title>{{ b.region }} {{ won(b.target) }}개</title>
              </circle>
              <text :x="b.x" :y="b.y + 6" text-anchor="middle">{{ b.region.replace('권', '') }}</text>
            </g>
          </KoreaShape>
        </div>
      </section>

      <section class="panel pad card">
        <h2><b>D</b>권역별 처리량 비중</h2>
        <small>② 권역, ④ 목표 처리량</small>
        <div class="pie-row">
          <svg viewBox="0 0 100 100" role="img" aria-label="권역별 처리량 비중 파이">
            <circle cx="50" cy="50" r="48" fill="#f3f6fb"/>
            <circle v-for="s in pie" :key="s.region" cx="50" cy="50" r="24" fill="none" :stroke="s.color" stroke-width="48"
              pathLength="100" :stroke-dasharray="s.dash" :stroke-dashoffset="s.offset" transform="rotate(-90 50 50)">
              <title>{{ s.region }} {{ s.share.toFixed(1) }}%</title>
            </circle>
          </svg>
          <ul class="legend-list">
            <li v-for="s in pie" :key="s.region"><i :style="{ background: s.color }"></i>{{ s.region }} <strong>{{ s.share.toFixed(1) }}%</strong></li>
          </ul>
        </div>
      </section>

      <section class="panel pad card">
        <h2><b>E</b>권역별 물류비</h2>
        <small>② 권역, ④ × ⑤ 물류비</small>
        <div class="pie-row">
          <div class="donut">
            <svg viewBox="0 0 100 100" role="img" aria-label="권역별 물류비 도넛">
              <circle cx="50" cy="50" r="38" fill="none" stroke="#f3f6fb" stroke-width="16"/>
              <circle v-for="s in donut" :key="s.region" cx="50" cy="50" r="38" fill="none" :stroke="s.color" stroke-width="16"
                pathLength="100" :stroke-dasharray="s.dash" :stroke-dashoffset="s.offset" transform="rotate(-90 50 50)">
                <title>{{ s.region }} {{ won(s.cost) }}원</title>
              </circle>
            </svg>
            <div><small>합계</small><strong>{{ short(result.totalCost) }}</strong></div>
          </div>
          <ul class="legend-list">
            <li v-for="s in donut" :key="s.region"><i :style="{ background: s.color }"></i>{{ s.region }} <strong>{{ short(s.cost) }}원</strong></li>
          </ul>
        </div>
      </section>

      <section class="panel pad card">
        <h2><b>F</b>서비스 평가 순위</h2>
        <small>① 거점명, ⑥ 서비스 평가 · 같은 점수는 목표 처리량이 큰 순</small>
        <div class="podium">
          <div v-for="p in podium" :key="p.id" :class="'rank' + p.rank">
            <svg v-if="p.rank === 1" width="34" height="24" viewBox="0 0 34 24" aria-hidden="true">
              <path d="M2 22 L4 6 L11 13 L17 2 L23 13 L30 6 L32 22 Z" fill="#f2b705" stroke="#c99400" stroke-width="1.5" stroke-linejoin="round"/>
            </svg>
            <strong>{{ p.name || '(이름 없음)' }}</strong>
            <small>{{ p.score }}점 · {{ p.region }}</small>
            <div class="step">{{ p.rank }}</div>
          </div>
        </div>
        <p v-if="!podium.length" class="hint">계획이 없습니다.</p>
      </section>
    </div>
  </div>
</template>
