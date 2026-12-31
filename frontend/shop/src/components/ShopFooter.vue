<script setup>
import brandMark from '../assets/omni_favicon.svg'
</script>

<template>
  <footer class="shopFooter">
    <div class="wrap footerInfo">
      <div class="footerBrand">
        <img :src="brandMark" alt="" width="32" height="32" />
        <strong>엄니도영</strong>
      </div>
      <dl class="footerCompany" aria-label="엄니도영 사업자 정보">
        <div><dt>대표이사</dt><dd>TEAM1</dd></div>
        <div><dt>주소</dt><dd>(08594) 서울특별시 금천구 가산디지털1로 25, 18층</dd></div>
        <div><dt>호스팅사업자</dt><dd>엄니도영</dd></div>
        <div><dt>이메일</dt><dd>umni@omni.o-r.kr</dd></div>
      </dl>
      <ul class="footerPolicies" aria-label="이용약관 및 정책 목록">
        <li>이용약관과 정책 <span class="footerSeparator" aria-hidden="true">·</span> 법적고지</li>
        <li><strong>개인정보처리방침</strong></li>
        <li>청소년보호방침</li>
        <li>고정형 영상정보처리기기 운영/관리 방침</li>
        <li>이메일무단수집거부</li>
      </ul>
    </div>
    <div class="footerBottom">
      <div class="wrap">
        <p>Copyright © umnidoyoung. All Rights Reserved.</p>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.shopFooter {
  margin-top: 64px;
  padding: 0;
  border-top: 1px solid #e7e7e7;
  color: #676767;
  font-size: 14px;
}

.footerInfo {
  display: grid;
  grid-template-columns: minmax(126px, .65fr) minmax(0, 1.4fr) minmax(0, 1fr);
  align-items: start;
  gap: 24px 48px;
  padding-block: 30px;
}

.footerBrand {
  display: flex;
  align-items: center;
  align-self: center;
  gap: 7px;
  color: #737373;
  font-size: 25px;
  line-height: 1;
  white-space: nowrap;
}

.footerBrand strong {
  font-weight: 850;
}

.footerBrand img {
  filter: grayscale(1);
  opacity: .68;
}

.footerCompany,
.footerPolicies {
  display: grid;
  gap: 5px;
  padding: 0;
  margin: 0;
}

.footerCompany div {
  display: flex;
  gap: 5px;
}

.footerCompany dt {
  flex: none;
  font-weight: 650;
}

.footerCompany dt::after {
  content: ' :';
}

.footerCompany dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.footerPolicies {
  list-style: none;
}

.footerPolicies strong {
  color: #5e5e5e;
}

.footerSeparator {
  margin-inline: 4px;
}

.footerBottom {
  padding-block: 13px;
  border-top: 1px solid #e7e7e7;
  background: #f6f6f6;
  font-size: 13px;
  font-weight: 600;
}

.footerBottom p {
  margin: 0;
}

@media (max-width: 850px) {
  .footerInfo {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px 24px;
  }

  .footerBrand {
    grid-column: 1 / -1;
  }
}

@media (max-width: 540px) {
  .shopFooter {
    margin-top: 42px;
  }

  .footerInfo {
    grid-template-columns: 1fr;
    gap: 18px;
    padding-block: 24px;
  }
}
</style>
