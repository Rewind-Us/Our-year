<div align="center">

<img width="88" alt="올해 우리는 앱 아이콘" src="https://github.com/user-attachments/assets/661cf66e-4ea7-46b4-ace6-f1112018f58d" />

# 올해 우리는

**Our Year**

친구와 내 사진첩에 흩어진 같은 순간을 찾아, 한 해의 회고로 이어 주는 iOS 앱

[App Store](https://apps.apple.com/kr/app/id6845486393) &nbsp;|&nbsp; [잇기 모델 (Hugging Face)](https://huggingface.co/Damisoda/our-year-linking-v1) &nbsp;|&nbsp; [개인정보 처리방침](https://our-year-api.fly.dev/privacy)

<img width="23%" alt="잇기 회고 카드" src="docs/images/screenshots/02-linking-recap.jpg" />
<img width="23%" alt="이어북" src="docs/images/screenshots/03-yearbook.jpg" />
<img width="23%" alt="저장만 했던 올해" src="docs/images/screenshots/04-saved-screenshots.jpg" />
<img width="23%" alt="내년 버킷리스트" src="docs/images/screenshots/05-bucket-list.jpg" />

<sub>iOS 16.4 이상 &nbsp;|&nbsp; Expo, React Native, FastAPI, Supabase, PyTorch</sub>

</div>

## 01. Highlights

| 결과 | 측정 조건 |
| --- | --- |
| **App Store 출시**<br>버전 1.1.0 | 2026-12-14 첫 출시. 실험용 데모가 아니라 App Store에서 내려받아 쓰는 서비스 |
| **29.1% → 56.0%**<br>반대 방향 장소 인식 | 공개 데이터 ETH3D(학습에 쓰지 않음), 촬영 방향 차이 120~180° 구간. 다른 장소를 1%만 잘못 붙이는 기준에서 같은 장소를 찾은 비율. 학습 전 MegaLoc에 같은 양방향 chamfer 점수를 쓴 값 대비 |
| **30,275 → 1,579~2,102쌍**<br>정밀 비교량 | 두 사람 348장 시험(실사진 60장, 파노라마로 만든 방해 사진 288장). 다른 장소가 섞인 묶음은 4개에서 0개 |
| **월 약 $1~3 (추정)**<br>운영비 | 필요할 때만 켜지는 CPU 워커, 베타 방 100개 가정. 항상 켜 두면 약 $38. 실제 청구액이 아닌 가격표 기준 계산 |

## 02. Background

함께 보낸 순간은 두 사람의 사진첩에 나뉘어 남는다. 내 사진첩에는 친구가, 친구 사진첩에는 내가 찍혀 있다. 사진을 주고받거나 공유 앨범에 하나씩 올리지 않으면, 같은 순간을 상대가 어떻게 남겼는지 볼 수 없다. 연말 결산 서비스도 대부분 한 사람의 기록만 다룬다.

올해 우리는 두 사람이 각자 고른 사진에서 같은 시간, 같은 공간에서 찍힌 사진을 찾아 서로의 시선을 한 장의 회고 카드로 잇는다. 한 해를 돌아보는 데서 끝나지 않도록, 저장만 해 두고 하지 못한 관심사를 꺼내 친구와 함께할 내년의 계획으로 이어 준다.

## 03. Core Features

| 기능 | 사용자가 하는 일 | 받는 결과 | 처리 위치 |
| --- | --- | --- | --- |
| **잇기** | 친구를 초대하고, 각자 올해 사진을 최대 60장 고른다 | 두 사람이 모두 「맞아요」한 순간이 회고 카드가 된다 | 서버 분석 워커 |
| **이어북** | 올해 사진을 고르거나 사진첩 접근을 허용한다 | 열두 달 대표 사진 한 장씩과 세로 영상(1080×1920) | iPhone 안 |
| **저장만 했던 올해** | 올해 저장한 캡처를 올린다 | 캡처마다 제목 하나와 관심사(음식, 여행, 공부 등)로 묶인 목록 | 서버 분석 워커 |
| **내년 버킷리스트** | 캡처에서 「내년에 해 볼래요」를 고른다 | 둘 다 저장한 항목은 바로 우리 목록에, 나만 저장한 항목은 친구에게 제안 | API 서버 |

<p>
<img width="23%" alt="친구 초대" src="docs/images/screenshots/01-invite.jpg" /> <img width="23%" alt="함께한 달 바꾸기" src="docs/images/screenshots/03-yearbook-swap.jpg" /> <img width="23%" alt="공유" src="docs/images/screenshots/06-share.jpg" />
</p>

초대 링크(앱이 없는 친구도 웹에서 들어옴), 공개 승인, 공유 링크는 [잇기 상세](docs/engineering/linking.md), 로그인, 알림, 나가기와 탈퇴는 [시스템 상세](docs/engineering/infrastructure.md)에 정리했다.

## 04. System Architecture

![올해 우리는 시스템 아키텍처](docs/figures/system-architecture.png)

1. **로그인**: 앱이 Supabase Auth에 직접 로그인하고, 받은 토큰을 모든 요청에 붙인다.
2. **요청**: 앱은 요청과 사진 축소본을 API 서버로 보낸다. 앱이 없는 친구는 API 서버가 내려주는 초대, 공유 페이지를 브라우저로 연다.
3. **저장**: API 서버가 상태와 분석 작업은 PostgreSQL에, 사진은 비공개 Storage에 넣는다.
4. **깨우기**: 작업이 생기면 API 서버가 꺼져 있던 분석 워커를 켠다.
5. **작업 받기**: 워커가 대기열에서 작업을, Storage에서 사진을 가져가고 분석이 끝나면 결과를 저장한다.
6. **분석**: 작업 종류에 따라 잇기 모델이나 캡처 모델을 돌린다. 잇기 작업을 캡처보다 먼저 처리한다.
7. **알림**: API 서버와 워커가 Expo Push로 알림을 보내고, APNs를 거쳐 iPhone에 도착한다.

**설계에서 정한 것**

- **앱과 서버의 역할 분리**: 앱은 화면, 사진 선택, 축소본 업로드를 맡고, 방과 후보의 상태는 서버가 관리한다. 앱은 방 상태만 보고 다음 화면을 정한다.
- **API 서버와 분석 워커 분리**: FastAPI 서버는 요청을 받고 `jobs` 테이블에 작업을 넣기만 한다. 무거운 모델 계산은 별도 워커가 `SELECT ... FOR UPDATE SKIP LOCKED`로 가져가 처리한다.
- **Supabase**: Auth(서버는 JWKS 공개 키로 토큰 검증), 상태는 PostgreSQL, 사진은 비공개 Storage.
- **CPU 추론**: 잇기 모델과 캡처 모델은 GPU 없이 4GB CPU 워커 한 대에 함께 올라간다.
- **모델 버전 고정**: 가중치는 Hugging Face에 두고 커밋 해시와 SHA-256으로 고정해, 워커 이미지를 만들 때 받는다. 실행 중에는 내려받지 않는다.
- **기기 안과 서버의 구분**: 1년치 사진첩을 봐야 하는 이어북은 iPhone 안에서만 처리한다. 서버로 가는 사진은 잇기에 고른 사진(최대 60장)의 축소본뿐이고, 캡처는 다음 앱 버전부터 iPhone이 읽은 글자만 보낸다(1.1.0까지는 이미지).
- **필요할 때만 실행**: API는 요청이 없으면 멈추고, 워커는 대기열이 5분 비면 스스로 끝난다. 작업이 들어오면 API가 Fly Machines API로 워커를 깨운다.

## 05. Engineering Challenges

### Challenge 01. 서로 다른 방향에서 찍은 같은 장소 알아보기

**문제**: 두 사람이 서로를 찍으면 사진 속 인물이 다르고 카메라 방향은 거의 반대다. 장소 인식 모델은 비슷한 구도에는 강하지만, 사진 한 장을 벡터 하나로 요약해 비교해서 방향 차이가 120~180°인 쌍은 같은 장소의 17.2%만 찾았다. GPS는 실내에서 부정확하고 친구에게 위치를 넘기는 부담이 있어 쓰지 않았다.

**접근**
- **양방향 chamfer 점수**: 사진 전체를 벡터 하나로 비교하지 않고 529개 조각끼리 비교한다. 내 조각마다 친구 사진에서 가장 닮은 조각을 찾아 평균하고, 친구 쪽에서도 똑같이 구해 둘을 평균한다. 방향이 달라 화면의 일부만 겹쳐도 닮은 조각이 점수에 남는다. 학습 없이 점수 계산만 바꿔 120~180° 구간이 17.2%에서 29.1%로 올랐다.
- **같은 점수로 LoRA 학습**: MegaLoc(DINOv2 ViT-B/14)의 9~12번 블록에 LoRA(rank 8)만 붙이고, 같은 장소 쌍의 chamfer 점수가 다른 장소 쌍보다 높아지도록 학습했다(InfoNCE). 추가 파일은 397KB다.
- **학습 데이터**: 360° 파노라마 463장(Poly Haven CC0, Wikimedia)에서 방향이 30~180° 다른 두 조각을 같은 장소 쌍으로 잘랐다. 70% 확률로 사람을 합성해 가림에도 버티게 했다.
- **판정**: 점수가 0.611을 넘으면 바로 잇고, 직접 닮지 않아도 둘 모두와 0.631 넘게 닮은 사진이 있으면 잇는다(다리 판정). 거의 반대 방향인 쌍은 이렇게 이어진다.

**흐름**: 사진 두 장이 들어와 같은 장소로 이어지기까지

![잇기 모델 흐름: 사진 두 장, 조각 나누기, 특징 뽑기, 양방향 chamfer, 결과](docs/figures/linking-model-flow.png)

**모델 구조**: 주황색이 핵심인 양방향 chamfer, 보라색이 그 점수로 학습한 LoRA

![잇기 모델 구조: DINOv2 ViT-B/14 12층, 9~12층의 LoRA, 요약층, 양방향 chamfer](docs/figures/linking-model-structure.png)

<sub>점수판은 이해를 돕는 예시로 10칸만 그렸다. 다리 판정과 확인 질문은 그림에서 뺐다. 전체 처리 순서는 [모델 카드](ml/linking/v1/README.md)에 있다.</sub>

**결과**: 학습에 쓰지 않은 ETH3D에서 모든 방향 구간이 올랐고, 120~180° 구간은 벡터 하나로 비교할 때 17.2%, 양방향 chamfer로 29.1%, 같은 점수로 학습한 뒤 56.0%가 됐다. 같은 설정의 시드 3개가 모두 이전 후보의 시드 범위보다 높았다.

![방향 차이별 같은 장소 검출률](docs/figures/eth3d-by-angle.svg)

**한계**: 서버는 사람 영역을 점수에서 빼는 기능(`person_mask`)을 갖췄지만, 앱이 마스크를 보내는 작업(KAN-46)은 아직이라 운영에서는 마스크 없이 점수를 낸다. 노란 조명에 나무 테이블이 있는 비슷한 식당끼리 잘못 이어질 수 있고, 야외 실사진 평가가 적다.

자세히: [잇기 구현 상세](docs/engineering/linking.md), [모델 카드](ml/linking/v1/README.md), [채택하지 않은 실험](docs/engineering/linking.md#시도했지만-채택하지-않은-것)

### Challenge 02. 비교량을 줄이면서 오탐 막기

**문제**: 두 사람이 300장씩이면 두 사람 사이 쌍만 9만 개다. 모두 비교하면 잘못된 쌍이 사슬처럼 이어져, 실사진 60장에서 어두운 식당과 술집 4곳이 한 묶음이 됐다. 함께 있지 않았던 순간을 이으면 관계에 상처가 될 수 있어 오탐을 가장 중요한 지표로 뒀다.

**접근**
- 촬영 시각으로 사건을 나누고(120분 간격), 두 사람의 사건이 앞뒤 30분 안에서 겹칠 때만 비교한다.
- 비교 묶음 안에서 사진마다 가장 비슷한 10장만 정밀 비교한다.
- 다리 판정의 여유를 +0.01에서 +0.02로 올렸다.
- 애매한 쌍은 자동으로 잇지 않고 「같은 곳에서 찍었나요?」로 묻는다. 두 사람이 모두 사진 공개를 승인하고, 모두 「맞아요」해야 회고에 들어간다.

**결과**: 348장 시험에서 정밀 비교 쌍이 30,275쌍에서 1,579~2,102쌍(5~7%)으로 줄었고, 다른 장소가 섞인 묶음은 4개에서 0개가 됐다. 다리 여유를 올리자 찾는 수는 그대로이고 다리로 생긴 오탐은 12건에서 0건이 됐다.

**한계**: 348장 중 288장은 파노라마에서 잘라 만든 방해 사진이라 실제 카메라롤이 아니다. 다리 여유는 평가에 쓴 실사진을 보고 골라 새 사진으로 다시 확인해야 한다. 두 기기의 시계가 45분 넘게 어긋나면 같은 순간을 거의 찾지 못한다.

자세히: [규모 처리 실험](ml/experiments/2026-11-28-linking-scale-test/README.md), [공개 승인과 확인 흐름](docs/engineering/linking.md#공개-승인과-같은-순간-확인)

### Challenge 03. 사진첩 전체를 기기 안에서 고르기

**문제**: 이어북은 1년치 사진첩 전체에서 달마다 한 장을 골라야 한다. 수백, 수천 장을 서버로 올리면 개인정보 부담과 저장, 계산 비용이 모두 커진다.

**접근**
- NIMA 화질 점수 4점 이상인 사진을 미적 점수 순으로 세우고, 위에서부터 MobileNetV3-Small로 문서, 화면 캡처, 모니터 촬영 같은 사진을 걸러 처음 통과한 사진을 고른다. 화면 캡처와 저장한 그림은 채점 전에 뺀다.
- 배경에 지나가는 사람이 뽑히고 풍경, 음식 사진이 밀려서 처음의 인물 우선 방식(EfficientDet-Lite0)은 뺐다. 검증 사진 584장에서 모니터 사진은 96.27%를 걸렀고, 일반 사진 343장 중 2장을 잘못 걸렀다.
- 사진 읽기(PhotoKit)와 영상 만들기(AVAssetWriter)는 자체 Swift 모듈로, 모델은 `react-native-fast-tflite`로 돌린다. 가중치는 첫 실행에 SHA-256을 확인해 캐시하고, 그다음부터는 오프라인으로 동작한다.

**결과**: iPhone 12 mini에서 401장은 52.24초, 1,025장은 141.28초에 열두 달 추천을 마쳤다(분류 모델을 넣기 전 측정). 중간에 앱을 백그라운드로 보내거나 「선택한 사진만 허용」 권한이어도 끝까지 처리했다.

**한계**: 실기기 측정은 iPhone 12 mini 한 대뿐이다. 분류 모델은 Expo Go에서만 재 봤고 배포용 앱에서는 아직 확인하지 않았다. 문서, 실수 촬영 같은 나머지 분류는 따로 검증하지 않았다.

자세히: [이어북 구현 상세](docs/engineering/yearbook.md), [측정 기록](docs/yearbook-performance.md)

### Challenge 04. 캡처에서 관심사 하나 꺼내기

**문제**: 캡처에는 상태바, 버튼, 댓글 같은 글자가 섞여 있다. Apple Vision으로 화면 전체를 읽으면 결과의 41%가 잡음이었고, 리눅스 서버에서는 쓸 수 없었다. 글자를 읽은 뒤에도 어떤 줄이 「해 보고 싶은 것」인지 골라야 한다.

**접근**
- 서버에서 도는 RapidOCR(PP-OCRv5 mobile)로 바꾸고, 상태바와 탭바 자리, 아주 작은 글자를 읽기 전에 버린다.
- 제목 고르기는 규칙 67%, 작은 생성 모델(Gemma4 e2b)에 앱별 템플릿과 후처리를 더해 82%였다(팀원 캡처 61장, 첫 제목 정답률). 생성 모델은 장당 0.67초, 메모리 7.5GB라 많은 사용자를 받기 어려웠다.
- 그래서 KoELECTRA-small에 GlobalPointer 출력층을 붙여 학습했다. 제목이 될 구간을 시작과 끝의 짝으로 통째로 점수 매기고, 시드만 다른 다섯 개를 평균한다. 화면마다 제목은 하나만 보여 주고, 관련 없는 캡처는 숨긴다(운영 모델 gp2-v1).

**흐름**: 캡처 한 장이 들어와 제목과 관심사가 나오기까지

![캡처 모델 흐름: 캡처, 글자 읽기, 뜻 이해하기, GlobalPointer, 결과](docs/figures/capture-model-flow.png)

**모델 구조**: 주황색이 제목 구간을 고르는 GlobalPointer

![캡처 모델 구조: KoELECTRA-small 12층, 숨김 판단, GlobalPointer, 구간 분류](docs/figures/capture-model-structure.png)

<sub>그림의 글자와 점수판 색은 이해를 돕는 예시다. 활동 구간을 고르는 출력은 그림에서 뺐다.</sub>

**결과**: 같은 재현율에서 100장당 잘못 보여 준 화면이 이전 앱 동작보다 18.7장 적었다(95% 구간 15.8~22.0). 실사용 캡처 63장에서 관심 없는데 보여 준 화면은 이전 모델 7장에서 3장이 됐다. 글자 읽기를 포함해 장당 약 0.3초, 최대 메모리 1.7GB다(맥미니 CPU).

**한계**: 처음 보는 사이트 150장에서는 맞는 이름을 보인 캡처가 68장에서 59장으로 줄었다. 팀은 이 장단점을 보고 교체를 결정했다. Fly 리눅스 워커에서 직접 잰 메모리 기록은 아직 없다.

자세히: [캡처 분석 구현 상세](docs/engineering/screenshot-analysis.md), [OCR 실험](ml/experiments/2026-12-03-saved-screenshot-slots/README.md)

### Challenge 05. 개인정보와 운영 비용

**문제**: 친구에게 어떤 사진이 보일지는 사용자가 정해야 한다. 동시에 사용자가 몰리는 연말을 버티면서도 평소에는 적은 비용으로 운영해야 했다.

**접근**
- 후보마다 두 사람이 모두 공개를 승인하기 전에는 친구 사진 ID, 미리보기, 촬영 시각을 응답에서 뺀다. 거절한 후보는 친구에게 존재조차 보이지 않는다.
- 서버는 위치를 받지 않고, 저장 전에 EXIF(GPS 포함)를 지운다. 사진은 비공개 Storage에 두고 방 참여자 인증을 거친 API로만 내려준다.
- 두 사람이 동시에 마지막 제출을 해도 작업은 하나만 생기고, 워커가 여러 대여도 작업 하나는 한 번만 처리된다.
- 워커는 필요할 때만 켠다. 대가로 분석 시작이 20~40초(기계 켜기와 모델 불러오기) 늦어지고, 그동안 앱은 분석 중 화면을 보여 준다.

**결과**: 로컬 PostgreSQL에서 동시 제출 30번 모두 작업이 하나였고, 워커 8개가 작업 300개를 한 번씩만 처리했다. 월 운영비는 항상 켜 둘 때 약 $38에서 약 $1~3(추정)으로 줄었다.

**한계**: 비용은 가격표 기준 추정이고 실제 청구액이 아니다. 연말 몰림 때는 워커를 항상 켜 두고 늘리는 기준을 [배포 안내](docs/deploy.md#워커-늘리기와-연말-몰림-대비)에 정해 두었다.

자세히: [시스템 구조와 운영 상세](docs/engineering/infrastructure.md)

## 06. Evaluation

위 Challenge에서 다룬 수치 외에 확인한 것을 모았다.

| 구분 | 무엇을 | 조건 | 결과 |
| --- | --- | --- | --- |
| 모델 | 잇기 v1 실사진 | 모델을 고를 때 쓴 실사진 38장 | 같은 장소 쌍 75개 중 63개 자동 연결(이전 후보 56개), 다른 장소 쌍 628개 중 5개 오탐(이전 후보 4개) |
| 모델 | 잇기 v1 처음 보는 장소 | 6곳 22장, 기준값 그대로 | 다른 장소와 잘못 묶인 경우 0건 |
| 일치 | 서버와 모델 카드 | ETH3D 점수 비교 | 차이 0.001 이하 |
| 일치 | 캡처 모델 실험 코드와 서버 코드 | 866장 | 숨김, 제목, 분야, 행동 모두 같음 |
| 속도 | 잇기 분석 | 사진 60장 × 2명, 한 저녁에 몰린 최악의 경우 | CPU 4코어 약 33초, 2코어 약 58초, 최대 메모리 약 2.9GB (무작위 가중치로 같은 계산량 측정) |
| 자동화 | 서버 테스트 | `pytest`, Python 3.12, 2026-12-18 | 481개 통과, 8개 건너뜀 |
| 자동화 | 앱 로직 테스트 | `node --test` | 사진 날짜 고르기, 이어북 추천, 푸시 이동, 공유 링크 화면, 영상 장면 |

## 07. Tech Stack

| 영역 | 기술 |
| --- | --- |
| Mobile | Expo SDK 58, React Native 0.88, React Navigation, Swift 네이티브 모듈(PhotoKit, AVFoundation), react-native-fast-tflite |
| Backend | Python 3.12, FastAPI, SQLAlchemy, PyJWT, Pillow |
| AI / Machine Learning | PyTorch, Transformers, MegaLoc + LoRA, KoELECTRA-small, RapidOCR(ONNX Runtime), MobileNetV3-Small, NIMA(TFLite) |
| Database & Storage | Supabase PostgreSQL, Supabase Storage, Supabase Auth |
| Infrastructure | Fly.io(도쿄), Docker, Hugging Face Hub, EAS Build, Submit, Update, Expo 푸시 |

## 08. Getting Started

**앱** (Node.js 22.13 이상)

```bash
cd app
npm ci
cp .env.example .env      # EXPO_PUBLIC_DEMO=1 이면 키와 서버 없이 예시 모드
npx expo start --go       # 아이폰 Expo Go로 QR 스캔
```

예시 모드(Demo Mode)는 앱 안의 가짜 서버(`src/dev/demoBackend.js`)로 가입부터 회고까지 이어진다. Apple 로그인, 푸시, 이어북 모델은 개발 빌드가 필요하다([앱 안내](app/README.md)).

**서버** (Python 3.12)

```bash
cd server
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload    # http://127.0.0.1:8000/docs
pytest
```

로컬 기본값(`ANALYSIS_RUNNER=inline`, `LINKING_ENGINE=fake`, `SHOT_ANALYZER=mock`)은 모델 없이 촬영 시각만 보는 가짜 분석이라 전체 흐름을 바로 확인할 수 있다.

**실제 모델 실행**: `pip install -r requirements-model.txt` 뒤 `.env`에 `ANALYSIS_RUNNER=worker`, `LINKING_ENGINE=model`, `SHOT_ANALYZER=model`을 두고 `python -m app.worker`로 워커를 띄운다. 잇기 모델은 공개 Hugging Face 저장소에서 받고, 캡처 모델은 비공개 저장소라 읽기 권한이 있는 `HF_TOKEN`이 필요하다. 워커 메모리는 4GB 이상을 권장한다. 자세한 순서는 [서버 안내](server/README.md), 배포는 [배포 안내](docs/deploy.md)에 있다.

## 09. Documentation & Repository Structure

```
Our-year/
├── app/          # iOS 앱 (Expo, React Native). modules/에 Swift 모듈 2개
├── server/       # API 서버와 분석 워커 (FastAPI), SQL 마이그레이션, 테스트
├── ml/           # 잇기 모델 카드(linking/v1), 이어북 기준선(picking), 날짜별 실험 기록
├── data/         # 데이터 형식, 라벨링 가이드 (실제 사진 없음)
└── docs/         # 구현 상세, API 계약, 배포, 심사, 기록
```

| 목적 | 문서 |
| --- | --- |
| 구현 상세 | [잇기](docs/engineering/linking.md), [이어북](docs/engineering/yearbook.md), [저장만 했던 올해와 버킷리스트](docs/engineering/screenshot-analysis.md), [시스템 구조와 운영](docs/engineering/infrastructure.md) |
| API 계약 | [잇기](docs/linking-api.md), [캡처와 버킷리스트](docs/shots-api.md), [공유 링크](docs/share-api.md) |
| 모델과 실험 | [잇기 모델 카드](ml/linking/v1/README.md), [이어북 추천 기준선](ml/picking/README.md), [실험 기록](ml/experiments/README.md) |
| 운영 | [배포 안내](docs/deploy.md), [App Store 심사 준비](docs/app-review.md), [개인정보 매니페스트](docs/privacy-manifest.md), [이어북 성능 기록](docs/yearbook-performance.md) |
| 개발 기록 | [공용 메모리](docs/project-memory.md): 작업별 구현 기록과 결정 |

## 10. Team

**Rewind-Us**

| [<img width="56" alt="damisoda" src="https://github.com/damisoda.png?size=144" />](https://github.com/damisoda) | [<img width="56" alt="ubermensch4" src="https://github.com/ubermensch4.png?size=144" />](https://github.com/ubermensch4) | [<img width="56" alt="kwonyc11" src="https://github.com/kwonyc11.png?size=144" />](https://github.com/kwonyc11) | [<img width="56" alt="rub2un" src="https://github.com/rub2un.png?size=144" />](https://github.com/rub2un) |
| :---: | :---: | :---: | :---: |
| [@damisoda](https://github.com/damisoda) | [@ubermensch4](https://github.com/ubermensch4) | [@kwonyc11](https://github.com/kwonyc11) | [@rub2un](https://github.com/rub2un) |

**협업**: Jira(KAN)로 작업을 나누고, `develop`에서 이슈 키를 넣은 브랜치(`feature/KAN-12-recap-preview`)를 만들어 PR로 합친다. `main`은 배포용 안정 브랜치다. 공개 저장소라 실제 사진, 위치 정보, 키, 모델 가중치는 커밋하지 않는다.

**라이선스**: 잇기 v1 가중치 CC BY-SA 4.0(학습 사진 출처는 Hugging Face 저장소의 `TRAINING_DATA.md`), MegaLoc MIT, NIMA LiteRT Apache 2.0

**문의**: rewindus.team@gmail.com
