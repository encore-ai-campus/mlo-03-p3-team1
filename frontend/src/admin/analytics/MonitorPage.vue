<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { format } from '../shared/simulation'
import KoreaShape from './KoreaShape.vue'
import { view, sitePoint } from './korea_shape'
import { isStore, links, monitorData } from './dashboard_data'

const route = useRoute()
const router = useRouter()
const data = monitorData()
const byId = new Map(data.facilities.map(f => [f.id, f]))
const place = computed(() => byId.get(route.query.facility) ?? null)

function select(id) {
  router.replace({ name: 'analytics-monitor', query: id ? { facility: id } : {} })
}

const rate = v => v == null ? '—' : v.toFixed(1)
const typeShort = { '중앙 물류센터': '중앙센터', '지역 물류센터': '지역센터', '창고': '창고', '택배 허브': '허브', '배송 터미널': '터미널', '오프라인 매장': '매장' }

// 왼쪽 추이 차트 (viewBox 330 × 190)
const trend = computed(() => {
  const series = place.value?.series ?? data.national.series
  const top = Math.max(...series) * 1.15
  const x = i => 42 + i * (280 / (series.length - 1))
  const y = v => 160 - v / top * 150
  const average = series.reduce((a, b) => a + b, 0) / series.length
  return {
    title: place.value ? `${place.value.name} ${isStore(place.value) ? '판매량' : '출고량'}` : '전국 출고량 (매장 제외)',
    top, average, averageY: y(average),
    points: series.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' '),
    dots: series.map((v, i) => ({ x: x(i), y: y(v), v, day: data.days[i] })),
  }
})

const delay = computed(() => {
  const series = place.value ? place.value.delay : data.national.delay
  if (!series) return null
  const top = Math.max(8, ...series)
  return {
    today: series.at(-1),
    bars: series.map((v, i) => ({ v, day: data.days[i], height: Math.max(3, v / top * 88), level: v >= 20 ? 'high' : v >= 5 ? 'mid' : '' })),
  }
})

// 수도권처럼 거점이 몰린 곳은 이름표가 겹치지 않게 방향을 정한다. (기본: 아래)
const labelSide = { 'WH-01': 'left', 'ST-01': 'top', 'DC-02': 'right', 'ST-02': 'left' }
const markers = data.facilities.map(f => {
  const [x, y] = sitePoint(f.id)
  const size = isStore(f) ? 16 : Math.round(15 + Math.sqrt(f.series.at(-1)) / 6)
  const left = x * 100 / view.width
  const top = y * 100 / view.height
  const gap = size / 2 + 3
  const label = {
    left: { left: `calc(${left}% - ${gap}px)`, top: `${top}%`, transform: 'translate(-100%, -50%)' },
    right: { left: `calc(${left}% + ${gap}px)`, top: `${top}%`, transform: 'translate(0, -50%)' },
    top: { left: `${left}%`, top: `calc(${top}% - ${gap}px)`, transform: 'translate(-50%, -100%)' },
  }[labelSide[f.id]] ?? { left: `${left}%`, top: `calc(${top}% + ${gap}px)`, transform: 'translate(-50%, 0)' }
  return { ...f, left, top, size, label }
})
const lines = links.map(l => {
  const [x1, y1] = sitePoint(l.from)
  const [x2, y2] = sitePoint(l.to)
  return { ...l, x1, y1, x2, y2 }
})
const related = l => !place.value || l.from === place.value.id || l.to === place.value.id

const detail = computed(() => {
  const p = place.value
  if (!p) {
    const s = data.national.stats
    return {
      kicker: `전국 · ${data.facilities.length}개 거점 · 오늘 기준`, name: '전국 전체',
      state: data.national.anomalies.some(a => a.level === '위험') ? '위험' : data.national.anomalies.length ? '주의' : '정상',
      kpis: [
        ['오늘 처리량', format(data.national.series.at(-1)), '개'],
        ['처리 생산성', format(s.productivity), '개/인시'],
        ['배송 지연율', format(s.delayRate), '%'],
        ['재고 보충률', format(s.fillRate), '%'],
        ['내일 예상 수요', format(s.forecast), '개'],
        ['이상 징후', format(data.national.anomalies.length), '건'],
      ],
      anomalies: data.national.anomalies.map(a => ({ ...a, title: `${a.facility.name} · ${a.type}` })),
    }
  }
  const s = p.stats
  return {
    kicker: `${p.type} · ${p.id}`, name: p.name, state: p.state,
    kpis: [
      [isStore(p) ? '오늘 판매량' : '오늘 출고량', format(p.series.at(-1)), '개'],
      ['처리 생산성', format(s.productivity), '개/인시'],
      ['배송 지연율', format(s.delayRate), '%'],
      ['재고 보충률', format(s.fillRate), '%'],
      ['보유 재고', format(p.stock), p.stock == null ? '' : '개'],
      ['내일 예상 수요', format(s.forecast), '개'],
    ],
    anomalies: p.anomalies.map(a => ({ ...a, title: a.type })),
  }
})

const lastDays = data.days.slice(-7)
const rows = data.facilities.map(f => {
  const top = Math.max(...f.series)
  return {
    ...f,
    spark: f.series.map((v, i) => ({ height: Math.max(2, v / top * 26), today: i === f.series.length - 1 })),
    last: f.series.slice(-7),
    rate: isStore(f) ? ['보충', f.stats.fillRate, f.stats.fillRate != null && f.stats.fillRate < 80]
      : ['지연', f.stats.delayRate, f.stats.delayRate != null && f.stats.delayRate >= 5],
  }
})
</script>

<template>
  <div class="dash monitor">
    <div class="banner">
      <div>
        <h1>전국 거점 운영 관제</h1>
        <p>지도의 거점이나 표의 거점명을 누르면 추이와 상세가 그 거점으로 바뀝니다.</p>
      </div>
      <div class="row">
        <label for="monitor-facility">거점</label>
        <select id="monitor-facility" :value="place?.id ?? ''" @change="select($event.target.value)">
          <option value="">전국 전체</option>
          <option v-for="f in data.facilities" :key="f.id" :value="f.id">{{ f.name }} · {{ typeShort[f.type] }}</option>
        </select>
        <button type="button" :disabled="!place" @click="select('')">전국 보기</button>
      </div>
    </div>

    <div class="board">
      <section class="panel pad trend">
        <div>
          <h2>{{ trend.title }}</h2>
          <small>최근 14일 · 단위 개 · 점선은 평균 {{ format(Math.round(trend.average)) }}개</small>
        </div>
        <svg viewBox="0 0 330 190" role="img" :aria-label="`${trend.title} 14일 추이`">
          <line x1="38" y1="10" x2="38" y2="160" class="axis"/>
          <line x1="38" y1="160" x2="326" y2="160" class="axis"/>
          <line x1="38" y1="85" x2="326" y2="85" class="guide"/>
          <text x="34" y="14" text-anchor="end">{{ format(Math.round(trend.top)) }}</text>
          <text x="34" y="89" text-anchor="end">{{ format(Math.round(trend.top / 2)) }}</text>
          <text x="34" y="163" text-anchor="end">0</text>
          <line x1="38" :y1="trend.averageY" x2="326" :y2="trend.averageY" class="average"/>
          <polyline :points="trend.points" class="line"/>
          <g v-for="(d, i) in trend.dots" :key="d.day">
            <circle :cx="d.x" :cy="d.y" r="3.2" class="dot"><title>{{ d.day }} {{ format(d.v) }}개</title></circle>
            <text v-if="i % 2" :x="d.x" y="178" text-anchor="middle">{{ d.day.slice(3) }}</text>
          </g>
        </svg>
        <div class="sub">
          <div class="row">
            <h3>배송 지연율 추이</h3>
            <small v-if="delay">{{ place ? '' : '거점 평균 · ' }}오늘 {{ rate(delay.today) }}%</small>
          </div>
          <template v-if="delay">
            <div class="bars" role="img" aria-label="배송 지연율 14일 막대">
              <div v-for="b in delay.bars" :key="b.day" :class="b.level" :style="{ height: b.height + 'px' }"
                :title="`${b.day} 지연율 ${rate(b.v)}%`"></div>
            </div>
            <small>주황 막대는 지연율 5% 이상, 빨간 막대는 20% 이상인 날입니다.</small>
          </template>
          <p v-else class="hint">매장은 배송 지연 대신 재고 보충률로 봅니다.</p>
        </div>
      </section>

      <section class="panel pad map-panel">
        <div class="row">
          <h2>전국 거점 지도</h2>
          <span class="legend">
            <span class="status">정상</span><span class="status" data-state="주의">주의</span><span class="status" data-state="위험">위험</span>
          </span>
        </div>
        <div class="map-frame">
          <div class="map-box" :style="{ aspectRatio: `${view.width} / ${view.height}` }">
            <KoreaShape label="전국 거점 지도">
              <line v-for="l in lines" :key="l.from + l.to" :x1="l.x1" :y1="l.y1" :x2="l.x2" :y2="l.y2"
                class="link" :class="{ on: place && related(l), off: !related(l), dashed: l.replenishment }"/>
            </KoreaShape>
            <template v-for="m in markers" :key="m.id">
              <button type="button" class="marker" :data-state="m.state" :class="{ store: isStore(m), on: place?.id === m.id }"
                :style="{ left: m.left + '%', top: m.top + '%', width: m.size + 'px', height: m.size + 'px' }"
                :aria-label="`${m.name} 선택, 상태 ${m.state}`" :aria-pressed="place?.id === m.id" @click="select(m.id)"></button>
              <span class="marker-label" :class="{ on: place?.id === m.id }" :style="m.label">{{ m.name }}</span>
            </template>
          </div>
        </div>
        <small>원 크기는 오늘 처리량, 실선은 센터 간 이동, 점선은 매장 보충 경로입니다.</small>
      </section>

      <section class="panel pad detail">
        <div class="row top">
          <div>
            <small>{{ detail.kicker }}</small>
            <h2>{{ detail.name }}</h2>
          </div>
          <span class="chip" :data-state="detail.state">{{ detail.state }}</span>
        </div>
        <dl class="kpis">
          <div v-for="[label, value, unit] in detail.kpis" :key="label">
            <dt>{{ label }}</dt>
            <dd>{{ value }} <small v-if="value !== '—'">{{ unit }}</small></dd>
          </div>
        </dl>
        <h3>이상 징후 · {{ detail.anomalies.length }}</h3>
        <p v-if="!detail.anomalies.length" class="hint">감지된 이상 징후가 없습니다.</p>
        <ul class="alerts">
          <li v-for="a in detail.anomalies" :key="a.title + a.description">
            <span class="chip" :data-state="a.level">{{ a.level }}</span>
            <strong>{{ a.title }}</strong>
            <small>{{ a.description }}</small>
          </li>
        </ul>
      </section>
    </div>

    <section class="panel">
      <div class="row pad"><h2>거점별 최근 7일 처리량</h2><small>센터·허브·터미널은 출고량, 매장은 판매량입니다.</small></div>
      <div class="scroll">
        <table class="facility-table">
          <thead>
            <tr>
              <th scope="col">거점</th><th scope="col">유형</th><th scope="col">14일 추이</th>
              <th v-for="d in lastDays" :key="d" scope="col">{{ d }}</th>
              <th scope="col">지연율 · 보충률 (%)</th><th scope="col">상태</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.id" :class="{ active: place?.id === r.id }">
              <th scope="row"><button type="button" class="link-button" @click="select(r.id)">{{ r.name }}</button></th>
              <td>{{ typeShort[r.type] }}</td>
              <td><div class="spark" aria-hidden="true"><i v-for="(s, i) in r.spark" :key="i" :class="{ today: s.today }" :style="{ height: s.height + 'px' }"></i></div></td>
              <td v-for="(v, i) in r.last" :key="i" :class="{ strong: i === 6 }">{{ format(v) }}</td>
              <td :class="{ bad: r.rate[2] }">{{ r.rate[0] }} {{ format(r.rate[1]) }}</td>
              <td><span class="chip" :data-state="r.state">{{ r.state }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
