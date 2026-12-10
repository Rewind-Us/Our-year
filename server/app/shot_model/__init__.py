"""캡처 모델 final-ens-v1 추론(KAN-60). 분석 워커에서 SHOT_ANALYZER=model일 때만 써요.

이미지 한 장 → 긴 변 960px → 글자 읽기(ocr.py) → 줄 표시와 문단 합치기(lines.py)
→ KoELECTRA-small 세 개(model.py) → 확률 평균과 서버 키로 정리(result.py)

학습 실험의 추론 부분만 옮겼어요. 규칙과 숫자를 바꾸면 학습 때 입력과 달라져 정확도가 떨어져요.
가중치는 저장소에 넣지 않아요. scripts/download_shot_model.py로 SHOT_MODEL_DIR에 받아요.
"""
