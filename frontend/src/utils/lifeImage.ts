import type { FoodItem, HotelItem } from '../types/life'

/**
 * 美食 / 酒店代表图：优先使用后端返回的真实图 URL；离线或取不到时
 * 按名称生成确定性的内联 SVG 插画（同名同图、不同名不同图），保证卡片不空白。
 */

function escapeXml(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function seedOf(name: string): number {
  return [...name].reduce((sum, char) => sum + char.charCodeAt(0), 0)
}

function baseSvg(
  name: string,
  subtitle: string,
  hue: number,
  motif: string,
): string {
  const label = escapeXml(name.slice(0, 12))
  const sub = escapeXml(subtitle.slice(0, 16))
  const initial = escapeXml(name.slice(0, 1))
  const top = `hsl(${hue}, 55%, 92%)`
  const bottom = `hsl(${(hue + 30) % 360}, 50%, 70%)`
  const ink = `hsl(${(hue + 190) % 360}, 35%, 32%)`
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200">` +
    `<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">` +
    `<stop offset="0%" stop-color="${top}"/><stop offset="100%" stop-color="${bottom}"/>` +
    `</linearGradient></defs>` +
    `<rect width="320" height="200" fill="url(#bg)"/>` +
    `<g fill="${ink}" opacity="0.5">${motif}</g>` +
    `<rect x="0" y="158" width="320" height="42" fill="#ffffff" opacity="0.88"/>` +
    `<circle cx="294" cy="179" r="12" fill="#f2763b" opacity="0.9"/>` +
    `<text x="294" y="184" text-anchor="middle" font-size="12" font-weight="700" fill="#fff" font-family="sans-serif">${initial}</text>` +
    `<text x="12" y="178" font-size="15" font-weight="700" fill="#2b2723" font-family="sans-serif">${label}</text>` +
    `<text x="12" y="193" font-size="10" fill="#6b6258" font-family="sans-serif">${sub}</text>` +
    `</svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

const FOOD_MOTIF =
  `<path d="M70 96 a60 40 0 0 0 120 0 z"/>` +
  `<rect x="60" y="92" width="140" height="6" rx="3"/>` +
  `<path d="M120 60 q6 -14 0 -24 M140 62 q6 -14 0 -24 M160 60 q6 -14 0 -24" stroke="currentColor" stroke-width="4" fill="none" opacity="0.6"/>` +
  `<rect x="212" y="52" width="6" height="52" rx="3"/><rect x="226" y="52" width="6" height="52" rx="3"/>`

const HOTEL_MOTIF =
  `<rect x="80" y="60" width="70" height="80" rx="4"/>` +
  `<rect x="160" y="40" width="80" height="100" rx="4"/>` +
  `<g fill="#ffffff" opacity="0.85">` +
  `<rect x="92" y="72" width="14" height="12"/><rect x="116" y="72" width="14" height="12"/>` +
  `<rect x="92" y="96" width="14" height="12"/><rect x="116" y="96" width="14" height="12"/>` +
  `<rect x="174" y="54" width="16" height="13"/><rect x="202" y="54" width="16" height="13"/>` +
  `<rect x="174" y="80" width="16" height="13"/><rect x="202" y="80" width="16" height="13"/>` +
  `<rect x="174" y="106" width="16" height="13"/><rect x="202" y="106" width="16" height="13"/>` +
  `</g>`

export function foodImage(item: FoodItem): string {
  if (item.image) return item.image
  const seed = seedOf(item.name)
  return baseSvg(item.name, item.category || '当地美食', seed % 60 + 10, FOOD_MOTIF)
}

export function hotelImage(item: HotelItem): string {
  if (item.image) return item.image
  const seed = seedOf(item.name)
  return baseSvg(item.name, `${'★'.repeat(item.star)} · ${item.price_level || '酒店'}`, (seed % 50) + 200, HOTEL_MOTIF)
}
