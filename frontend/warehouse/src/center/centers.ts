/** The distribution centers of the network (ids and coordinates follow the team project's DC-01…DC-05). */
export interface Center {
  id: string;
  name: string;
  lon: number;
  lat: number;
}

export const CENTERS: Center[] = [
  { id: 'DC-01', name: '이천 중앙센터', lon: 127.44517, lat: 37.25812 },
  { id: 'DC-02', name: '원주 중앙센터', lon: 127.93899, lat: 37.34057 },
  { id: 'DC-03', name: '광주 중앙센터', lon: 126.86037, lat: 35.17222 },
  { id: 'DC-04', name: '대구 중앙센터', lon: 128.58006, lat: 35.87042 },
  { id: 'DC-05', name: '천안 중앙센터', lon: 127.13961, lat: 36.81853 },
];

export const findCenter = (id: string | null): Center | null => CENTERS.find((c) => c.id === id) ?? null;

/** Name of the place a truck comes from (null = outside supplier). */
export const placeName = (id: string | null): string => (id === null ? '공급처' : (findCenter(id)?.name ?? id));

/** One real hour of driving takes one minute. */
const TIME_SCALE = 60;
const ROAD_FACTOR = 1.3;
const TRUCK_KMH = 70;
const SUPPLIER_SECONDS = 20;

/** Game seconds a truck needs between two places. */
export function travelSeconds(from: string | null, to: string): number {
  const a = findCenter(from);
  const b = findCenter(to);
  if (!a || !b) return SUPPLIER_SECONDS;
  const rad = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  const km = 2 * 6371 * Math.asin(Math.sqrt(h)) * ROAD_FACTOR;
  return Math.round(((km / TRUCK_KMH) * 3600) / TIME_SCALE);
}
