# 서버 배포와 출시 설정 (KAN-48)

애플 심사와 베타에 필요한 것: **HTTPS 주소의 API 서버, 앱 안 계정 삭제, Apple 로그인, 푸시 알림.** 코드는 이 PR에 있고, 이 문서는 사람이 계정과 키를 만들어 넣는 순서예요.

```mermaid
flowchart LR
    App[아이폰 앱<br/>Expo] -- HTTPS + 로그인 토큰 --> API[API 서버<br/>server/Dockerfile]
    App -- 로그인 --> Auth[Supabase Auth<br/>이메일, Apple]
    API --> DB[(Supabase DB<br/>도쿄)]
    API --> Storage[(Supabase Storage<br/>photos)]
    API -- 푸시 --> Expo[Expo 푸시] --> APNs[애플 APNs] --> App
    API -- 계정 삭제 때 --> Apple[Apple 연결 끊기]
```

## 1. Fly.io 도쿄에 배포하기 (KAN-47)

**키는 이미지나 저장소에 넣지 않고 호스팅의 환경 변수(secret)로만 넣어요.**

호스팅은 Fly.io 도쿄로 정했어요. Supabase(도쿄)와 같은 도시라 DB 왕복이 짧고, HTTPS 인증서를 자동으로 만들어 줘요. 다른 곳으로 옮겨도 `server/Dockerfile`, `server/Dockerfile.worker` 두 이미지는 그대로 써요.

**API 서버와 분석 워커, 두 개를 올려요(KAN-47).** API 서버는 HTTPS 주소로 앱 요청을 받고, 분석 워커는 잇기 모델(KAN-44)로 사진을 분석해요. 둘 다 Fly.io 도쿄(`nrt`)예요.

**둘 다 필요할 때만 켜져요(비용 줄이기, 2026-12-08 결정).** 요청이나 작업이 없으면 멈춰 있고, 멈춘 동안은 디스크값만 내요.

```mermaid
flowchart LR
    App[아이폰 앱] -- HTTPS --> API[our-year-api<br/>shared-cpu-1x 512MB<br/>fly.toml]
    API -- 작업 넣기 --> DB[(Supabase DB<br/>jobs)]
    W[our-year-worker<br/>shared-cpu-2x 4GB, 최대 3대<br/>fly.worker.toml] -- 작업 가져가기 --> DB
    W -- 사진 받기 --> S[(Supabase Storage)]
    API -. 꺼져 있으면 켜기<br/>Fly Machines API .-> W
```

| 앱 | 설정 파일 | 이미지 | 기계 | 바깥 주소 | 켜지는 때 | 월 비용(대략) |
| --- | --- | --- | --- | --- | --- | --- |
| `our-year-api` | `server/fly.toml` | `server/Dockerfile` | shared-cpu-1x, 512MB | `https://our-year-api.fly.dev` | 앱 요청이 오면 Fly가 켬, 몇 분 조용하면 멈춤 | 켜진 시간만 (항상 켜면 약 $5) |
| `our-year-worker` | `server/fly.worker.toml` | `server/Dockerfile.worker` | shared-cpu-2x(공유 CPU 2개), 4GB, 3대 | 없음 | API가 작업을 넣을 때 멈춘 기계를 모두 켬, 곧 잇기 분석이 올 것 같으면 1대만 미리 켬(KAN-142), 줄이 5분 비면 각자 끝남 | 켜진 시간만 (공유 CPU라 전용보다 훨씬 쌈) |

- **베타 예상: 월 약 $1~3.** 예: 방 100개를 따로따로 분석하면 방마다 워커 1대가 분석 1분, 3대가 모두 기다림 5분씩 켜져요. 약 27시간 x 시간당 $0.0461 ≈ $1.2, 멈춘 워커 3대의 디스크(이미지 약 2GB, GB당 월 $0.15) 약 $0.9, API 몇 시간이에요. 캡처 분석은 넣지 않았어요. Fly Free 플랜은 카드를 등록하면 매달 $5까지 무료지만, 이 추정은 무료 사용량을 빼기 전 값이에요(2026-12-27 가격표 확인).
- 계산 근거(2026-12-26 가격 기준, 10월과 같음): 도쿄에서 shared-cpu-1x 512MB 월 $4.83, shared-cpu-2x 4GB 월 $33.21이에요(12/27 가격표에서 다시 확인). 멈춘 기계는 디스크(rootfs)값 GB당 월 $0.15만 내요.

### 정말 꺼져 있는지 확인하기

설정 파일이 맞아도 배포된 상태가 다를 수 있어요. 가끔 아래로 확인해요(`server` 폴더에서).

```bash
fly machines list -a our-year-api      # 요청이 없을 때 STATE가 stopped면 정상
fly machines list -a our-year-worker   # 분석이 없을 때 stopped면 정상
fly secrets list -a our-year-api       # FLY_API_TOKEN이 있어야 워커를 켤 수 있어요
```

- API 기계가 2대면(`fly deploy`가 기본으로 2대를 만들어요) 베타에는 `fly scale count 1 -a our-year-api`로 1대만 둬도 돼요. 둘 다 꺼져 있으면 차이는 거의 없어요.
- 워커가 분석이 없는데도 계속 `started`면 `fly logs -a our-year-worker`에서 "줄이 300초 동안 비어 있어서" 로그가 나오는지 봐요. 안 나오면 `WORKER_IDLE_EXIT_SECONDS`가 0인지 확인해요.
- 실제 청구액은 Fly 대시보드 > Billing에서 봐요.

- **GPU는 필요 없어요.** 60장x2명 분석이 4코어 CPU 약 33초, 2코어 약 58초, 메모리 최대 약 2.9GB예요(KAN-44 측정). 분석 제한 10분 안이에요.
- 워커 이미지는 만들 때 모델(약 920MB)을 미리 받아 둬요. 그래서 워커가 다시 켜져도 Hugging Face에서 다시 받지 않고, 이미지가 약 2GB예요.
- **공유 CPU 2개짜리 기계는 디스크를 1초에 16MiB까지만 읽어요**([Fly 문서](https://docs.fly.io/volumes/overview), 이미지 디스크도 같아요). 잇기 모델 872MiB를 읽는 데만 약 55초라, 이미지를 만들 때 분석에 먼저 필요한 336MiB와 나머지로 나눠 저장해요(`LINKING_MODEL_DIR`, `scripts/pack_linking_model.py`, KAN-142). 워커 로그의 `잇기 모델 v1 준비 끝(N초)`가 분석을 시작할 수 있게 된 시간이에요. 이미지에 큰 파일을 더하거나 워커가 켜질 때 부르는 라이브러리를 늘리면 이 시간이 같이 늘어요.
- 워커는 공유 CPU(shared-cpu-2x) 3대예요(KAN-118, 2026-12-12 대흠 결정). 공유 CPU는 몇 분 뒤 기본 성능으로 묶여 캡처 한 장에 30~70초가 걸려서, 3대로 나눠 처리해요. 전용 CPU(performance-2x)는 Fly 무료 플랜에서 막혀서(배포 실패) 유료 종량제로 바꾼 뒤에 써요. 기계는 `fly scale count 3 -c fly.worker.toml`로 3대를 둬요. 줄은 `SKIP LOCKED`로 꺼내서 여러 대가 같은 작업을 잡지 않아요.

### Fly.io로 올리기

**처음 한 번:** [flyctl 설치](https://fly.io/docs/flyctl/install/) 뒤 `fly auth login`. 카드 등록이 필요해요. 앱 이름(`our-year-api`, `our-year-worker`)은 Fly 전체에서 하나뿐이어야 해서, 이미 쓰고 있다고 나오면 두 toml의 `app = ...`을 바꿔요.

PowerShell, `server` 폴더에서:

```powershell
# 1) 앱 두 개 만들기 (아직 배포 안 함)
fly apps create our-year-api
fly apps create our-year-worker

# 2) 키 넣기 (값은 .env에서 복사). API 서버
fly secrets set -c fly.toml DATABASE_URL="..." SUPABASE_URL="..." SUPABASE_SERVICE_ROLE_KEY="..."
#    API 서버가 꺼진 워커를 켤 토큰(워커 앱 하나만 다룰 수 있는 토큰). 출력된 "FlyV1 ..." 전체를 넣어요.
fly tokens create deploy -a our-year-worker
fly secrets set -c fly.toml FLY_API_TOKEN="FlyV1 ..."
#    워커(사진 받기와 분석 끝남 푸시에 같은 값이 필요해요)
fly secrets set -c fly.worker.toml DATABASE_URL="..." SUPABASE_URL="..." SUPABASE_SERVICE_ROLE_KEY="..."

# 3) 워커 먼저 배포 → 로그에 "분석 워커 시작(... 분석 model ...)"이 보이면 성공
#    (5분 뒤 "줄이 300초 동안 비어 있어서 워커를 끝내요"가 나오고 멈추는 게 정상이에요)
fly deploy -c fly.worker.toml
fly logs -c fly.worker.toml

# 4) API 서버 배포 → {"status":"ok"}
fly deploy -c fly.toml
curl.exe https://our-year-api.fly.dev/health
```

- **워커를 먼저 올려요.** API 서버는 `ANALYSIS_RUNNER=worker`라서 작업을 줄에 넣고 워커를 켜기만 해요. 워커를 못 켜면 작업이 줄에서 기다리다 1시간 뒤 실패(`analysis_timeout`)로 바뀌어요.
- **켜기를 놓쳐도 다시 켜요.** 워커가 막 끝나는 순간 작업이 들어오면 켜기를 놓칠 수 있어요. 앱이 방을 볼 때(`GET /rooms/{id}`) 작업이 30초 넘게 기다리고 있으면 한 번 더 켜요.
- 분석 시작이 약 20~40초 늦어요(워커 기계 켜기 + 모델 불러오기). 앱은 그동안 `analyzing`을 보여요.
- 워커는 평소 1대예요. 여러 대를 띄워도 작업이 두 번 처리되지는 않아요(KAN-43 SKIP LOCKED).
- 코드를 고친 뒤에는 바뀐 쪽만 다시 `fly deploy`해요. 워커는 하던 분석을 끝내고(최대 120초 기다림) 새 버전으로 바뀌어요.
- 확인: 두 계정으로 방을 만들어 사진을 내고 `fly logs -c fly.worker.toml`에서 작업 처리 로그를 봐요. 앱에서는 방 상태가 `analyzing` → `reviewing`(또는 `no_candidates`)로 바뀌어요.

### 호스팅 비교 (2026-12 기준, 워커 4GB)

| 호스팅 | 가까운 지역 | 워커 4GB 월 비용 | HTTPS | 메모 |
| --- | --- | --- | --- | --- |
| **Fly.io (고름)** | 도쿄 `nrt` | 약 $33 (shared-cpu-2x), 필요할 때만 켜면 사용한 초만 | 자동 | 초 단위 과금, 꺼 두면 디스크값만 |
| Render | 싱가포르 | $85 (2 CPU, 4GB) | 자동 | 1 CPU 2GB($25)는 메모리 부족. 꺼 두기 없음 |
| AWS Lightsail | 도쿄 | $24 (2 vCPU 버스트, 4GB) | 직접(Caddy + 도메인) | 가장 싼 고정 요금, 서버 관리 직접 |

출처: [Fly.io](https://fly.io/docs/about/pricing/)(도쿄는 1.308배, 2026-12 RAM GB당 $6, [2026 가격 변경](https://fly.io/pricing-update/)), [Render](https://render.com/pricing), [Lightsail](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html)

- **맥미니는 베타 테스트에만 써요.** 출시용 워커는 위 클라우드에서 돌려요(집 인터넷, 전원, 보안 때문에).

### 필요할 때만 켜기 vs 항상 켜 두기

**지금 파일은 필요할 때만 켜기예요.** 12/22 대흠 결정으로 0원 운영을 우선해서(KAN-135) 홍보 기간에도 필요할 때만 켜요. 돈을 쓰기로 하면 아래 "연말 몰림 대비" 기준으로 항상 켜 두기로 바꿔요.

| | **필요할 때만 켜기 (지금)** | 항상 켜 두기 |
| --- | --- | --- |
| 월 비용 | **약 $1~3** (켜진 시간만) | 약 $38 (API $5 + 워커 $33), 워커 1대 늘 때마다 +$33 |
| API 첫 요청 | 오래 쉬었으면 2~5초 늦음 | 바로 |
| 분석 시작 | 약 20~40초 늦음 | 바로 |
| `fly.toml` | `auto_stop_machines = "stop"`, `min_machines_running = 0` | `"off"`, `1` |
| `fly.worker.toml` | `WORKER_IDLE_EXIT_SECONDS = "300"` | `"0"` (끝나지 않음) |

**항상 켜 두기로 바꾸는 법:** 두 파일의 값을 위 표 오른쪽으로 바꾸고 `fly deploy -c fly.worker.toml`, `fly deploy -c fly.toml`. 되돌릴 때는 반대로 해요. `FLY_API_TOKEN`은 그대로 둬도 돼요(켜져 있는 워커는 건드리지 않아요).

## 워커 늘리기와 연말 몰림 대비

- **워커 1대(2코어)는 방 하나에 최악 약 1분, 한 시간에 약 60개 방**을 처리해요(60장x2명 기준, KAN-44 측정).
- 줄 상태 확인(Supabase SQL Editor):

```sql
select count(*) filter (where status = 'queued') as 기다리는_작업,
       max(now() - created_at) filter (where status = 'queued') as 가장_오래_기다림,
       avg(finished_at - started_at) filter (where kind = 'linking' and status = 'succeeded'
           and finished_at > now() - interval '1 day') as 하루_평균_분석_시간
from jobs;
```

| 이럴 때 | 이렇게 |
| --- | --- |
| **하루 방이 100개를 넘기 시작함** 또는 연말(12/20~1/5) 앞두고 | **항상 켜 두기로 바꾸기**(위 표). 분석이 바로 시작되고 첫 요청도 빨라요 |
| **가장 오래 기다린 작업이 10분 넘음** 또는 기다리는 작업 10개 넘음 | 워커 늘리기: `fly scale count 5 -c fly.worker.toml` (필요할 때만 켜기여도 API가 멈춘 기계를 모두 켜요) |
| 그래도 10분 넘게 기다림 | 5대 넘게 늘리기 전에 Supabase 연결 수부터 확인 |
| 분석 하나가 3분 넘음 | `fly logs -c fly.worker.toml`에서 처리 시간을 보고, 3대로도 모자라면 `fly scale count 5 -c fly.worker.toml` |
| 몰림이 끝남(줄이 하루 넘게 거의 빔) | `fly scale count 3 -c fly.worker.toml`, 필요할 때만 켜기로 되돌리기 |

- 워커를 여러 대 띄워도 작업 하나는 한 대만 처리해요(KAN-43 `SKIP LOCKED`). 1시간 넘게 시작 못 한 잇기 작업은 실패(`analysis_timeout`)로 바뀌니까 **기다림이 30분을 넘기 전에 늘려요.** 캡처는 7일까지 기다려요(KAN-141).
- 워커 로그에 「캡처 분석기를 준비하지 못해」가 보이면 모델이나 OCR 파일 문제예요. 캡처는 줄에 남아 있으니 이미지를 고쳐 다시 배포하면 이어서 분석해요.
- 워커 1대가 DB 연결을 1~2개 써요. Supabase 무료 플랜 연결 수 안에서 5대 정도까지는 괜찮아요.

## 배포 검증 기록 (KAN-47 완료 기준)

배포된 워커가 실제 방 하나를 처리하고 후보를 저장하면 아래를 채워요. **처리 시간과 최대 메모리는 워커 로그 한 줄에 나와요:** `분석 작업 <id> 끝(linking, 48.3초, 최대 메모리 2650MB)` (`fly logs -c fly.worker.toml`).

| 항목 | 값 |
| --- | --- |
| 날짜, 워커 기계, 켜는 방식 | |
| 워커가 켜지기까지(작업 넣음 → "분석 작업 시작" 로그) | |
| 방 사진 수(두 사람) | |
| 방 하나 처리 시간 | |
| 최대 메모리 | |
| 저장된 후보 수(`candidates`) | |
| 방 상태 변화 | `analyzing` → |

## 2. 환경 변수

| 이름 | 필수 | 어디서 | 하는 일 |
| --- | --- | --- | --- |
| `DATABASE_URL` | 필수 | Supabase > Connect > Session pooler | DB |
| `SUPABASE_URL` | 필수 | Supabase > Project Settings > API | 로그인 토큰 확인, Storage |
| `SUPABASE_SERVICE_ROLE_KEY` | 필수 | Supabase > API Keys > secret | 사진 저장, **계정 삭제** |
| `APP_ENV` | 권장 | `production` | |
| `SENTRY_DSN` | 선택(KAN-86) | Sentry > 프로젝트 > DSN | 서버 오류 자동 알림. API와 워커 둘 다에. 비어 있으면 꺼짐. [켜는 순서](error-monitoring.md) |
| `PUSH_PROVIDER` | 선택 | 기본 `expo` | `off`면 알림을 보내지 않음 |
| `EXPO_ACCESS_TOKEN` | 선택 | expo.dev > Access tokens | Enhanced push security를 켰을 때만 |
| `APPLE_CLIENT_ID` | Apple 로그인 시 | `com.rewindus.ouryear` | Apple 연결 끊기 |
| `APPLE_TEAM_ID` | Apple 로그인 시 | 애플 개발자 > Membership | |
| `APPLE_KEY_ID` | Apple 로그인 시 | 아래 3번에서 만든 키 | |
| `APPLE_PRIVATE_KEY` | Apple 로그인 시 | 그 키 `.p8` 파일 내용 | 줄바꿈은 `\n`으로 |
| `FLY_WORKER_APP` | API, 필요할 때만 켜기 | `fly.toml`에 적혀 있음(`our-year-worker`) | 꺼진 워커를 켤 앱 |
| `FLY_API_TOKEN` | API, 필요할 때만 켜기 | `fly tokens create deploy -a our-year-worker` | 꺼진 워커 켜기. **secret으로만** |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | 선택(KAN-135) | Cloudflare > R2 > API 토큰(객체 읽기 및 쓰기, 버킷 하나) | 넷 다 있으면 사진을 R2에 저장. **secret으로만** |
| `WORKER_IDLE_EXIT_SECONDS` | 워커 | `fly.worker.toml`에 적혀 있음(300) | 줄이 비면 끝나기, 0이면 항상 켜짐 |

워커(`fly.worker.toml`)에는 `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`(사진 받기)를 API와 같은 값으로 넣어요. 분석 끝남 푸시도 워커가 보내요. `FLY_API_TOKEN`은 API에만 넣어요.

### 분석에 실패한 캡처 다시 분석하기 (KAN-141)

1. 미리 보기: `fly ssh console -a our-year-api -C "python -m scripts.retry_failed_shots"`. 실패한 날, 오류 코드, 이미지가 남았는지별로 수만 보여 주고 아무것도 바꾸지 않아요.
2. 수를 확인한 뒤 `--apply`를 붙이면 이미지가 남은 것을 다시 줄에 세우고 워커를 켜요. 글자만 올린 캡처는 앱의 「분석하지 못한 캡처 다시 분석」으로 해요.

### 사진 저장을 Cloudflare R2로 옮기기 (KAN-135)

Supabase 무료 플랜은 저장 공간 1GB, 전송량 5GB라 금방 차요. R2는 10GB까지, 전송량은 늘 무료예요(12/22 대흠 결정, 0원 운영).

1. Cloudflare 가입 → R2 시작(카드 등록, 10GB까지 0원) → 버킷 `our-year-photos`(위치 아시아 태평양), 공개하지 않음.
2. R2 > API 토큰 관리 > 토큰 만들기: 「객체 읽기 및 쓰기」, 버킷 `our-year-photos`만. 키는 맥미니 `~/our-year-deploy-secrets/r2.env`에만 둬요.
3. **KAN-146이 들어간 워커를 먼저 배포해요.** 그 전 워커는 잇기 사진을 Supabase에서만 찾아서, R2를 켜면 새 사진의 분석이 실패해요. 그다음 API와 워커 **둘 다**에 같은 네 값을 넣어요: `fly secrets set -c fly.toml R2_ACCOUNT_ID=... R2_ACCESS_KEY_ID=... R2_SECRET_ACCESS_KEY=... R2_BUCKET=our-year-photos`, 같은 명령을 `-c fly.worker.toml`로 한 번 더.
4. 그 뒤 새 사진과 캡처는 R2에 올라가고, R2에 없는 옛 파일은 Supabase에서 읽어요. 지울 때는 둘 다에서 지워요.
5. 옛 파일 옮기기: `fly ssh console -a our-year-api -C "python -m scripts.copy_storage_to_r2"`(복사만, 여러 번 돌려도 됨). 결과에 실패가 0이면 `--delete`를 붙여 한 번 더 돌려 Supabase에서 지워요.
6. 되돌리려면 네 값을 `fly secrets unset`해요. 단, 그동안 R2에만 올라간 파일은 Supabase로 다시 옮겨야 보여요.

`.p8` 파일은 저장소에 올리지 않아요(`.gitignore`에 `*.p8`).

## 3. Apple 로그인 (애플 개발자 계정 승인 뒤)

1. developer.apple.com > Identifiers > `com.rewindus.ouryear` > **Sign in with Apple** 켜기.
2. Keys > + > **Sign in with Apple**(그리고 푸시도 같이 쓰려면 **Apple Push Notifications service**)를 켠 키 만들기 → `.p8` 내려받기(한 번만 받을 수 있어요), Key ID 적기.
3. Supabase > Authentication > Sign In / Providers > **Apple** 켜기. Client IDs에 번들 ID `com.rewindus.ouryear`를 넣어요(앱 안 네이티브 로그인용).
4. 서버 환경 변수 `APPLE_*` 넷 넣기(위 표).
5. 앱은 `expo-apple-authentication`으로 로그인 → `supabase.auth.signInWithIdToken({ provider: 'apple', token: identityToken })`. 서버는 따로 바꿀 것 없이 이 토큰을 받아요(테스트로 확인했어요).

**계정 삭제 때 Apple 연결 끊기:** 앱이 삭제 확인을 누르면 `AppleAuthentication.signInAsync()`를 한 번 더 불러 `authorizationCode`를 받고 `DELETE /me`에 `{"apple_authorization_code": "..."}`로 보내요. 서버가 Apple에 토큰 취소를 요청해요(애플 심사 기준 5.1.1(v)).

## 4. 푸시 알림 (애플 개발자 계정 승인 뒤)

서버는 Expo 푸시 서비스로 보내요. **애플 푸시 키는 서버가 아니라 Expo(EAS)에 올려요.**

1. `app` 폴더에서 `eas credentials` → iOS → Push Notifications → 위 2번의 `.p8` 키(또는 새로 만들기)를 등록.
2. 앱 개발 빌드(EAS)를 새로 만들어요. Expo Go에서는 원격 푸시가 안 와요.
3. 앱에서 알림 권한 → `getExpoPushTokenAsync({ projectId })` → `POST /me/push-tokens`.
4. 확인: 두 휴대폰으로 방을 만들고 한 명이 사진을 내면 다른 휴대폰에 "○○님이 사진을 골랐어요".

## 5. DB 표 만들기

Supabase > SQL Editor에서 `server/migrations/0007_push_tokens_room_closures.sql`을 실행해요(여러 번 실행해도 괜찮아요). KAN-43의 0006과는 상관없어요.

## 6. 심사 전 확인

| 항목 | 상태 |
| --- | --- |
| HTTPS API 주소 | 1번 배포 뒤 앱의 `EXPO_PUBLIC_API_URL`을 바꿔요 |
| 앱 안 계정 삭제 | 서버 `DELETE /me` 완료, 앱 버튼은 앱 작업 |
| Apple 로그인과 연결 끊기 | 서버 완료, Apple 키와 앱 작업 남음 |
| 개인정보 처리방침 URL | 따로 준비 |
| 심사용 테스트 계정 | 이메일 계정 하나 만들어 심사 메모에 적기 |

## 7. 원격 업데이트 (1.1부터)

1.1부터 `expo-updates`가 들어가서, JS와 화면만 바뀐 수정은 새 심사 없이 EAS Update로 보낼 수 있어요. 네이티브 설정(권한 문구, 새 모듈, 아이콘)이 바뀌면 여전히 새 빌드와 심사가 필요해요.

- `runtimeVersion`은 앱 버전을 따라요(`policy: appVersion`). 1.1.0으로 만든 빌드는 1.1.0으로 올린 업데이트만 받아요. 1.0 빌드는 원격 업데이트를 받지 못해요.
- develop은 2026-12-23부터 1.2.0, 12/26부터 1.2.1, 12/27부터 1.2.2예요(스토어 1.2.1은 잇기 자동 고르기 #161을 뺀 브랜치 feature/KAN-144-release-1-2-1-images로 만들었어요. runtimeVersion이 버전을 따라가서 다른 버전 앱에는 업데이트가 가지 않아요)(글자 읽기 `shot-ocr`와 별점 요청 `expo-store-review` 네이티브 모듈이 들어 있어요). **develop에서 1.1.0으로 원격 업데이트를 보내지 않아요.** `expo-store-review`가 없는 1.1.0 앱이 멈출 수 있어요. 1.1.0을 꼭 고쳐야 하면 마지막으로 보낸 커밋 76e1ce3에서 브랜치를 만들어 보내요.
- 빌드 프로필마다 같은 이름의 채널을 써요: development, preview, production.
- 올리는 법(`app` 폴더에서): `eas update --channel production --message "고친 내용"`. 먼저 preview 채널로 TestFlight 빌드에서 확인하고 production에 올려요.
- 앱은 켤 때 업데이트를 확인하고, 받은 업데이트는 다음에 켤 때 적용돼요.
