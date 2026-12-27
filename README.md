<div align="center">

<img width="88" alt="올해 우리는 앱 아이콘" src="https://github.com/user-attachments/assets/661cf66e-4ea7-46b4-ace6-f1112018f58d" />

# 올해 우리는

**올해의 기억을, 내년의 약속으로**

친구와 내 사진첩에 흩어진 같은 순간을 찾아, 한 해의 회고로 이어 주는 iOS 앱

[App Store](https://apps.apple.com/kr/app/id6845486393) &nbsp;|&nbsp; [잇기 모델 (Hugging Face)](https://huggingface.co/Damisoda/our-year-linking-v1) &nbsp;|&nbsp; [개인정보 처리방침](https://our-year-api.fly.dev/privacy)

<img width="23%" alt="잇기 회고 카드" src="docs/images/screenshots/02-linking-recap.jpg" />
<img width="23%" alt="이어북" src="docs/images/screenshots/03-yearbook.jpg" />
<img width="23%" alt="저장만 했던 올해" src="docs/images/screenshots/04-saved-screenshots.jpg" />
<img width="23%" alt="내년 버킷리스트" src="docs/images/screenshots/05-bucket-list.jpg" />

<sub>2026-12-14 첫 출시, 현재 버전 1.2.0 &nbsp;|&nbsp; iOS 16.4 이상 &nbsp;|&nbsp; Expo, React Native, FastAPI, Supabase, PyTorch</sub>

</div>

## 한눈에 보기

| 결과 | 무엇을, 어떤 조건에서 |
| --- | --- |
| **17.2% → 56.0%** | **잇기** (Recall@FPR 1%): 거의 마주 보고 찍은 사진(방향 차이 120–180°)에서 같은 장소를 찾은 비율. 학습에 쓰지 않은 ETH3D, 다른 장소를 1%만 잘못 잇는 기준 |
| **오노출 59.8% 감소** | **저장만 했던 올해**: 관심 없는데 보여 준 캡처가 97장에서 39장으로. 같은 평가에서 Precision 31.6% → 47.4%, Recall 44.2% → 47.1%(유의한 차이 미확인). 학습에 없던 사이트 100곳의 563장, AI가 붙인 라벨 기준 |
| **1.75% → 0.58%** | **이어북** (출시 전): 대표 사진 후보에서 잘못 뺀 일반 사진. 343장 중 6장에서 2장 |
| **비교량 93–95% 감소** | **CPU 추론**: 정밀 비교할 사진 쌍 30,275개에서 1,579–2,102개. 방 하나를 GPU 없이 2코어 CPU로 약 54초에 분석 (로컬 측정) |
| **중복 처리 0건** | **동시성**: 워커 8개가 작업 300개를 한 번씩만 처리. 두 사람의 동시 제출 30번도 모두 작업 1개 (로컬 PostgreSQL) |
| **월 약 $1–3** | **운영비 추정**: 한 달에 방 100개를 분석할 때. 가격표로 계산한 값이고 실제 청구액이 아님 |

**목차**: [1. 문제와 핵심 기능](#1-문제와-핵심-기능) | [2. 데이터와 AI 모델링](#2-데이터와-ai-모델링) | [3. 시스템 구조](#3-시스템-구조) | [4. 서비스 엔지니어링](#4-서비스-엔지니어링) | [5. 검증과 한계](#5-검증과-한계) | [팀](#팀) | [실행 방법](#실행-방법) | [저장소와 문서](#저장소와-문서)

---

## 1. 문제와 핵심 기능

함께 보낸 하루는 각자의 앨범에 나뉘어 있고, 쌓인 사진과 저장해 둔 캡처는 다시 보지 않게 된다. 사진 앱과 공유 앨범은 날짜, 위치, 인물로 사진을 모으지만 두 사람의 사진에서 같은 순간을 찾아 주지는 않는다.

| 기능 | 하는 일 | 처리 위치 | 상태 |
| --- | --- | --- | --- |
| **잇기** | 두 사람이 고른 사진(각자 최대 60장)에서 같은 순간을 찾아 회고 카드로 묶는다 | 서버 분석 워커 | 출시. 사진 60장을 앱이 먼저 골라 두는 기능은 출시 전 |
| **이어북** | 달마다 대표 사진 한 장을 골라 한 해를 세로 영상으로 만든다 | iPhone 안에서만 | 출시. 사진 종류 거르기와 즐겨찾기 우선은 출시 전 |
| **저장만 했던 올해** | 쌓아 둔 캡처에서 제목과 관심사를 꺼내 목록으로 묶는다 | 글자 읽기는 iPhone, 정보 추출은 서버 분석 워커 | 출시 |
| **내년 버킷리스트** | 캡처에서 고른 일을 친구와 맞춰 함께할 목록으로 만든다 | API 서버 | 출시 |

<sub>출시는 App Store의 1.2.0 기준이다. 출시 전 기능은 이 저장소에 있고 1.2.2에 넣을 예정이다.</sub>

![친구 초대, 사진 선택, 같은 순간 찾기, 공개 승인과 확인, 회고 카드 완성](docs/figures/user-flow.png)

친구는 앱이 없어도 초대 링크를 웹에서 열 수 있다. 공개를 승인하기 전에는 친구에게 내 사진이 보이지 않고, 둘 다 「맞아요」한 순간만 회고에 들어간다.

---

## 2. 데이터와 AI 모델링

세 문제가 서로 달라서, 푸는 방법도 다르게 골랐다.

| | 풀어야 할 질문 | 고른 방법 | 결정적인 이유 |
| --- | --- | --- | --- |
| **잇기** | 두 사진은 같은 공간에서 찍었나? | MegaLoc + LoRA | 장소를 이미 아는 모델이라 적은 데이터로 시작할 수 있다 |
| **이어북** | 한 달을 대표할 한 장은 무엇인가? | NIMA + MobileNetV3 | 사진첩이 iPhone을 떠나지 않게, 휴대폰에서 도는 모델이어야 했다 |
| **저장만 했던 올해** | 하고 싶던 일은 어느 글자에 있나? | KoELECTRA + GlobalPointer | OCR로 읽은 글자에 있는 제목 구간만 추출하고, 4GB CPU 워커를 고려한 작은 모델이다 |

### 2-1. 잇기: 다른 방향에서 찍은 같은 장소 알아보기

**문제**: 두 사람이 서로를 찍으면 카메라 방향이 거의 반대다. 장소 인식 모델 MegaLoc은 사진 한 장을 전역 벡터(Global Descriptor) 하나로 요약해 비교해서, 방향 차이가 30–60°일 때 83.0%이던 검출률(Recall@FPR 1%)이 120–180°에서는 17.2%로 떨어졌다.

**접근**

1. **양방향 Chamfer 점수**: 벡터 하나 대신 529개 조각(Patch)끼리 비교한다. 내 사진의 Patch마다 친구 사진 Patch와의 최대 유사도를 구해 평균하고, 친구 사진에서 내 사진 방향으로도 똑같이 구해 두 값을 평균한다.
2. **같은 점수로 LoRA 학습**: DINOv2 ViT-B/14의 9–12번 블록 QKV에만 rank 8 LoRA를 붙였다. 학습한 파라미터는 98,304개로 전체의 0.043%, 파일은 397KB다.
3. **학습 데이터**: 360° 파노라마 463장에서 방향이 30–180° 다른 두 시야를 잘라 정답 쌍을 만들었다. 70%에는 사람을 합성하고, 가려진 조각은 비교에서 뺐다.
4. **학습 목표 (Symmetric InfoNCE)**: 배치마다 파노라마 8장에서 두 시야씩 뽑아 8 × 8 Chamfer 점수표를 만든다. 같은 파노라마의 두 시야가 Positive, 배치 안 다른 파노라마의 시야가 Negative다. 같은 장소를 찍은 다른 파노라마는 오답에서 뺀다. 두 방향의 Cross Entropy를 평균한다(온도 τ = 0.03).

![잇기 모델 흐름: 사진 두 장, 조각 나누기, 특징 뽑기, 양방향 chamfer, 결과](docs/figures/linking-model-flow.png)

<details>
<summary><b>모델 구조 자세히 보기</b></summary>

![잇기 모델 구조: DINOv2 ViT-B/14 12층, 9–12층의 LoRA, 요약층, 양방향 chamfer](docs/figures/linking-model-structure.png)

<sub>점수판은 이해를 돕는 예시로 10칸만 그렸다. 전체 처리 순서는 <a href="ml/linking/v1/README.md">모델 카드</a>에 있다.</sub>

</details>

**결과**: 학습 없이 점수 계산만 바꿔 17.2%가 29.1%로, LoRA를 학습해 56.0%로 올랐다. 같은 설정으로 시드만 바꾼 세 모델은 51.7–64.0%였다. ETH3D의 다섯 시점 차이 구간 모두에서 기존 MegaLoc(전역 벡터)보다 Recall@FPR 1%가 높다.

![방향 차이별 같은 장소 검출률: 120–180°에서 17.2%, 29.1%, 56.0%](docs/figures/linking-results.png)

자세히: [잇기 구현 상세](docs/engineering/linking.md), [모델 카드](ml/linking/v1/README.md), [채택하지 않은 실험](docs/engineering/linking.md#시도했지만-채택하지-않은-것)

### 2-2. 이어북: 보기 좋은 사진과 기억할 사진 구분하기

**문제**: 미적 점수(NIMA)만 쓰면 또렷한 노트북 화면이 1등이 되고, 카페에서 함께 보낸 오후는 뒤로 밀린다. 그래서 순위와 사진 종류를 따로 보기로 했다.

| 상태 | 대표 사진을 고르는 방식 |
| --- | --- |
| **출시** (1.2.0) | 사람이 보이는 사진을 먼저 보고, NIMA 점수로 순위를 정한다 |
| **출시 전** (1.2.2 예정) | 사진 종류를 걸러 내고, 사용자가 즐겨찾기로 지정한 사진부터 본다. 아래 접근과 결과는 모두 이 방식이다 |

**접근** (출시 전)

1. 화면 캡처와 화질이 낮은 사진(NIMA 화질 4점 미만)을 먼저 뺀다.
2. 미적 점수가 높은 순서로 세운다.
3. 앞에서부터 MobileNetV3-Small로 종류(일반, 문서, 캡처, 가격표, 모니터, 실수, 신분증)를 보고, 처음 통과한 일반 사진을 고른다. 사용자가 iPhone 사진 앱에서 즐겨찾기로 지정한 사진이 있으면 그 사진부터 본다.

**결과** (출시 전)

![잘못 뺀 일반 사진 1.75%에서 0.58%, 처리 시간 9.49초에서 3.58초](docs/figures/yearbook-validation.png)

처리 시간이 준 것은 대부분 화면 캡처 57장을 분석 전에 뺀 효과다. 시간은 iPhone의 Expo Go에서 11월 사진 92장으로 쟀고, 배포용 앱에서는 아직 다시 재지 않았다.

자세히: [이어북 구현 상세](docs/engineering/yearbook.md), [측정 기록](docs/yearbook-performance.md)

### 2-3. 저장만 했던 올해: 캡처에서 하고 싶던 일 꺼내기

**문제 다시 정의하기**

| 처음 | 바꾼 뒤 | 이유 |
| --- | --- | --- |
| 생성 모델로 제목 쓰기 | 읽은 글자에서 제목 구간 추출 (Span Extraction) | 화면에 없는 말이 나올 수 있다 |
| 줄 하나 고르기 (Line Classification) | 줄 경계와 상관없이 구간 고르기 | 두 줄로 나뉜 이름의 한쪽을 잃는다 |

**모델**: KoELECTRA-small 위에 GlobalPointer를 얹어, 제목이 될 구간(Span)을 시작과 끝의 짝으로 한 번에 점수 매긴다. 화면 분류, 관심사, 행동도 함께 학습하고(Multi-task), 시드만 다른 모델 다섯 개의 점수를 평균한다. 글자는 iPhone이 읽어서 보낸다([3. 시스템 구조](#3-시스템-구조)).

![캡처 모델 흐름: 캡처, 글자 읽기, 뜻 이해하기, GlobalPointer, 결과](docs/figures/capture-model-flow.png)

<details>
<summary><b>모델 구조와 학습 목표 자세히 보기</b></summary>

![캡처 모델 구조: KoELECTRA-small 12층, 숨김 판단, GlobalPointer, 구간 분류](docs/figures/capture-model-structure.png)

<sub>그림의 글자와 점수판 색은 이해를 돕는 예시다.</sub>

```
L_span  = log(1 + Σ_neg exp(s)) + log(1 + Σ_pos exp(−s))
L_total = L_cls + L_span + 0.5 (L_category + L_action + L_aux)
```

앞의 항은 정답이 아닌 구간의 점수를 내리고, 뒤의 항은 정답 구간의 점수를 올린다. 학습 파라미터 1,411만 개를 모두 학습했다. 0.5는 처음부터 쓴 고정값이고 다른 값과 비교하지 않았다.

</details>

**실험에서 배운 것**: 처음 보는 사이트에서는 구조를 바꾸거나 합성 화면을 더하는 것보다, 실제 화면을 더한 것이 효과가 있었다.

| 시도 | 결과 | 판단 |
| --- | --- | --- |
| GlobalPointer로 교체 | 100장당 오노출이 학습한 사이트에서 33.8 → 9.8장, 처음 보는 사이트에서는 6.0 → 6.0장 | 새 사이트에서는 개선을 확인하지 못함 |
| 합성 화면 823장 추가 | 합성 평가 19.8 → 66.1%, 처음 보는 사이트의 오노출은 6.0 → 10.3장 | 합성 점수는 올랐지만 실제 화면은 나빠짐 |
| **새 사이트 113곳의 실제 화면 680장 추가** | 아래 결과 | **운영 모델 d5-v1로 채택** |

**결과**: 관심 없는 캡처를 덜 보여 주는 것을 우선했고, 찾아낸 제목은 줄지 않았다.

| 학습에 없던 사이트 100곳, 563장 | 이전 모델 gp2-v1 | 운영 모델 d5-v1 | 변화 |
| --- | --- | --- | --- |
| 관심 없는데 보여 준 캡처 (오노출) | 97장 | **39장** | **59.8% 감소** |
| End-to-end Precision: 보여 준 화면 중 제목까지 맞힌 비율 | 31.6% (61/193) | **47.4%** (65/137) | **+15.8%p** |
| End-to-end Recall: 보여 줘야 할 화면 중 제목까지 맞힌 비율 | 44.2% (61/138) | 47.1% (65/138) | 유의한 차이 미확인 (95% 구간 −5.3에서 +11.6%p) |

![오노출 100장당 17.2장에서 6.9장, 59.8% 감소](docs/figures/capture-results.png)

- 기준값(Threshold)만 엄격하게 바꿔 얻은 결과가 아니다. 평가와 분리한 검증 캡처에서 이전 모델과 같은 Recall이 되도록 기준값을 정한 뒤 비교했다.
- 59.8%는 잘못 보여 준 화면 수의 상대 감소율이고, 정확도가 그만큼 올랐다는 뜻이 아니다.
- 다섯 모델을 평균한 값이다. 모델 하나씩 비교하면 100장당 평균 15.4장에서 12.1장으로 개선 폭이 작다.
- 평가 라벨은 AI가 붙였고 사람이 검수하지 않았다. 실제 사용 캡처 63장에서는 3장으로 같아 개선을 확인하지 못했다.

자세히: [캡처 분석 구현 상세](docs/engineering/screenshot-analysis.md), [OCR 실험](ml/experiments/2026-12-03-saved-screenshot-slots/README.md)

---

## 3. 시스템 구조

분석에 필요한 정보만 서버로 보낸다. 기기에서 끝낼 수 있는 일은 iPhone에서, 두 사람의 사진을 함께 봐야 하는 일은 서버에서 한다.

![올해 우리는 시스템 아키텍처](docs/figures/system-architecture.png)

| 정보 | 어디로 가나 |
| --- | --- |
| 이어북용 사진첩 | iPhone 밖으로 나가지 않는다 |
| 잇기에 고른 사진 | 축소본만 비공개 저장소로. 저장 전에 위치가 든 EXIF를 지우고, 두 사람이 모두 공개를 승인하기 전에는 친구에게 보내지 않는다 |
| 캡처 | iPhone이 읽은 글자만 보낸다. 분석이 끝나면 서버에서 글자도 지운다 |

**캡처의 글자 읽기(OCR)는 서버에서 iPhone으로 옮겼다.** 캡처 이미지를 보내지 않아도 되고, 서버는 장당 가장 오래 걸리던 글자 읽기를 하지 않는다. 맥미니에서 잰 시간은 서버 OCR이 장당 284ms, 모델 계산이 29ms였다(이전 모델 gp2-v1).

| 앱 버전 | 글자 읽기 | 서버로 가는 것 | 정보 추출 |
| --- | --- | --- | --- |
| **1.2.0부터** (지금) | iPhone의 Apple Vision | 글자와 위치 | KoELECTRA + GlobalPointer |
| 1.1.0 이하 (하위 버전 호환) | 서버의 RapidOCR | 캡처 이미지. 분석이 끝나면 지운다 | 같은 모델 |

자세히: [시스템 구조와 운영 상세](docs/engineering/infrastructure.md), [캡처 API 계약](docs/shots-api.md)

---

## 4. 서비스 엔지니어링

### 4-1. 비동기 서빙

API 서버는 작업을 대기열에 넣고 바로 응답한다. 워커는 작업이 생기면 켜지고 5분 동안 비면 스스로 끝난다. 대신 분석 시작이 약 20–40초 늦다.

![사진 제출부터 푸시 알림까지 여덟 단계](docs/figures/async-serving.png)

### 4-2. 동시성 제어

별도 메시지 큐 없이 PostgreSQL의 행 잠금으로 작업 대기열을 만들었다.

| 문제 | 해결 방법 | 확인한 것 |
| --- | --- | --- |
| 두 사람이 동시에 제출하면 작업이 두 개 생기거나 안 생길 수 있다 | `SELECT … FOR UPDATE`로 방 행을 잠가 제출을 차례로 처리한다 | 동시 제출 30번 모두 작업 1개 |
| 여러 워커가 같은 작업을 잡을 수 있다 | `FOR UPDATE SKIP LOCKED`로 잠긴 작업을 건너뛰고, `queued`일 때만 `processing`으로 바꾸는 조건부 `UPDATE`로 한 번 더 막는다 | 워커 8개, 작업 300개, 중복 처리 0건 |
| 워커가 분석하다 꺼질 수 있다 | 시작한 지 10분이 넘은 작업을 다음 상태 확인 때 정리한다. 10분에 맞춰 멈추는 감시 프로세스는 없다. 잇기는 앱이 방이나 작업을 조회할 때 실패로 바꾸고 두 사람에게 알려 다시 시도하게 한다. 캡처는 앱이 조회하거나 워커가 다음 작업을 찾을 때 다시 줄에 세운다(작업은 최대 3번) | 자동 테스트 |

![동시 제출 30번 모두 작업 1개, 워커 8개가 작업 300개를 중복 없이 처리](docs/figures/concurrency.png)

**한계**: 중복 처리 0건은 로컬 PostgreSQL의 정상 실행에서 확인한 결과이고, exactly-once를 보장한다는 뜻이 아니다. 워커가 꺼진 뒤 다시 시도하면 같은 분석이 또 실행될 수 있다. 시간이 지나 실패로 바뀐 작업의 늦은 결과는 저장하지 않는다.

코드: [`server/app/photos.py`](server/app/photos.py), [`server/app/analysis.py`](server/app/analysis.py), [`server/app/shot_analysis.py`](server/app/shot_analysis.py)

### 4-3. GPU 없는 효율

두 사람의 사진을 모두 짝지으면 비교할 쌍이 너무 많고, 잘못된 쌍이 사슬처럼 이어진다. 값싼 비교로 먼저 줄이고 남은 쌍만 정밀하게 본다.

1. **시간으로 거르기 (Temporal filter)**: 두 사람이 찍은 때가 앞뒤 30분 안에서 겹치는 사진만 남긴다.
2. **닮은 사진 고르기 (Global retrieval)**: 사진마다 MegaLoc 전역 벡터가 가장 비슷한 10장(Top-10)만 고른다.
3. **조각으로 정밀 비교 (Patch matching)**: 남은 쌍만 529 × 529 양방향 Chamfer로 같은 공간인지 판정한다.

![모든 쌍, 시간으로 거르기, 닮은 사진 고르기, 조각으로 정밀 비교](docs/figures/candidate-filtering.png)

<sub>93–95%는 348장 시험(실사진 60장, 파노라마로 만든 방해 사진 288장), 약 54초는 60장씩 두 명이 같은 날 찍은 방을 로컬 CPU 2코어로 잰 값이다. 사진 내려받기와 워커가 켜지는 시간은 빠져 있다.</sub>

### 4-4. 모델 배포와 재현성

실험에서 고른 모델이 서버에서도 같은 답을 내고, 문제가 생기면 되돌릴 수 있게 했다.

| 단계 | 하는 일 |
| --- | --- |
| **버전 고정** | 가중치는 Hugging Face에 두고 Commit Hash로 고정한다. 저장소가 바뀌어도 서버는 정해 둔 버전만 받는다 |
| **무결성 검증** | 받은 가중치의 SHA-256을 이 저장소에 적어 둔 값과 대조하고, 다르면 멈춘다 |
| **빌드 때 내려받기** | 워커 Docker 이미지를 만들 때 미리 받는다. 실행 중에는 Hugging Face에 접속하지 않는다(`HF_HUB_OFFLINE=1`) |
| **되돌리기 (Rollback)** | 캡처 모델은 이전 버전 gp2-v1도 이미지에 함께 넣었다. 설정값 `SHOT_MODEL_VERSION`만 바꿔 배포하면 기준값까지 함께 돌아간다 |
| **실험과 서버의 일치 확인** | 잇기는 ETH3D 점수 차이가 0.001 이하였고, 캡처 d5-v1은 1,628장의 숨김, 제목, 후보, 행동이 모두 같았다 |

자세히: [모델 배포 상세](docs/engineering/infrastructure.md#모델-배포와-재현성), [`server/Dockerfile.worker`](server/Dockerfile.worker)

### 4-5. 운영비와 확장 계획

| 가입자 | 가정 | 서버 구성 (계획) | 예상 월 운영비 |
| --- | --- | --- | --- |
| 지금 | 한 달에 방 100개 분석 | API와 워커를 필요할 때만 켬 | 약 $1–3 |
| 100명 | 동시 접속 10명, 동시 분석 3건 | API 1대, 워커 3대 | 약 $8 |
| 1,000명 | 동시 접속 100명, 동시 분석 25건 | API 4대, 전용 CPU 워커 6대 | 약 $93 |
| 10,000명 | 동시 접속 1,000명, 동시 분석 250건 | 전용 CPU API 2대, 전용 CPU 워커 26대 | 약 $470 |

![지금 월 $1–3, 가입자 100명 $8, 1,000명 $93, 10,000명 $470 추정](docs/figures/operating-cost.png)

<sub>모두 2026-12-26 공식 가격표로 계산한 추정이고 실제 청구액이 아니다. 100명부터는 사진을 Cloudflare R2에 두는 기준이다. <a href="docs/engineering/infrastructure.md#비용과-실행-방식">계산 가정</a></sub>

자세히: [시스템 구조와 운영 상세](docs/engineering/infrastructure.md), [배포 안내](docs/deploy.md)

---

## 5. 검증과 한계

**무엇으로 확인했나**

| | 평가 데이터 | 결과를 읽을 때 알아 둘 점 |
| --- | --- | --- |
| **잇기** | 학습에 쓰지 않은 공개 데이터 ETH3D, 팀 실사진 | 실제 사용자의 사진으로는 아직 재지 않았다 |
| **이어북** | 모니터 241장, 일반 사진 343장 | 문서나 실수 촬영 같은 나머지 종류는 따로 검증하지 않았다 |
| **저장만 했던 올해** | 학습에 없던 사이트 100곳의 563장 | AI 라벨 기준이다. 제목 위치와 화면 틀에 기대는 경향이 남아 있다 |
| **동시성, 처리 시간** | 로컬 PostgreSQL, 로컬 2코어 CPU | 운영 서버에 분석을 한꺼번에 몰아넣는 시험은 하지 않았다 |

**채택하지 않은 실험**도 남겨 두었다: [잇기](docs/engineering/linking.md#시도했지만-채택하지-않은-것), [이어북](docs/engineering/yearbook.md#고르는-방식-비교-공개-사진-100장-windows-cpu), [저장만 했던 올해](docs/engineering/screenshot-analysis.md#여기까지-온-과정), [날짜별 기록](ml/experiments/README.md)

**한계와 다음 단계**

| | 지금의 한계 | 다음 단계 |
| --- | --- | --- |
| **검증** | 공개 데이터와 팀 사진으로만 확인했다 | 동의한 사용자의 사진과 후기로 정확도를 다시 잰다 |
| **정확도** | 비슷한 실내를 혼동하고, 두 휴대폰의 시각이 다르면 찾지 못한다 | 비슷한 장소 사진으로 다시 평가하고 시간 차이를 보정한다 |
| **사용 범위** | iPhone에서 두 사람만 쓸 수 있다 | 그룹 회고와 안드로이드로 넓힌다 |

회고를 완성하려면 친구가 필요해서 초대가 자연스럽게 생길 것으로 기대하지만, 아직 측정하지 않았다.

---

## 팀

| <img width="96" alt="조대흠 캐릭터" src="docs/images/team/daeheum.png" /> | <img width="96" alt="권유철 캐릭터" src="docs/images/team/yucheol.png" /> | <img width="96" alt="김예령 캐릭터" src="docs/images/team/yeryeong.png" /> | <img width="96" alt="송우경 캐릭터" src="docs/images/team/wookyung.png" /> |
| :---: | :---: | :---: | :---: |
| **조대흠** (팀장)<br>[@damisoda](https://github.com/damisoda) | **권유철**<br>[@kwonyc11](https://github.com/kwonyc11) | **김예령**<br>[@rub2un](https://github.com/rub2un) | **송우경**<br>[@ubermensch4](https://github.com/ubermensch4) |
| AI 모델링, 서비스 통합 | 이어북, 온디바이스 AI | 프론트엔드 | 백엔드, 서버 운영 |
| 같은 순간 찾기 모델<br>캡처 정보 추출 모델<br>모델, 앱, 서버 연결과 출시 | 이어북 추천 기능<br>사진 분류 기능<br>온디바이스 최적화 | 앱 화면 개발<br>UI와 아이콘 디자인<br>공유와 알림 기능 | 회원과 방 관리<br>분석 요청 처리<br>서버 배포와 운영 |

**협업**: Jira(KAN)로 작업을 나누고, `develop`에서 이슈 키를 넣은 브랜치를 만들어 PR로 합친다. `main`은 데모와 배포에 쓰는 안정 브랜치다.

**문의**: rewindus.team@gmail.com

---

## 실행 방법

**앱** (Node.js 22.13 이상)

```bash
cd app
npm ci
cp .env.example .env      # EXPO_PUBLIC_DEMO=1 이면 키와 서버 없이 예시 모드
npx expo start --go       # 아이폰 Expo Go로 QR 스캔
```

예시 모드는 앱 안의 Mock Backend(`src/dev/demoBackend.js`)로 가입부터 회고까지 이어진다. Apple 로그인, 푸시, 이어북 모델은 개발 빌드가 필요하다([앱 안내](app/README.md)).

**서버** (Python 3.12)

```bash
cd server
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload    # http://127.0.0.1:8000/docs
pytest
```

로컬 기본값(`ANALYSIS_RUNNER=inline`, `LINKING_ENGINE=fake`, `SHOT_ANALYZER=mock`)은 모델 없이 전체 흐름을 확인하는 Mock Inference다. 실제 모델은 `pip install -r requirements-model.txt` 뒤 `.env`에 `ANALYSIS_RUNNER=worker`, `LINKING_ENGINE=model`, `SHOT_ANALYZER=model`을 두고 `python -m app.worker`로 돌린다. 캡처 모델은 비공개 저장소라 읽기 권한이 있는 `HF_TOKEN`이 필요하다. 자세한 순서는 [서버 안내](server/README.md)에 있다.

**테스트** (2026-12-27, `develop`): 서버 608개 통과, 10개 건너뜀. 앱 로직 98개 통과.

## 저장소와 문서

```
Our-year/
├── app/          # iOS 앱 (Expo, React Native). modules/에 Swift 모듈
├── server/       # API 서버와 분석 워커 (FastAPI), SQL 마이그레이션, 테스트
├── ml/           # 잇기 모델 카드, 이어북 기준선, 날짜별 실험 기록
├── data/         # 데이터 형식, 라벨링 가이드 (실제 사진 없음)
└── docs/         # 구현 상세, API 계약, 배포, 심사, 기록
```

| 영역 | 기술 |
| --- | --- |
| 앱 | Expo SDK 58, React Native 0.88, Swift 네이티브 모듈(PhotoKit, AVFoundation), react-native-fast-tflite |
| 서버 | Python 3.12, FastAPI, SQLAlchemy, Supabase(PostgreSQL, Storage, Auth) |
| AI | PyTorch, Transformers, MegaLoc + LoRA, KoELECTRA-small + GlobalPointer, NIMA, MobileNetV3-Small, Apple Vision(글자 읽기), RapidOCR(1.1.0 이하 앱용) |
| 운영 | Fly.io(도쿄), Docker, Hugging Face Hub, EAS Build와 Update, Expo 푸시 |

| 목적 | 문서 |
| --- | --- |
| 구현 상세 | [잇기](docs/engineering/linking.md), [이어북](docs/engineering/yearbook.md), [저장만 했던 올해와 버킷리스트](docs/engineering/screenshot-analysis.md), [시스템 구조와 운영](docs/engineering/infrastructure.md) |
| API 계약 | [잇기](docs/linking-api.md), [캡처와 버킷리스트](docs/shots-api.md), [공유 링크](docs/share-api.md) |
| 모델과 실험 | [잇기 모델 카드](ml/linking/v1/README.md), [이어북 추천 기준선](ml/picking/README.md), [실험 기록](ml/experiments/README.md) |
| 운영 | [배포 안내](docs/deploy.md), [탈퇴하면 지워지는 데이터](docs/data-deletion.md), [서버 오류 알림](docs/error-monitoring.md), [App Store 심사 준비](docs/app-review.md), [개인정보 매니페스트](docs/privacy-manifest.md) |
| 개발 기록 | [공용 메모리](docs/project-memory.md): 작업별 구현 기록과 결정 |

공개 저장소라 실제 개인 사진, 위치 정보, 키는 커밋하지 않는다.

**라이선스**: 잇기 v1 가중치 CC BY-SA 4.0(학습 사진 출처는 Hugging Face 저장소의 `TRAINING_DATA.md`), MegaLoc MIT, NIMA LiteRT Apache 2.0
