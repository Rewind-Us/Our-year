"""잇기 모델 v1 서버용 복사본. pipeline.py, router.py, config.json은 ml/linking/v1과 같은 파일이에요(tests/test_linking.py가 확인).

복사본은 원본과 바이트까지 같게 두려고 고치지 않아요. 대신 두 파일의 load_config가 config.json(한글 포함)을 읽을 때
Windows 한국어 기본 인코딩(cp949)으로 읽다 깨지지 않게, 이 패키지를 불러올 때 두 모듈의 open을 UTF-8로 바꿔 둬요.
Hugging Face의 linking_v1.py도 같은 방법을 써요(model.load_linking_v1).
"""

import builtins


def utf8_open(file, mode="r", *args, **kwargs):
    """글자 파일을 열 때 인코딩을 따로 안 주면 UTF-8로 열어요. 바이너리('b')는 그대로예요."""
    if "b" not in mode and "encoding" not in kwargs and len(args) < 2:
        kwargs["encoding"] = "utf-8"
    return builtins.open(file, mode, *args, **kwargs)


from app.linking_v1 import pipeline, router  # noqa: E402

pipeline.open = utf8_open
router.open = utf8_open
