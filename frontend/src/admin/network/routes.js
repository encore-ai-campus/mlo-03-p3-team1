import { getFacility } from '../shared/simulation.js'

export const positions = {
  'DC-01': [288,102], 'DC-02': [350,93], 'DC-03': [246,294], 'DC-04': [388,220],
  'WH-01': [214,92], 'HB-01': [287,188], 'TM-01': [423,284],
  'ST-01': [254,62], 'ST-02': [260,238],
}

export const routes = [
  ['WH-01','DC-01','재고 이동'],
  ['DC-01','DC-02','재고 이동'],
  ['DC-01','DC-03','재고 이동'],
  ['DC-01','DC-04','재고 이동'],
  ['DC-01','ST-01','매장 보충'],
  ['DC-02','ST-01','매장 보충'],
  ['DC-03','ST-02','매장 보충'],
  ['DC-01','HB-01','온라인 출고'],
  ['DC-04','HB-01','온라인 출고'],
  ['HB-01','TM-01','지역별 분류 및 이동'],
].map(([from,to,label], index) => ({
  from: getFacility(from), to: getFacility(to), label, vehicle: 'TR-' + (101 + index),
}))
