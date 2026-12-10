import type { AttractionItem } from '../types/attraction'

/**
 * 景点代表图片：优先使用后端返回的图片 URL；否则按景点类型生成内联 SVG 插画，
 * 离线可用、无外链依赖，也不会因为网络问题出现空白卡片。
 */

interface Theme {
  top: string
  bottom: string
  accent: string
  shape: string
}

const SHAPES: Record<string, string> = {
  自然生态: `
    <path d="M0 160 L82 78 L142 142 L196 92 L320 166 L320 200 L0 200 Z" fill="#4f9d77" opacity="0.75"/>
    <path d="M0 176 L96 122 L168 172 L236 128 L320 178 L320 200 L0 200 Z" fill="#2f7355" opacity="0.65"/>
    <circle cx="252" cy="44" r="20" fill="#ffe9a8" opacity="0.9"/>`,
  现代地标: `
    <rect x="42" y="92" width="46" height="108" fill="#3f6fa8" opacity="0.8"/>
    <rect x="98" y="60" width="54" height="140" fill="#2f5b91" opacity="0.85"/>
    <rect x="162" y="106" width="38" height="94" fill="#4b7bbb" opacity="0.8"/>
    <path d="M212 200 L212 78 L228 44 L244 78 L244 200 Z" fill="#244b7d" opacity="0.9"/>
    <rect x="270" y="118" width="34" height="82" fill="#3f6fa8" opacity="0.75"/>`,
  商业休闲: `
    <rect x="26" y="108" width="70" height="92" fill="#b9764e" opacity="0.8"/>
    <rect x="106" y="86" width="62" height="114" fill="#a85f3d" opacity="0.82"/>
    <rect x="178" y="118" width="58" height="82" fill="#c98a5c" opacity="0.8"/>
    <rect x="246" y="96" width="52" height="104" fill="#a85f3d" opacity="0.8"/>
    <path d="M0 176 H320" stroke="#fff0d8" stroke-width="5" opacity="0.65"/>`,
  历史古迹: `
    <path d="M36 200 V126 H284 V200 Z" fill="#a97c4e" opacity="0.85"/>
    <path d="M20 126 L160 86 L300 126 Z" fill="#7d5634" opacity="0.9"/>
    <rect x="140" y="140" width="40" height="60" fill="#5d4027" opacity="0.85"/>
    <rect x="70" y="144" width="24" height="20" fill="#ffe6ad" opacity="0.85"/>
    <rect x="226" y="144" width="24" height="20" fill="#ffe6ad" opacity="0.85"/>`,
  主题游乐: `
    <circle cx="160" cy="106" r="70" fill="none" stroke="#6c4ba6" stroke-width="9" opacity="0.85"/>
    <circle cx="160" cy="106" r="8" fill="#6c4ba6"/>
    <path d="M160 106 L160 36 M160 106 L230 106 M160 106 L160 176 M160 106 L90 106 M160 106 L210 56 M160 106 L110 56 M160 106 L110 156 M160 106 L210 156" stroke="#6c4ba6" stroke-width="4" opacity="0.75"/>
    <path d="M160 176 L126 200 H194 Z" fill="#5a3b90" opacity="0.85"/>`,
  宗教文化: `
    <path d="M20 118 L160 68 L300 118 Z" fill="#8b5b3c" opacity="0.9"/>
    <rect x="52" y="118" width="216" height="82" fill="#b07b52" opacity="0.85"/>
    <rect x="142" y="138" width="36" height="62" fill="#6d442a" opacity="0.9"/>
    <path d="M138 70 L160 34 L182 70 Z" fill="#8b5b3c"/>
    <path d="M0 190 H320" stroke="#f6dcc0" stroke-width="6" opacity="0.7"/>`,
  文旅综合体: `
    <path d="M18 112 L160 74 L302 112 Z" fill="#b8635a" opacity="0.88"/>
    <rect x="36" y="112" width="248" height="88" fill="#d18b78" opacity="0.85"/>
    <rect x="142" y="134" width="36" height="66" fill="#8e4a45" opacity="0.9"/>
    <circle cx="72" cy="132" r="10" fill="#ffe3a0"/>
    <circle cx="248" cy="132" r="10" fill="#ffe3a0"/>`,
  文博展馆: `
    <path d="M40 92 H280 L260 112 H60 Z" fill="#4a578c" opacity="0.9"/>
    <rect x="52" y="112" width="14" height="88" fill="#6a77a8"/>
    <rect x="96" y="112" width="14" height="88" fill="#6a77a8"/>
    <rect x="140" y="112" width="14" height="88" fill="#6a77a8"/>
    <rect x="184" y="112" width="14" height="88" fill="#6a77a8"/>
    <rect x="228" y="112" width="14" height="88" fill="#6a77a8"/>
    <rect x="262" y="112" width="14" height="88" fill="#6a77a8"/>`,
}

const THEMES: Record<string, Theme> = {
  自然生态: { top: '#c9e8d8', bottom: '#7cc0a0', accent: '#ffe9a8', shape: SHAPES.自然生态 },
  现代地标: { top: '#d0e2f7', bottom: '#79a6d9', accent: '#ffe3a8', shape: SHAPES.现代地标 },
  商业休闲: { top: '#f9dfc9', bottom: '#e8a97c', accent: '#fff1cf', shape: SHAPES.商业休闲 },
  历史古迹: { top: '#efdfc6', bottom: '#cda87c', accent: '#ffe6ad', shape: SHAPES.历史古迹 },
  主题游乐: { top: '#e7d9f8', bottom: '#b295e2', accent: '#ffe29a', shape: SHAPES.主题游乐 },
  宗教文化: { top: '#f3ddc9', bottom: '#d2a17c', accent: '#ffe7ad', shape: SHAPES.宗教文化 },
  文旅综合体: { top: '#f8e2d6', bottom: '#dfab98', accent: '#ffe9b6', shape: SHAPES.文旅综合体 },
  文博展馆: { top: '#dde2f0', bottom: '#98a7ce', accent: '#ffe6a6', shape: SHAPES.文博展馆 },
}

function escapeXml(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

/** 无真实图时按景点名生成专属代表图：名称决定色相、山形、点缀与文字，保证每个景点都不同。 */
export function attractionImage(item: AttractionItem): string {
  if (item.image) return item.image
  const types = Object.keys(THEMES)
  const seed = [...item.name].reduce((sum, char) => sum + char.charCodeAt(0), 0)
  const theme = THEMES[item.type] || THEMES[types[seed % types.length]]
  const label = escapeXml(item.name.slice(0, 14))
  const initial = escapeXml(item.name.slice(0, 1))
  const hue = seed % 60
  const ridge = Array.from({ length: 6 }, (_, i) =>
    `${i * 64} ${132 + (seed * (i + 3) * 13) % 58}`,
  ).join(' ')
  const dots = Array.from({ length: 5 }, (_, i) =>
    `<circle cx="${24 + ((seed + i * 47) % 268)}" cy="${22 + ((seed + i * 23) % 72)}" r="${3 + (seed + i) % 5}" fill="#fff" opacity="0.55"/>`,
  ).join('')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"><defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${theme.top}"/><stop offset="100%" stop-color="${theme.bottom}"/></linearGradient><filter id="tint"><feHueRotate degrees="${hue}"/></filter></defs><g filter="url(#tint)"><rect width="320" height="200" fill="url(#sky)"/><polygon points="${ridge} 320 190 0 190" fill="${theme.accent}" opacity="0.28"/>${theme.shape}${dots}</g><path d="M0 188 Q80 178 160 188 T320 188 V200 H0 Z" fill="#ffffff" opacity="0.22"/><rect x="0" y="164" width="320" height="36" fill="#ffffff" opacity="0.86"/><circle cx="292" cy="182" r="11" fill="#f2763b" opacity="0.9"/><text x="292" y="186" text-anchor="middle" font-size="11" font-weight="700" fill="#fff" font-family="sans-serif">${initial}</text><text x="12" y="187" font-size="15" font-weight="700" fill="#2b2723" font-family="sans-serif">${label}</text></svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}
