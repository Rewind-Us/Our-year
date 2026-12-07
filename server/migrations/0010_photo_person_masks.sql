-- KAN-45 사진마다 사람 마스크(흑백 PNG) 위치를 적어요. 0009 뒤에 실행해요. 여러 번 실행해도 괜찮아요.
-- 파일은 사진과 같은 비공개 버킷 photos의 {방 ID}/{사용자 ID}/{사진 ID}.mask.png에 있어요.
-- 앱이 마스크를 보내지 않은 사진은 null이고, 분석은 마스크 없이 해요.
alter table public.photos add column if not exists person_mask_path varchar(300);
