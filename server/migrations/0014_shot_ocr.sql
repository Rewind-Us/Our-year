-- KAN-128 아이폰이 읽은 글자만 올리는 캡처. 0008 뒤에 실행해요. 여러 번 실행해도 괜찮아요.
-- 이런 캡처는 이미지 파일이 없어서 storage_path와 content_type이 비어 있어요.
-- ocr은 분석을 기다리는 동안만 있고, 분석이 끝나면(성공, 실패 모두) 서버가 비워요.
alter table public.shots add column if not exists ocr jsonb;
alter table public.shots alter column storage_path drop not null;
alter table public.shots alter column content_type drop not null;
