# 올해 우리는 API 서버 배포용 이미지 (KAN-48)
# 어느 호스팅(Fly.io, Render, Railway 등)이든 이 파일 하나로 올려요. 안내: docs/deploy.md
#
# 키(DATABASE_URL, SUPABASE_*, APPLE_*, EXPO_ACCESS_TOKEN)는 이미지에 넣지 않고 호스팅의 환경 변수(secret)로 넣어요.
# 로컬에서 확인: docker build -t our-year-api . && docker run --env-file .env -p 8000:8000 our-year-api
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    APP_ENV=production

WORKDIR /srv

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
# 옛 Supabase Storage 파일을 R2로 옮기는 한 번짜리 스크립트(KAN-135). fly ssh console로 돌려요.
COPY scripts/__init__.py scripts/copy_storage_to_r2.py scripts/drop_shot_images.py scripts/retry_failed_shots.py ./scripts/

# root가 아닌 사용자로 돌려요.
RUN useradd --create-home --uid 10001 api
USER api

EXPOSE 8000
# 호스팅이 앞에서 HTTPS를 처리하고 http로 넘겨줘요. --proxy-headers로 원래 주소(https)를 알아요.
# 응답 뒤 푸시 보내기(그리고 ANALYSIS_RUNNER=inline일 때 가짜 분석)가 같은 프로세스에서 돌아서 uvicorn 프로세스는 1개로 둬요.
# 분석 워커는 Dockerfile.worker로 따로 올려요(KAN-47).
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
