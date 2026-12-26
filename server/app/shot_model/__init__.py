"""캡처 모델 추론(KAN-60, KAN-124). 분석 워커에서 SHOT_ANALYZER=model일 때만 써요.

이미지 한 장 → 긴 변 960px → 글자 읽기(ocr.py) → 줄 표시와 문단 합치기(lines.py)
→ SHOT_MODEL_VERSION에 따라
   final-ens-v1: 줄 고르기 + 위치 숫자, KoELECTRA-small 세 개(model.py) → 확률 평균(result.py)
   n2-v1: 줄을 한 줄로 이어 제목 시작/끝 찍기, KoELECTRA-small 다섯 개(flat.py)
   gp2-v1: 같은 입력에서 제목 구간을 통째로 점수 매기기(GlobalPointer), 다섯 개(gp.py, KAN-130)
   d5-v1: gp2-v1과 같은 구조, 학습 데이터에 새 사이트 웹 화면을 더한 다섯 개(gp.py)

학습 실험의 추론 부분만 옮겼어요. 규칙과 숫자를 바꾸면 학습 때 입력과 달라져 정확도가 떨어져요.
가중치는 저장소에 넣지 않아요. scripts/download_shot_model.py로 SHOT_MODEL_DIR에 받아요.
"""
