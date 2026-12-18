<div align="center">

<img width="96" alt="올해 우리는 앱 아이콘" src="https://github.com/user-attachments/assets/661cf66e-4ea7-46b4-ace6-f1112018f58d" />

# 올해 우리는

**친구와 내 사진첩에 흩어진 같은 순간을 찾아 이어 주는 연말 회고 iOS 앱**

[App Store](https://apps.apple.com/kr/app/id6845486393) &nbsp;|&nbsp; [잇기 모델 (Hugging Face)](https://huggingface.co/Damisoda/our-year-linking-v1) &nbsp;|&nbsp; [개인정보 처리방침](https://our-year-api.fly.dev/privacy)

iOS 16.4 이상 &nbsp;|&nbsp; 버전 1.1.0 &nbsp;|&nbsp; Expo, FastAPI, Supabase, PyTorch

<br />

<img width="19%" alt="초대" src="docs/images/screenshots/01-invite.jpg" />
<img width="19%" alt="잇기 회고 카드" src="docs/images/screenshots/02-linking-recap.jpg" />
<img width="19%" alt="이어북" src="docs/images/screenshots/03-yearbook.jpg" />
<img width="19%" alt="저장만 했던 올해" src="docs/images/screenshots/04-saved-screenshots.jpg" />
<img width="19%" alt="버킷리스트" src="docs/images/screenshots/05-bucket-list.jpg" />

</div>

<br />

두 사람이 각자 고른 올해 사진에서 **함께 있었던 순간**을 찾아, 서로의 시선으로 찍은 사진을 한 장의 회고 카드로 이어 줘요. 여기에 내 사진으로 만드는 이어북, 올해 캡처를 정리하는 「저장만 했던 올해」, 친구와 맞추는 내년 버킷리스트를 더했어요.

## 목차

1. [문제 정의](#1-문제-정의)
2. [기능 한눈에 보기](#2-기능-한눈에-보기)
3. [기능별 구현](#3-기능별-구현)
    - [3.1 잇기: 같은 순간 찾기](#31-잇기-같은-순간-찾기)
    - [3.2 초대: 앱이 없는 친구까지 같은 방으로](#32-초대-앱이-없는-친구까지-같은-방으로)
    - [3.3 이어북: 기기 안에서 고르는 월별 대표 사진](#33-이어북-기기-안에서-고르는-월별-대표-사진)
    - [3.4 저장만 했던 올해: 캡처 읽기와 분류](#34-저장만-했던-올해-캡처-읽기와-분류)
    - [3.5 내년 버킷리스트](#35-내년-버킷리스트)
    - [3.6 공유: 회고 카드, 영상, 공유 링크](#36-공유-회고-카드-영상-공유-링크)
    - [3.7 계정, 알림, 나가기와 탈퇴](#37-계정-알림-나가기와-탈퇴)
4. [시스템 구조](#4-시스템-구조)
5. [검증](#5-검증)
6. [로컬에서 실행하기](#6-로컬에서-실행하기)
7. [저장소 구조와 문서](#7-저장소-구조와-문서)

<br />

## 1. 문제 정의

### 사용자 문제

연말이면 한 해를 돌아보지만, 친구와 함께 보낸 순간은 **두 사람의 사진첩에 나뉘어** 남아 있어요. 내 사진첩에는 친구가, 친구 사진첩에는 내가 찍혀 있죠. 서로 사진을 주고받거나 공유 앨범에 하나씩 골라 올리지 않으면, 같은 순간을 상대가 어떻게 남겼는지 볼 수 없어요. 연말 결산 서비스도 대부분 한 사람의 기록만 다뤄요.

### 기술 문제

| 문제 | 왜 어려운가 | 우리가 택한 방법 |
| --- | --- | --- |
| **같은 순간 판정** | 두 사람이 서로를 찍으면 사진 속 인물이 다르고, 카메라 방향이 30~180° 반대예요. 일반 이미지 유사도는 "같은 사람, 같은 구도"에 강하고 "같은 공간, 반대 방향"에 약해요. | 장소 인식 모델 MegaLoc을 **반대 방향 쌍**으로 추가 학습하고, **사람 영역을 빼고 배경끼리** 비교해요. 촬영 시각으로 먼저 좁혀요. |
| **위치 정보 없이** | GPS는 실내와 같은 건물 안에서 부정확하고, 친구에게 위치를 넘기는 부담이 커요. | 서버는 위치를 받지 않고 **촬영 시각과 사진 내용**만 써요. 파일 속 EXIF도 저장 전에 지워요. |
| **오탐의 비용** | 함께 있지 않았던 순간을 이으면 관계에 상처가 될 수 있어요. | 오탐을 가장 중요한 지표로 두고 기준값을 정했어요. 애매한 쌍은 자동으로 잇지 않고 **확인 질문**으로 보여 주고, **두 사람이 모두 「맞아요」** 해야 회고에 넣어요. |
| **사진 공개 범위** | 친구에게 어떤 사진이 보일지 사용자가 통제해야 해요. | 후보마다 **양쪽 공개 승인**을 받기 전에는 친구 사진 ID, 미리보기, 촬영 시각을 응답에서 빼요. |
| **비교 규모** | 300장씩이면 두 사람 사이 쌍이 9만 개예요. | 사건 단위로 나누고 겹치는 사건만, 사진마다 **비슷한 10장만** 정밀 비교해 쌍을 5~7%로 줄였어요. |
| **사진첩 전체 분석** | 이어북은 1년치 사진첩 전체를 봐야 하는데, 이걸 서버로 올릴 수는 없어요. | 이어북 모델은 **기기 안**에서 돌려요. |
| **캡처 글자 잡음** | 화면 전체를 OCR하면 상태바, 버튼, 댓글 같은 잡음이 41%였어요. | 줄 단위 OCR 뒤 **제목이 될 구간을 고르는 작은 모델**을 학습했어요. |

<br />

## 2. 기능 한눈에 보기

| 기능 | 사용자가 하는 일 | 처리 위치 | 핵심 기술 |
| --- | --- | --- | --- |
| 잇기 | 친구와 사진을 60장씩 내고, 같은 순간을 확인해 회고 카드를 받아요 | 서버 분석 워커 | MegaLoc + LoRA, 시간 사건 분할, 대기열 워커 |
| 초대 | 링크 하나로 친구를 방에 들여요 | API, 앱 | 유니버설 링크, 클립보드 이어 주기 |
| 이어북 | 열두 달을 한 장씩 채우고 영상으로 내보내요 | 기기 안 | EfficientDet-Lite0, NIMA(TFLite), AVAssetWriter |
| 저장만 했던 올해 | 올해 캡처를 올리면 관심사별로 묶어 보여 줘요 | 서버 분석 워커 | RapidOCR, KoELECTRA-small 앙상블 |
| 내년 버킷리스트 | 캡처에서 고른 할 일을 친구와 맞춰요 | API | 제목 정규화 매칭, 제안과 응답 |
| 공유 | 카드, 영상, 인스타그램 스토리, 공유 링크로 보내요 | 앱, API | view-shot, react-native-share, 양쪽 동의 링크 |

<br />

## 3. 기능별 구현

### 3.1 잇기: 같은 순간 찾기

<img align="right" width="240" alt="잇기 회고 카드 화면" src="docs/images/screenshots/02-linking-recap.jpg" />

**사용자 흐름**

1. 각자 2026년 사진을 최대 60장 골라 분석에 동의하고 제출해요.
2. 두 사람이 모두 내면 서버가 같은 순간 후보를 최대 24개 찾아요.
3. 후보마다 친구에게 보여 줄 내 사진을 골라요(공개 승인).
4. 두 사람이 모두 공개한 후보에 「맞아요」 또는 「아니에요」로 답해요.
5. 둘 다 「맞아요」한 순간만 빨랫줄에 걸린 회고 카드가 돼요.

<br clear="right" />

#### 사진 수집

- 앱은 사진첩에서 고른 사진의 **축소본과 촬영 시각**만 올려요. 사진 한 장씩 `POST /rooms/{id}/photos`로 올리고, 같은 `client_photo_id`를 다시 보내면 처음 저장한 사진을 그대로 돌려줘서 재시도해도 중복되지 않아요.
- 서버는 받은 사진을 저장하기 전에 세 가지를 해요.
    1. EXIF의 회전 표시대로 사진을 세워요(메타데이터를 지우면 방향 정보도 사라지기 때문에 먼저 해요).
    2. 긴 변을 1280px로 줄여요.
    3. EXIF(GPS 등) 메타데이터를 지워요(JPEG, PNG, WebP, HEIC).
- 파일은 Supabase Storage 비공개 버킷에 두고, 미리보기는 방 참여자 인증을 거친 API로만 내려가요.
- 제출(`POST /rooms/{id}/submit`)할 때 사진 분석 동의를 따로 기록해요. 같은 목록을 다시 보내면 그대로 성공하고, 다른 목록이면 409예요.
- 분석 대상은 한국 시각 2026년 1월 1일~12월 31일에 찍은 사진만이에요(`TARGET_YEAR`).

#### 분석 작업과 대기열

- 두 사람이 모두 제출하면 API 서버는 `jobs` 테이블에 작업을 `queued`로 넣기만 해요. 무거운 계산은 별도 프로세스인 분석 워커가 해요.
- 워커는 `SELECT ... FOR UPDATE SKIP LOCKED`와 조건부 UPDATE로 작업을 하나씩 가져가요. 워커를 여러 대 띄워도 작업 하나는 한 번만 처리돼요.
- 동시 제출 경쟁도 막았어요. 두 사람이 동시에 마지막 제출을 해도 작업은 하나만 생겨요.
- 멈춘 작업은 **분석 10분, 대기 1시간** 제한으로 나눠 판정해요. 넘기면 `analysis_failed`로 바꾸고 두 사람에게 푸시를 보내요. 사용자는 다시 시도하거나 다시 고를 수 있어요.

#### 같은 공간 판정 모델 v1

![잇기 처리 순서](ml/linking/v1/figures/v1_pipeline.svg)

```
제출 사진 → 2026년 사진만 → 촬영 시각으로 사건 나누기(120분 간격)
→ 두 사람 사건이 앞뒤 30분 안에서 겹치는 사진만 Storage에서 받기
→ 특징 뽑기(322×322, 14px 조각 529개) → 사진마다 비슷한 10장만 정밀 비교
→ 직접 판정(0.611) + 다리 판정(0.631)으로 묶기 → 두 사람 사진이 모두 있는 묶음 = 후보
→ 달마다 고르게 최대 24개
```

| 구성 | 내용 |
| --- | --- |
| 바탕 모델 | MegaLoc(DINOv2 ViT-B/14 + 요약층). 장소 인식(Visual Place Recognition)용 공개 모델 |
| 추가 학습 | 9~12번 블록 attention qkv에 LoRA(rank 8, alpha 16). 학습 숫자 98,304개, 파일 397KB |
| 학습 데이터 | 360° 파노라마 463장(Poly Haven CC0 189장, Wikimedia 274장). 식당, 카페, 야외 포함 |
| 학습 방식 | 파노라마 한 장에서 **방향이 30~180° 다른 조각 2장**을 같은 공간 쌍으로 두고, 70% 확률로 사람을 합성해 가림에도 버티게 했어요. InfoNCE(온도 0.03), 배치 8, 2,000스텝 |
| 같은 환경 점수 | 두 사진의 조각끼리 가장 비슷한 짝을 찾아 평균(chamfer). 사람 마스크가 있으면 조각의 절반 넘게 사람인 조각은 빼요 |
| 직접 판정 | 점수 0.611 이상이면 같은 공간 |
| 다리 판정 | 직접 닮지 않은 두 사진도, 둘 모두와 0.631 넘게 닮은 다른 사진이 있으면 같은 공간. 방향이 거의 반대인 쌍을 이어 줘요 |
| 확인 질문 | 자동으로 안 이어졌지만 서로 1순위이고 각자 2순위와 0.03 이상 차이 나면 「같은 곳에서 찍었나요?」로 물어요. 확실한 후보를 다 고른 뒤 남는 자리에만 넣어요 |
| 후보 고르기 | `pick_by_month`: 달마다 가장 좋은 후보 1개, 그다음 달마다 두 번째, 남는 자리는 점수 순. 한 해가 고르게 보이게 해요 |

**공개 데이터 ETH3D (학습에 쓰지 않음), 두 사진의 방향 차이별 정답률(%)**

| 모델 | 0~30° | 30~60° | 60~90° | 90~120° | 120~180° |
| --- | --- | --- | --- | --- | --- |
| 학습 전 MegaLoc | 98.6 | 91.7 | 51.4 | 36.2 | 29.1 |
| 이전 후보 run_g0 | 98.9 | 90.5 | 62.0 | 54.0 | 47.7 |
| **v1 (run_f1 시드 0)** | **99.4** | **94.9** | **67.2** | **60.0** | **56.0** |

- 반대 방향(120~180°) 정답률이 29.1%에서 56.0%로 올랐어요. 같은 설정의 시드 3개 모두 이전 후보의 시드 범위보다 높아서, 시드 운이 아니라 데이터를 늘린 효과로 봤어요.
- 처음 보는 장소 6곳, 사진 22장을 기준값을 바꾸지 않고 넣었을 때 다른 장소와 잘못 묶인 경우는 0건이었어요.
- 다리 판정 여유를 +0.01에서 +0.02로 올려, 찾는 수는 그대로 두고 다리로 생긴 오탐을 12건에서 0건으로 줄였어요.

**규모 처리 (두 사람 348장 시험)**

| 방식 | 정밀 비교 쌍 | 다른 장소가 섞인 묶음 |
| --- | --- | --- |
| 전부 비교 | 30,275쌍 | 4개 |
| **사건 겹침 + 사진마다 10장** | **1,579~2,102쌍 (5~7%)** | **0개** |

- 서버 처리 시간(사진 60장 × 2명, 모두 같은 저녁에 몰린 최악의 경우): CPU 4코어 약 33초, 2코어 약 58초, 1코어 약 100초. 최대 메모리 약 2.9GB라 워커는 4GB로 잡았어요.
- 두 기기의 촬영 시각은 UTC로 맞춰야 해요. 실험에서 시계가 45분 넘게 어긋나면 같은 순간을 거의 찾지 못했어요.

**시도했지만 채택하지 않은 것**

| 실험 | 결과 | 판단 |
| --- | --- | --- |
| [LightGlue 재정렬](ml/experiments/2026-11-25-linking-lightglue-rerank/README.md) | MegaLoc 상위 5개를 특징점 일치 수로 재정렬하면 R@1이 83에서 87로 올랐어요(질의당 약 0.9초) | 현재 서버 흐름은 v1 점수만 써요 |
| [휴대폰 사진 변형 학습](ml/experiments/2026-11-28-linking-phone-augmentation/README.md) | 세 가지 변형 모두 AUC 0.984~0.985로 v1과 같았어요. 일부는 오탐을 줄였지만 같은 장소도 덜 찾았어요 | v1 유지 |
| [어두운 사진에 다른 모델](ml/experiments/2026-11-28-linking-phone-augmentation/README.md) | 오탐 1건이 줄었지만 계산이 2배 | 보류 |

**모델 배포 방식**

- 가중치는 저장소에 넣지 않고 Hugging Face [`Damisoda/our-year-linking-v1`](https://huggingface.co/Damisoda/our-year-linking-v1)에 둬요. 서버는 **커밋 해시를 고정**해 받고 SHA-256을 대조해요. 워커 Docker 이미지를 만들 때 미리 받아 두고, 실행할 때는 `HF_HUB_OFFLINE=1`로 내려받지 않아요.
- 처리 흐름(`pipeline.py`, `router.py`, `config.json`)은 `ml/linking/v1/`과 `server/app/linking_v1/`에 같은 파일을 둬요. 테스트가 두 파일이 바이트까지 같은지, 서버 판정이 모델 카드의 판정과 같은지 확인해요.
- `scripts/linking_verify_eth3d.py`로 서버 경로 점수와 모델 카드 사용법 점수가 0.001 안으로 같은지 확인해요.

**남은 한계**

- 노란 조명에 나무 테이블이 있는 비슷한 식당끼리 잘못 이어질 수 있어요.
- 천장 사진, 큰 셀카처럼 겹치는 배경이 적은 쌍은 자동으로 잇지 못하고 확인 질문으로 넘겨요.
- 서버는 사람 마스크(`person_mask`)를 받아 점수에서 빼는 기능을 갖췄지만, 앱이 iPhone Vision으로 마스크를 만들어 보내는 일(KAN-46)은 아직이에요. 지금은 마스크 없이 점수를 내요.
- 야외 실사진 평가가 아직 적어요.

#### 공개 승인과 같은 순간 확인

방과 후보의 상태를 서버가 관리하고, 앱은 방 상태만 보고 다음 화면을 정해요. 화면 판단 표는 [잇기 API 계약](docs/linking-api.md#화면과-상태)에 있어요.

```
awaiting_submission ──(두 사람 제출)──▶ analyzing ──┬──▶ reviewing ──▶ recap_ready
        ▲                                         ├──▶ no_candidates
        └──────────(다시 고르기)────────────────── └──▶ analysis_failed ──(다시 시도)──▶ analyzing
```

| 후보 상태 | 조건 |
| --- | --- |
| `awaiting_visibility` | 한 사람 이상이 아직 공개 여부를 정하지 않음 |
| `awaiting_confirmation` | 두 사람 모두 공개, 같은 순간 확인이 남음 |
| `confirmed` | 두 사람 모두 `same_moment`. 회고에 들어가요 |
| `excluded` | 공개 거절(`not_shared`) 또는 `different_moment` |

- **공개 전 정보 차단**: 두 사람이 모두 공개하기 전에는 응답에 친구 사진 ID, 미리보기 경로, 촬영 시각이 들어가지 않아요.
- **거절은 보이지 않게**: 내가 공개를 거절하거나 거둔 후보는 친구 목록과 회고, 후보 수에서 아예 빠져요. 친구는 그런 후보가 있었다는 것도 알 수 없어요.
- **다시 계산**: 회고가 나온 뒤에도 공개를 거두거나 다시 공개할 수 있고, 그때마다 서버가 방 상태를 다시 계산해요.
- **답 바꾸기**: 「아니에요」라고 답해도 친구가 답하기 전까지는 바꿀 수 있어요.
- **다시 고르기**: 누른 사람의 제출만 초기화하고 회차(`round`)를 올려요. 친구의 제출은 그대로예요.

<br />

### 3.2 초대: 앱이 없는 친구까지 같은 방으로

<img align="right" width="240" alt="친구 초대 화면" src="docs/images/screenshots/01-invite.jpg" />

- `POST /rooms`가 방과 8자 초대 코드를 만들어요. 코드가 우연히 겹치면 다시 만들어 저장해요.
- `GET /invites/{코드}`는 로그인 전에도 만든 사람 닉네임과 빈자리를 보여 줘요.
- 정원(`ROOM_CAPACITY`, 2명)은 방마다 저장하고, `(room_id, seat)` 유일 제약으로 동시에 들어와도 정원을 넘지 않아요.
- **유니버설 링크**: 공유하는 링크는 `https://our-year-api.fly.dev/i/<코드>`예요. 서버가 `/.well-known/apple-app-site-association`을 내려주고 앱의 `associatedDomains`에 등록해 두어서, 앱이 있으면 링크가 바로 초대 화면으로 열려요.
- **앱이 없을 때**: `/i/<코드>` 웹 페이지의 「앱 설치하고 방 들어가기」를 누르면 초대 문구를 클립보드에 복사하고 App Store로 보내요. 앱은 가입 마지막 단계에서 클립보드를 **한 번만** 읽고, 유효한 초대 코드가 있으면 그 방으로 이어 줘요(`app/src/invite/clipboardInvite.js`).
- **카카오톡 안 브라우저**: 유니버설 링크가 동작하지 않는 환경을 위해 `ouryear://invite/<코드>`로 바로 여는 버튼을 함께 둬요.
- 로그인 전에 링크를 열면 코드를 기억해 두었다가, 가입과 동의, 닉네임을 마친 뒤 이어서 들어가요.

<br clear="right" />

### 3.3 이어북: 기기 안에서 고르는 월별 대표 사진

<img align="right" width="240" alt="이어북 화면" src="docs/images/screenshots/03-yearbook.jpg" />

이어북은 1년치 사진첩 전체를 봐야 해서, **사진을 서버에 올리지 않고 휴대폰 안에서** 처리해요.

**추천 순서**

1. 잇기로 확정한 달은 그 사진을 그대로 쓰고 모델에 넣지 않아요.
2. 빈 달의 사진을 EfficientDet-Lite0 INT8로 검사해, 인물 점수 0.5 이상인 사진을 먼저 봐요.
3. NIMA 기술 점수(화질) 4점 이상을 통과한 사진 중 NIMA 미적 점수가 가장 높은 한 장을 골라요. 동점이면 사진 ID 순서예요.
4. 통과한 인물컷이 없으면 그 달의 나머지 사진에 같은 NIMA 기준을 적용해요.
5. 모델을 준비하지 못하면 촬영일 규칙으로 고르고 화면에 알려요.

<br clear="right" />

**구현**

| 부분 | 구현 |
| --- | --- |
| 사진 읽기 | 자체 Expo 네이티브 모듈 `yearbook-photos`(Swift, PhotoKit). 시스템 사진 선택창(`pickPhotos`)과 `PHImageManager`로 축소 이미지(`readThumbnail`)를 읽어요. iCloud에만 있는 사진이나 읽기 실패한 사진은 건너뛰고 계속 진행해요 |
| 모델 실행 | `react-native-fast-tflite`로 EfficientDet-Lite0 INT8과 NIMA(LiteRT MobileNet) 실행. Expo Go 시연에서는 WebAssembly로 실행해요 |
| 가중치 | 첫 실행에 고정 버전을 내려받아 SHA-256을 확인하고 앱 캐시에 저장해요. 그다음부터는 오프라인으로 돌아가요 |
| 이어북 영상 | 자체 네이티브 모듈 `yearbook-video`(Swift, `AVAssetWriter`). 앱이 그린 장면 이미지를 이어 1080×1920 MP4로 만들어요. 기기 안에서만 처리해요 |
| 함께한 달 바꾸기 | 잇기로 확인한 달은 지금 사진과 바꾼 뒤를 나란히 보여 주고, 달마다 유지할지 바꿀지 골라요 |

**측정 (iPhone 12 mini, 2026-12-10)**

| 사진 수 | 월별 추천 완료까지 |
| --- | --- |
| 401장 | 52.24초 |
| 1,025장 | 141.28초 |

추천 중 앱을 백그라운드로 보냈다 돌아와도 이어서 끝나는 것, 「선택한 사진만 허용」 권한에서도 끝나는 것을 실기기에서 확인했어요. 공개 사진 100장 비교에서는 인물 우선 방식이 열두 달을 모두 채우고 그중 10개월을 인물 사진으로 골랐어요(화질 점수만 쓸 때는 5개월). [측정 기록](docs/yearbook-performance.md), [추천 기준선(Python)](ml/picking/README.md)

<br />

### 3.4 저장만 했던 올해: 캡처 읽기와 분류

<img align="right" width="240" alt="저장만 했던 올해 화면" src="docs/images/screenshots/04-saved-screenshots.jpg" />

**업로드와 작업**

- 분석에 동의하면 앱이 올해 스크린샷을 **최근 것부터 한 장씩** 올려요. 같은 `client_shot_id`는 다시 올리지 않아서 중간에 멈춰도 이어서 올릴 수 있어요. 사용자당 2,000장까지 받아요.
- 작은 글씨를 읽어야 해서 캡처는 긴 변 3000px까지 그대로 두고(아이폰 캡처는 줄이지 않음), EXIF는 똑같이 지워요.
- 캡처 한 장마다 `shot_analysis` 작업을 만들어요. 워커는 사용자별로 최근 캡처부터 처리하고, **사용자 사이에 차례를 나눠** 한 사람이 2,000장을 올려도 다른 사람이 오래 기다리지 않게 해요.

<br clear="right" />

**모델 (`server/app/shot_model/`, 운영 버전 `gp2-v1`)**

```
캡처 → 긴 변 960px → RapidOCR(PP-OCRv5 mobile, 한국어)로 글자 상자 찾기
→ 읽기 전에 상태바, 탭바 자리, 아주 작은 글자 버리기 → 줄 단위 글자
→ KoELECTRA-small 다섯 개 평균: 제목이 될 구간을 통째로 점수 매기기 + 관심사 분류 + 관련 없음 확률(p_skip)
→ 화면당 제목 1개, p_skip 0.77 이상이거나 제목이 없으면 숨김
```

- 관심사는 음식, 여행, 공부, 문화생활, 취미, 쇼핑, 기타예요. 앱은 목록을 코드에 적지 않고 서버의 `GET /shots/categories`와 `category_version`을 받아서, 목록이 바뀌어도 앱과 저장된 결정이 깨지지 않아요.
- **모델 결과와 사용자 수정값을 따로 저장**해요. 다시 분석해도 사용자가 고친 제목, 활동, 숨김 복구는 유지돼요.
- 가중치는 비공개 Hugging Face 저장소에서 커밋 해시와 SHA-256으로 고정해 받아요(약 170MB). 모델 버전은 `SHOT_MODEL_VERSION`으로 바꿀 수 있어요.

**여기까지 온 과정**

| 단계 | 결과 | 다음 결정 |
| --- | --- | --- |
| [Apple Vision으로 화면 전체 읽기](ml/experiments/2026-12-02-saved-screenshot-ocr-pipeline/README.md) | 결과의 41%가 잡음. 리눅스 서버에서 쓸 수 없음 | 서버에서 도는 OCR로 바꾸기 |
| [RapidOCR + 앱별 템플릿](ml/experiments/2026-12-03-saved-screenshot-slots/README.md) | 맥미니 M4에서 장당 0.31초, 핵심 키워드 재현율 95~96% | 글자는 충분히 읽힘, 제목 고르기가 문제 |
| 규칙으로 제목 고르기 | 첫 제목 정답 67% | 모델 필요 |
| 작은 생성 모델(Gemma4 e2b) | 첫 제목 82%, 하지만 장당 0.67초, 메모리 7.5GB | 많은 사용자를 받기엔 무거움 |
| **KoELECTRA-small 앙상블** | 잇기 모델과 같은 4GB 워커에 함께 올릴 수 있는 크기 | 운영 채택(`final-ens-v1` → `n2-v1` → `gp2-v1`) |

<br />

### 3.5 내년 버킷리스트

<img align="right" width="240" alt="우리 버킷리스트 화면" src="docs/images/screenshots/05-bucket-list.jpg" />

- 캡처 상세의 「내년에 해 볼래요」가 버킷 항목을 만들어요(`POST /bucket/items`).
- **친구는 잇기 방을 같이 쓰는 사람**이에요. 버킷리스트만을 위한 친구 관계를 따로 만들지 않아요.
- **둘 다 저장한 항목 찾기**: 제목을 소문자로 바꾸고 띄어쓰기와 문장부호를 모두 지운 뒤 비교해요(`re.sub(r"[\W_]+", "", title.casefold())`). 「성수동 빵집 투어」와 「성수동빵집투어!」를 같은 항목으로 봐요.
- 둘 다 저장한 항목은 바로 우리 버킷리스트에 들어가고, 나만 저장한 항목은 친구에게 제안해요. 친구는 제안에 「좋아요」나 「다음에」로 답해요.
- 함께 한 일은 「했어요」로 표시해요.

<br clear="right" />

### 3.6 공유: 회고 카드, 영상, 공유 링크

<img align="right" width="240" alt="공유 화면" src="docs/images/screenshots/06-share.jpg" />

| 방법 | 구현 |
| --- | --- |
| 카드 이미지 | `react-native-view-shot`으로 손그림 테두리를 포함한 카드만 PNG로 찍어 사진 앱이나 iPhone 공유 창으로 보내요 |
| 이어북 영상 | 3.3의 `yearbook-video` 모듈로 만든 MP4. 만드는 동안 진행률을 보여 줘요 |
| 인스타그램 스토리 | `react-native-share`로 카드나 영상을 스토리 배경으로 보내요. Meta 앱 ID가 없거나 인스타그램이 없으면 공유 창으로 대신 보내요 |
| 공유 링크 | 앱이 없는 친구도 웹에서 회고 카드를 볼 수 있어요 |

<br clear="right" />

**공유 링크 설계** ([공유 링크 API](docs/share-api.md))

- 토큰은 `secrets.token_urlsafe(32)`로 만든 43자예요. 회고가 준비된 방(`recap_ready`)에서만 만들 수 있어요.
- **두 사람이 모두 동의해야 열려요.** 한 사람이 만들면 친구에게 동의 요청 푸시가 가요. 누구든 언제든 끌 수 있고, 30일이 지나면 닫혀요.
- 웹 페이지는 두 사람이 모두 「맞아요」한 순간만 보여 줘요. `noindex`이고, 카카오톡 미리보기를 위한 OG 태그를 넣었어요.
- 사진 응답은 `Cache-Control: private, no-store`라서 링크를 끄면 바로 볼 수 없어요.
- 동의 전, 끈 뒤, 만료, 없는 토큰은 **모두 같은 404**라서 링크 상태를 추측할 수 없어요. 없는 토큰을 1분에 30번 넘게 부르면 그 IP를 잠깐 막고(429), 접근 로그에서 토큰은 가려요.

<br />

### 3.7 계정, 알림, 나가기와 탈퇴

**로그인**

- 가입과 로그인은 앱이 Supabase Auth로 직접 해요(이메일, Sign in with Apple).
- 서버는 `Authorization: Bearer` 토큰을 Supabase가 공개한 **JWKS 공개 키(ES256, RS256)로 검증**하고 키를 캐시해요. 예전 방식(HS256)은 비밀값이 있을 때만 써요.
- JWKS 서버에 닿지 못하면 401이 아니라 **503**을 돌려줘요. 토큰 문제로 오해해 앱이 사용자를 로그아웃시키는 일을 막기 위해서예요.
- `GET /me`의 `needs_consent`, `needs_profile`로 앱이 동의, 프로필, 홈 중 첫 화면을 정해요. 약관 동의는 버전과 함께 쌓아서 기록해요.

**푸시 알림**

- Expo 푸시 서비스로 보내요. 앱이 로그인할 때마다 토큰을 등록하고, 로그아웃 전에 지워요.
- 종류: 친구 참여, 친구 제출, 분석 끝남(실패 포함), 친구 확인 마침, 회고 준비, 친구가 앨범을 나감, 공유 링크 동의 요청, 공유 링크 열림.
- 알림 data에는 `type`과 `room_id`만 넣어요. 앱은 누른 알림의 종류와 방 상태로 열 화면을 정해요.

**나가기와 탈퇴**

| 동작 | 서버가 하는 일 |
| --- | --- |
| 앨범 나가기 (`POST /rooms/{id}/leave`) | 나간 사람의 사진과 답만 지워요. 분석 뒤라면 두 사람이 확인한 회고 카드만 남은 사람 사진으로 보기 전용(`partner_left`)으로 남겨요. 마지막 사람이 나가면 방을 지워요 |
| 올린 사진 모두 삭제 (`DELETE /me/photos`) | 내 사진만 지우고 앨범은 남겨요 |
| 회원 탈퇴 (`DELETE /me`) | 방마다 나가기를 하고, 닉네임, 동의, 푸시 토큰, 캡처 파일, Supabase 로그인 계정을 지워요. Apple 가입자는 앱이 보낸 `authorizationCode`로 Apple 연결도 끊어요 |

**앱 배포**: EAS Build와 Submit으로 App Store에 올리고, 1.1부터는 `expo-updates`(EAS Update)로 JS 변경을 원격 업데이트해요. `runtimeVersion`은 앱 버전을 따라요.

<br />

## 4. 시스템 구조

![올해 우리는 Full stack 구조](docs/figures/fullstack-architecture.svg)

그림을 읽는 순서예요.

1. **로그인**: 앱이 Supabase Auth에 직접 로그인하고, 받은 JWT를 모든 API 요청에 붙여요. API 서버는 Supabase의 JWKS 공개 키로 토큰을 검증해요.
2. **요청**: 앱의 요청(사진 업로드, 제출, 공개 승인, 확인)은 모두 API 서버로 가요. API 서버는 사진을 Storage 비공개 버킷에, 상태를 PostgreSQL에 저장해요.
3. **분석**: 두 사람이 모두 제출하면 API 서버가 `jobs`에 작업을 넣고 Fly Machines API로 워커를 깨워요. 워커는 `SKIP LOCKED`로 작업을 가져가 Storage에서 사진을 읽고, 잇기나 캡처 모델을 돌린 결과를 DB에 써요.
4. **알림**: API 서버와 워커가 Expo 푸시로 알림을 보내고, Expo가 APNs를 거쳐 iPhone에 전달해요.
5. **웹**: 앱이 없는 친구는 API 서버가 직접 내려주는 초대 페이지(`/i`)와 공유 링크 페이지(`/s`)를 브라우저로 열어요.
6. **모델**: 워커 이미지를 만들 때 Hugging Face에서 고정 커밋의 가중치를 받아 넣어요. 실행 중에는 내려받지 않아요.
7. **기기 안**: 이어북 추천(EfficientDet-Lite0, NIMA)과 영상 만들기는 iPhone 안에서 끝나서 서버 그림에 화살표가 없어요.

그림의 원본은 [docs/figures/fullstack-architecture.html](docs/figures/fullstack-architecture.html)이에요. 고친 뒤 SVG로 다시 내보내요.

| 구성 | 역할 | 실행 환경 |
| --- | --- | --- |
| iOS 앱 (`app/`) | 화면, 사진 선택과 업로드, 이어북 추천과 영상 | Expo SDK 58, React Native 0.88, 자체 Swift 모듈 2개 |
| API 서버 (`server/app/`) | 인증, 방, 사진, 후보, 회고, 캡처, 버킷리스트, 공유 링크, 푸시 | FastAPI, Fly.io 도쿄 `nrt`, shared-cpu-1x 512MB |
| 분석 워커 (`server/app/worker.py`) | 잇기 분석과 캡처 분석 | 같은 코드베이스, Fly.io 도쿄, shared-cpu-2x 4GB, GPU 없음 |
| Supabase | PostgreSQL, 비공개 Storage, Auth | 도쿄 리전, SQL 마이그레이션 13개 |
| 외부 | Expo 푸시, Hugging Face(가중치) | |

**비용을 위한 설계**

| | 필요할 때만 켜기 (지금) | 항상 켜 두기 |
| --- | --- | --- |
| 월 비용 | 약 $1~3 | 약 $38 |
| 동작 | API는 요청이 없으면 멈추고, 워커는 대기열이 5분 비면 스스로 끝나요. API가 작업을 넣을 때 Fly Machines API로 워커를 다시 켜요 | 늘 켜 둠 |
| 대가 | 분석 시작이 20~40초 늦어요 | 바로 시작 |

- 워커 1대(2코어)는 60장씩 두 사람 방 하나를 최악 약 1분에 처리해요. 연말 몰림 때 항상 켜 두기로 바꾸고 워커를 늘리는 기준은 [배포 안내](docs/deploy.md#워커-늘리기와-연말-몰림-대비)에 있어요.
- 호스팅은 Fly.io(도쿄, 초 단위 과금, 꺼 두면 디스크값만), Render(싱가포르, 4GB $85), AWS Lightsail(도쿄, $24, 서버 직접 관리)을 비교해 골랐어요.

<br />

## 5. 검증

| 대상 | 방법 | 결과 |
| --- | --- | --- |
| 서버 | `pytest` (메모리 SQLite, 가짜 저장소, 테스트 안에서 만든 키로 서명한 토큰) | 481개 통과, 8개 건너뜀 (2026-12-18, Python 3.12) |
| 동시성 | 로컬 PostgreSQL에서 두 사람 동시 제출 30번 | 매번 작업 1개 |
| 대기열 | PostgreSQL에서 워커 8개, 작업 300개 | 모든 작업이 한 번씩만 처리됨 |
| 모델 일치 | 서버 경로와 모델 카드의 ETH3D 점수 비교 | 차이 0.001 이하 |
| 이어북 | iPhone 12 mini 실기기 | 1,025장 141.28초, 백그라운드 복귀와 제한 권한 통과 |
| 앱 로직 | `node --test` (사진 날짜 고르기, 이어북 추천, 푸시 이동, 공유 링크 화면, 영상 장면) | `app/src/**/*.test.mjs` |

<br />

## 6. 로컬에서 실행하기

**앱** (Node.js 22.13 이상)

```bash
cd app
npm ci
cp .env.example .env      # EXPO_PUBLIC_DEMO=1 이면 키와 서버 없이 예시 모드
npx expo start --go       # 아이폰 Expo Go로 QR 스캔
```

예시 모드는 앱 안의 가짜 서버(`src/dev/demoBackend.js`)로 가입부터 회고까지 이어져요. Apple 로그인, 푸시, 이어북 모델은 개발 빌드가 필요해요([앱 안내](app/README.md)).

**서버** (Python 3.12)

```bash
cd server
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload    # http://127.0.0.1:8000/docs
python -m app.worker             # 분석 워커 (ANALYSIS_RUNNER=worker일 때)
pytest
```

로컬 기본값(`ANALYSIS_RUNNER=inline`, `LINKING_ENGINE=fake`, `SHOT_ANALYZER=mock`)은 모델 없이 촬영 시각만 보는 가짜 분석이라 전체 흐름을 바로 확인할 수 있어요. 실제 모델은 `pip install -r requirements-model.txt` 뒤 워커에서 `LINKING_ENGINE=model`, `SHOT_ANALYZER=model`로 켜요([서버 안내](server/README.md)).

<br />

## 7. 저장소 구조와 문서

```
Our-year/
├── app/                  # iOS 앱 (Expo, React Native)
│   ├── modules/          # Swift 네이티브 모듈: yearbook-photos, yearbook-video
│   └── src/              # screens, api, auth, photos, rooms, shots, invite, share, push
├── server/               # API 서버와 분석 워커 (FastAPI)
│   ├── app/              # 라우터, worker.py, linking_v1/, shot_model/
│   ├── migrations/       # Supabase SQL 0001~0013
│   ├── tests/            # pytest
│   ├── scripts/          # 모델 받기, 점수 검증, 벤치마크, 심사용 계정
│   └── fly.toml, fly.worker.toml, Dockerfile, Dockerfile.worker
├── ml/
│   ├── linking/v1/       # 잇기 모델 카드, 설정, 처리 흐름
│   ├── picking/          # 이어북 추천 기준선
│   └── experiments/      # 날짜별 실험 기록 8개
├── data/                 # 데이터 형식, 라벨링 가이드 (실제 사진 없음)
└── docs/                 # API 계약, 배포, 심사, 성능 기록, 공용 메모리
```

| 문서 | 내용 |
| --- | --- |
| [잇기 API 계약](docs/linking-api.md) | 상태 값, 요청과 응답, 오류 코드, 화면 판단 표 |
| [캡처 API 계약](docs/shots-api.md) | 캡처, 분석 작업, 버킷리스트 |
| [공유 링크 API](docs/share-api.md) | 동의, 만료, 웹 페이지 |
| [배포 안내](docs/deploy.md) | Fly.io, 환경 변수, Apple 로그인, 푸시, 원격 업데이트, 몰림 대비 |
| [잇기 모델 카드](ml/linking/v1/README.md) | 학습, 평가, 가중치 확인 방법 |
| [공용 메모리](docs/project-memory.md) | 작업별 구현 기록과 결정, 검토 중인 문제 |
| [심사 준비](docs/app-review.md) | App Store 심사용 계정과 메모 |

**협업**: Jira(KAN)로 작업을 나누고, `develop`에서 이슈 키를 넣은 브랜치(`feature/KAN-12-recap-preview`)를 만들어 PR로 합쳐요. `main`은 배포용 안정 브랜치예요. 공개 저장소라 실제 사진, 위치 정보, 키, 모델 가중치는 커밋하지 않아요.

**라이선스**: 잇기 v1 가중치 CC BY-SA 4.0(학습 사진 출처는 Hugging Face 저장소의 `TRAINING_DATA.md`), MegaLoc MIT, NIMA LiteRT Apache 2.0

<br />

**Rewind-Us** &nbsp;|&nbsp; [@damisoda](https://github.com/damisoda) &nbsp; [@ubermensch4](https://github.com/ubermensch4) &nbsp; [@kwonyc11](https://github.com/kwonyc11) &nbsp; [@rub2un](https://github.com/rub2un) &nbsp;|&nbsp; rewindus.team@gmail.com
