/**
 * OCR 텍스트 전처리 (휴대폰/Expo에서 실행 가능한 순수 JS)
 *
 * 입력: 한 장의 OCR 줄 배열. 각 줄은 이미 "\u00a6"로 나뉜 상태를 권장하지만,
 *       "@@파일이름<TAB>줄1 \u00a6 줄2" 형태의 한 줄을 그대로 넣어도 된다.
 * 출력: { skip, skip_reason, text, hints }
 *
 * CLI: node preprocess.js input.txt > clean.jsonl
 */

// ── 화면 잡음 사전: 여기만 고치면 된다 ──────────────────────────────
const NOISE_LABELS = new Set([
  "팔로우",
  "팔로잉",
  "게시물",
  "저장한 게시물",
  "더 보기",
  "저장",
  "메시지 입력",
  "메시지 보내기",
  "답장",
  "출발",
  "도착",
  "공유",
  "전화",
  "예약",
  "지도",
  "검색",
  "영수증 보기",
  "알림톡 도착",
]);

const NOISE_PATTERNS = [
  /^(?:(?:오전|오후)\s*)?\d{1,2}:\d{2}$/, // 11:30, 오후 6:12
  /^(?:배터리\s*)?\d{1,3}%$/, // 87%
  /^(?:5G|LTE|Wi-?Fi)$/i, // 5G, LTE, Wi-Fi
  /^[\d,.\s]+$/, // 1,204 / 4.8 / 2026
  /^(?:좋아요|댓글)\s*[\d.,]+(?:천|만|k|m)?(?:개)?$/i, // 좋아요 1,204개
  /^(?:리뷰|후기)\s*[\d.,]+(?:개)?$/, // 리뷰 1,208
  /^게시물\s*\d*(?:개)?$/, // 게시물 3개
  /^주변\s*[:：]/, // 주변: 망원동, 합정역
  /^(?:공유|전화|예약|출발|도착|저장|더\s*보기)(?:하기)?$/, // 공유하기, 예약하기
  /^(?:팔로우|팔로잉)\s*\d*$/, // 팔로우 12
  /^[★☆]\s*[\d.]+$/, // ★ 4.6
  /^알림톡(?:\s*도착)?$/, // 알림톡 도착
  /^(?:영업\s*(?:중|종료)|라스트\s*오더)$/, // 카드에서 떨어져 나온 영업 상태 조각
  /^(?:Ch|Cb)?\s*\+?\s*채널\s*추가$/, // 카카오 알림톡 상단
  /^(?:알림톡\s*차단|추천\s*공고\s*보기|상담\s*연결)$/, // 카카오 알림톡 버튼
  /^@[A-Za-z0-9._-]{2,30}$/, // @dami.log
  /^[a-z0-9_-]+\.[a-z0-9._-]+$/, // dami.log (계정명은 소문자)
];

// 인스타/소셜 화면의 계정명·시간·슬라이드 표시
const SOCIAL_NOISE_PATTERNS = [
  /^[가-힣A-Za-z0-9._]+\s*님\s*외\s*여러\s*명이\s*좋아합니다\.?$/,
  /^\d+\s*(?:분|시간|일)\s*전?$/, // 2시간 전, 3일 전
  /^오디오(?:를)?\s*이용할\s*수\s*없음\.?$/,
  /^\d{1,2}\s*\/\s*\d{1,2}$/, // 2/5
];

const DOMAIN_RE = /(?:^shop\.|\.(?:com|kr|net|shop|io|ai|me)(?:\/|$))/i;

// 계정형 토큰: 점/밑줄이 있거나 @로 시작하는 짧은 영문 토큰
const ACCOUNT_RE = /^@?[A-Za-z0-9._-]{3,}(?:\s+[A-Za-z0-9._-]{1,3})?$/;

// ── 힌트 사전 ────────────────────────────────────────────────────
const SIDO =
  "(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)";

// 시도 + (시) + 구/군/(읍/면) + (읍/면) + 로/길 + 번지
const ADDRESS_RE = new RegExp(
  `(${SIDO}(?:특별시|광역시|특별자치시|특별자치도|도)?\\s+(?:[가-힣]+시\\s+)?[가-힣]+(?:구|군|읍|면)(?:\\s+[가-힣]+(?:읍|면))?\\s+[가-힣0-9]+(?:로|길)[가-힣0-9]*\\s*\\d+(?:-\\d+)?)`
);

// 지도 화면에서 text에 남길 지역: 시도 + 구/군(+ 읍/면)
const REGION_RE = new RegExp(
  `(${SIDO}(?:특별시|광역시|특별자치시|특별자치도|도)?\\s+(?:[가-힣]+시\\s+)?[가-힣]+(?:구|군|읍|면)(?:\\s+[가-힣]+(?:읍|면))?)`
);

const DONE_PHRASES = [
  "구매확정",
  "주문 상세",
  "지원이 완료",
  "지원 완료",
  "접수완료",
  "접수 완료",
  "배송현황",
  "배송 현황",
  "주문이 완료",
  "주문 완료",
  "결제완료",
];

const PRICE_RE = /\d{1,3}(?:,\d{3})*\s*원/;

// 번호 목록은 "01. " 뒤가 한글/영문 단어로 시작할 때만. 숫자·단위로 시작하면 제외.
const NUMBERED_ITEM_RE = /^\s*0?\d{1,2}\.\s+(.+?)\s*$/;
const ITEM_UNIT_START_RE =
  /^(?:\d|km\b|억|만|천|년|월|일|시간|분|초|hours?\b|days?\b|weeks?\b|months?\b|years?\b)/i;

const MESSENGER_MARKERS = ["메시지 입력", "메시지 보내기", "답장"];
const MESSENGER_TIME_RE = /(?:(?:오전|오후)\s*)?\d{1,2}:\d{2}/;

// ── 구현 ─────────────────────────────────────────────────────────

function stripLabel(line) {
  return line
    .replace(/^[\s\[\(\{（【]+/, "")
    .replace(/[\s\]\)\}）】]+$/, "")
    .replace(/[.!·•]+$/, "")
    .trim();
}

// OCR이 망가뜨린 상태바: "11:32 m", "5:31M 00| 5G 95", "1:344" 등
function isStatusBarLine(line) {
  const normalized = line.trim().replace(/\s+/g, " ");

  const timeMatch = normalized.match(/^(\d{1,2}:\d{2,3})(.*)$/);
  if (timeMatch) {
    const rest = timeMatch[2].trim();
    // 시각 뒤가 짧은 ASCII 영숫자/기호뿐이면 상태바로 본다.
    if (rest.length <= 12 && /^[\x20-\x7E]*$/.test(rest)) return true;
  }

  // 5G/LTE가 있고 한글이 없는 짧은 줄도 상태바/통신 표시로 본다.
  if (
    /(?:^|\s)(?:5G|LTE)(?:\s|$)/i.test(normalized) &&
    !/[가-힣]/.test(normalized) &&
    normalized.length <= 20
  ) {
    return true;
  }

  return false;
}

// 인스타 음악 크레딧: "a Coldplay • Paradise", "J THE 8, Vernon . coloring"
function isMusicLine(line) {
  const normalized = line.trim();
  if (normalized.length > 40 || /[가-힣]/.test(normalized)) return false;
  if (/.+[•·].+/.test(normalized)) return true;
  if (/\S+\s+\.\s+\S+/.test(normalized)) return true;
  return false;
}

// 계정명: metizen_official, knewnew.official 0, dami.log
function isAccountLine(line) {
  const normalized = line.trim();
  if (!ACCOUNT_RE.test(normalized)) return false;
  // 쇼핑몰 주소(kyeo.kr, 3en3ai.com)와 @브랜드 태그는 내용이다.
  // 계정 줄은 앞 단계 템플릿이 위치로 걸러 내므로 여기서는 점이나 밑줄이 든 계정명만 버린다.
  if (DOMAIN_RE.test(normalized)) return false;
  if (normalized.startsWith("@")) return false;
  // 인스타 계정명은 소문자만 쓴다. "U.S.Route 50"처럼 대문자가 있으면 내용이다.
  if (/[A-Z]/.test(normalized)) return false;
  return /[._]/.test(normalized);
}

// "이자카야·4.97·리뷰980", "645m·서울마포구"처럼 가운데점으로 이어진 카드 줄에서
// 별점, 리뷰 수, 거리, 영업 상태 조각만 떼어 낸다.
const META_SEGMENT_RES = [
  /^\d\.\d{1,2}$/, // 4.97
  /^(?:리뷰|후기|방문자리뷰|블로그리뷰)\s*[\d,.]+(?:천|만)?$/, // 리뷰980
  /^\d+(?:\.\d+)?\s*k?m$/i, // 645m, 7.3km
  /^영업\s*(?:중|종료|전)/, // 영업중, 영업종료
  /(?:라스트\s*오더|영업\s*(?:시작|종료)|에\s*영업)/, // 21:00에 영업 종료
  /^조회수?\s*[\d.,]+(?:천|만|억)?회?/, // 조회수 3만회
  /^\d+\s*(?:분|시간|일|주|개월|년)\s*전$/, // 2주 전
];

function stripMetaSegments(line) {
  if (!/[·•]/.test(line)) return line;
  const kept = line
    .split(/\s*[·•]\s*/)
    .filter((seg) => seg && !META_SEGMENT_RES.some((re) => re.test(seg.replace(/\s+/g, ""))));
  return kept.join(" ");
}

function isNoiseLine(line) {
  const normalized = line.trim().replace(/\s+/g, " ");
  if (!normalized) return true;
  if (isStatusBarLine(normalized)) return true;
  if (isMusicLine(normalized)) return true;
  // 쇼핑몰 주소와 @브랜드 태그는 아래 계정명 규칙보다 먼저 살린다.
  if (DOMAIN_RE.test(normalized) || /^@[A-Za-z]/.test(normalized)) return false;
  if (isAccountLine(normalized)) return true;
  if (SOCIAL_NOISE_PATTERNS.some((re) => re.test(normalized))) return true;
  if (NOISE_LABELS.has(stripLabel(normalized))) return true;
  return NOISE_PATTERNS.some((re) => re.test(normalized));
}

function normalizeInput(lines) {
  const input =
    typeof lines === "string"
      ? lines.split(/\r?\n/)
      : Array.isArray(lines)
        ? lines
        : [];

  const out = [];
  for (const entry of input) {
    if (typeof entry !== "string") continue;

    let parts;
    if (entry.startsWith("@@")) {
      const tab = entry.indexOf("\t");
      const body = tab >= 0 ? entry.slice(tab + 1) : entry.slice(2);
      parts = body.split("¦");
    } else {
      parts = entry.split("¦");
    }

    for (const part of parts) {
      const text = part.trim();
      if (text) out.push(text);
    }
  }
  return out;
}

function isMessengerScreen(lines) {
  const joined = lines.join("\n");

  // 알림톡은 메신저 대화가 아니므로 skip하지 않고 done 판정만 한다.
  if (joined.includes("알림톡")) return false;

  const hasMarker = MESSENGER_MARKERS.some((marker) => joined.includes(marker));
  if (!hasMarker) return false;

  const timeCount = lines.filter((line) => MESSENGER_TIME_RE.test(line)).length;
  return (
    timeCount >= 2 ||
    (joined.includes("메시지 입력") && joined.includes("답장"))
  );
}

function extractHints(lines) {
  const flat = lines.join(" ").replace(/\s+/g, " ").trim();

  let address = null;
  for (const line of lines) {
    const match = line.match(ADDRESS_RE);
    if (match) {
      address = match[1].trim();
      break;
    }
  }

  let price = null;
  for (const line of lines) {
    const match = line.match(PRICE_RE);
    if (match) {
      price = match[0].replace(/\s+/g, " ").trim();
      break;
    }
  }

  const listItems = [];
  const seenItems = new Set();
  for (const line of lines) {
    const match = line.match(NUMBERED_ITEM_RE);
    if (!match) continue;

    const item = match[1].trim();
    // "1억 • 3년 전", "4. km•서울", "11. 20 결제", "5. hours before" 차단
    if (!/^[가-힣A-Za-z]/.test(item)) continue;
    if (ITEM_UNIT_START_RE.test(item)) continue;

    if (item && !seenItems.has(item)) {
      seenItems.add(item);
      listItems.push(item);
    }
  }

  return {
    place: null,
    address,
    done: DONE_PHRASES.some((phrase) => flat.includes(phrase)),
    price,
    list_items: listItems,
  };
}

// 출발/도착이 함께 있는 지도 화면이면 검색창("< 장소명") 기준으로 장소/업종/지역만 뽑는다.
function extractMapInfo(lines) {
  const hasDeparture = lines.some((line) => line.includes("출발"));
  const hasArrival = lines.some((line) => line.includes("도착"));
  if (!hasDeparture || !hasArrival) return null;

  const placeIndex = lines.findIndex((line) => /^[<＜‹]/.test(line.trim()));
  if (placeIndex < 0) return null;

  const place = lines[placeIndex]
    .trim()
    .replace(/^[<＜‹]\s*/, "")
    .trim();
  if (!place) return null;

  let category = null;
  for (
    let offset = 1;
    offset <= 3 && placeIndex + offset < lines.length;
    offset++
  ) {
    const line = lines[placeIndex + offset].trim();
    if (!line) continue;
    if (isNoiseLine(line)) continue;
    if (REGION_RE.test(line) || ADDRESS_RE.test(line)) break;
    if (
      /^(?:출발|도착|저장|공유|전화|예약|길찾기|거리|리뷰|별점|영업|오늘|영업시간|메뉴|사진|정보|더보기|더 보기)/.test(
        line
      )
    ) {
      continue;
    }
    if (/^[<＜‹]/.test(line)) break;
    category = line;
    break;
  }

  let region = null;
  for (const line of lines) {
    const match = line.match(REGION_RE);
    if (match) {
      region = match[1].trim();
      break;
    }
  }

  return { place, category, region };
}

export function preprocess(lines) {
  const rawLines = normalizeInput(lines);
  const mapInfo = extractMapInfo(rawLines);

  const cleaned = [];
  const seen = new Set();
  for (const line of rawLines) {
    if (isNoiseLine(line)) continue;
    const normalized = stripMetaSegments(line.trim().replace(/\s+/g, " ")).trim();
    if (!normalized || isNoiseLine(normalized) || seen.has(normalized)) continue;
    seen.add(normalized);
    cleaned.push(normalized);
  }

  // 글자 수로 자르지 않는다. 임베딩 모델 입력 한도(128토큰, 한국어 약 200자)를 넘는 화면은
  // 줄 경계에서 여러 조각(chunks)으로 나누고, 임베딩 단계에서 조각별 벡터를 평균한다.
  let text = cleaned.join(" ").trim();
  let chunks = toChunks(cleaned);
  const hints = extractHints(cleaned);

  if (mapInfo) {
    hints.place = mapInfo.place;
    hints.list_items = [];
    text = [mapInfo.place, mapInfo.category, mapInfo.region]
      .filter(Boolean)
      .join(" ")
      .trim();
    chunks = [text];
  }

  let skip = false;
  let skipReason = null;

  if (isMessengerScreen(rawLines)) {
    skip = true;
    skipReason = "메신저 대화 화면";
  } else if (!text) {
    skip = true;
    skipReason = "의미 있는 텍스트 없음";
  } else if (text.length < 4) {
    skip = true;
    skipReason = "텍스트가 너무 짧음";
  }

  // 건너뛴 화면(특히 메신저)의 사적 텍스트는 downstream에 남기지 않는다.
  return {
    skip,
    skip_reason: skipReason,
    text: skip ? "" : text,
    chunks: skip ? [] : chunks,
    hints,
  };
}

const CHUNK_CHARS = 180; // ko-sroberta 128토큰 안에 들어가도록 한국어 기준 여유를 둔 길이

// 줄을 순서대로 이어 붙이다가 CHUNK_CHARS를 넘으면 새 조각을 시작한다.
// 한 줄이 그보다 길면 문장 끝(. ! ? 다 요)이나 공백에서 나눈다.
function toChunks(lines) {
  const pieces = [];
  for (const line of lines) {
    if (line.length <= CHUNK_CHARS) {
      pieces.push(line);
      continue;
    }
    let rest = line;
    while (rest.length > CHUNK_CHARS) {
      const head = rest.slice(0, CHUNK_CHARS);
      const cut = Math.max(
        head.search(/[.!?](?!.*[.!?])/),
        head.lastIndexOf(" ")
      );
      const at = cut > CHUNK_CHARS / 2 ? cut + 1 : CHUNK_CHARS;
      pieces.push(rest.slice(0, at).trim());
      rest = rest.slice(at).trim();
    }
    if (rest) pieces.push(rest);
  }

  const chunks = [];
  let current = "";
  for (const piece of pieces) {
    if (current && current.length + 1 + piece.length > CHUNK_CHARS) {
      chunks.push(current);
      current = piece;
    } else {
      current = current ? `${current} ${piece}` : piece;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

// ── CLI ──────────────────────────────────────────────────────────

function emptyHints() {
  return {
    place: null,
    address: null,
    done: false,
    price: null,
    list_items: [],
  };
}

function parseInputLine(raw) {
  const line = raw.trim();
  if (!line) return null;

  if (!line.startsWith("@@")) {
    return {
      file: "unknown",
      result: {
        skip: true,
        skip_reason: "입력 형식 오류: @@로 시작하지 않음",
        text: "",
        hints: emptyHints(),
      },
    };
  }

  const tab = line.indexOf("\t");
  if (tab < 0) {
    return {
      file: line.slice(2).trim() || "unknown",
      result: {
        skip: true,
        skip_reason: "입력 형식 오류: 탭 구분자가 없음",
        text: "",
        hints: emptyHints(),
      },
    };
  }

  const file = line.slice(2, tab).trim() || "unknown";
  const body = line.slice(tab + 1);
  return { file, result: preprocess(body.split("¦")) };
}

function runCli() {
  const inputPath = process.argv[2];
  if (!inputPath) {
    process.stderr.write("사용법: node preprocess.js <input.txt>\n");
    process.exitCode = 1;
    return;
  }

  const fs =
    typeof process.getBuiltinModule === "function"
      ? process.getBuiltinModule("node:fs")
      : null;

  if (!fs) {
    process.stderr.write("Node 22.7 이상이 필요합니다.\n");
    process.exitCode = 1;
    return;
  }

  let contents;
  try {
    contents = fs.readFileSync(inputPath, "utf8");
  } catch (error) {
    process.stderr.write(
      `입력 파일을 읽을 수 없습니다: ${inputPath} (${error.message})\n`
    );
    process.exitCode = 1;
    return;
  }

  const out = [];
  for (const raw of contents.split(/\r?\n/)) {
    const parsed = parseInputLine(raw);
    if (!parsed) continue;
    out.push(JSON.stringify({ file: parsed.file, ...parsed.result }));
  }

  if (out.length > 0) process.stdout.write(`${out.join("\n")}\n`);
}

const isDirectRun =
  typeof process !== "undefined" &&
  Array.isArray(process.argv) &&
  typeof process.argv[1] === "string" &&
  /(^|[\\/])preprocess\.js$/.test(process.argv[1]);

if (isDirectRun) runCli();
