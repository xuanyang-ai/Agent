<script setup lang="ts">
/** 卡通小羊形象：左上角品牌标识与助手头像共用。 */
withDefaults(defineProps<{ size?: number }>(), { size: 40 })
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 48 48"
    role="img"
    aria-label="智游Agent助手 小羊标识"
  >
    <circle cx="24" cy="24" r="23" fill="#e9f4e8" />
    <circle cx="24" cy="24" r="22" fill="none" stroke="#d6e9d3" stroke-width="1.5" />

    <!-- 耳朵 -->
    <ellipse cx="12.6" cy="21.5" rx="4.6" ry="2.7" fill="#f7d9c8" transform="rotate(-28 12.6 21.5)" />
    <ellipse cx="35.4" cy="21.5" rx="4.6" ry="2.7" fill="#f7d9c8" transform="rotate(28 35.4 21.5)" />

    <!-- 蓬松卷毛 -->
    <g fill="#ffffff" stroke="#e8e3da" stroke-width="0.7">
      <circle cx="15.5" cy="16.5" r="5.6" />
      <circle cx="22.5" cy="13" r="6.2" />
      <circle cx="30" cy="14.5" r="5.9" />
      <circle cx="36" cy="19.5" r="5.2" />
      <circle cx="12" cy="21" r="5" />
      <circle cx="16.5" cy="27.5" r="5.2" />
      <circle cx="31.5" cy="27.5" r="5.2" />
      <circle cx="36.5" cy="25" r="4.6" />
    </g>

    <!-- 脸 -->
    <ellipse cx="24" cy="25.5" rx="10.3" ry="11" fill="#fff9f2" stroke="#efe4d8" stroke-width="0.8" />
    <!-- 刘海 -->
    <circle cx="19.5" cy="18" r="4.2" fill="#ffffff" />
    <circle cx="26" cy="17.4" r="4.6" fill="#ffffff" />
    <circle cx="30.5" cy="19.5" r="3.6" fill="#ffffff" />

    <!-- 腮红 -->
    <ellipse cx="16.4" cy="28.8" rx="2.3" ry="1.4" fill="#ffb9a3" opacity="0.85" />
    <ellipse cx="31.6" cy="28.8" rx="2.3" ry="1.4" fill="#ffb9a3" opacity="0.85" />

    <!-- 眼睛与嘴 -->
    <circle cx="20.2" cy="25" r="1.5" fill="#3d352f" />
    <circle cx="27.8" cy="25" r="1.5" fill="#3d352f" />
    <circle cx="20.6" cy="24.5" r="0.45" fill="#ffffff" />
    <circle cx="28.2" cy="24.5" r="0.45" fill="#ffffff" />
    <path d="M22.4 29.4q1.6 1.5 3.2 0" fill="none" stroke="#3d352f" stroke-width="1.1" stroke-linecap="round" />
    <path d="M23.2 27.6h1.6" fill="none" stroke="#e8a893" stroke-width="1.1" stroke-linecap="round" />
  </svg>
</template>
