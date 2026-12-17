# picking (고르기)

1년 치 사진에서 사건별로 남길 만한 대표 사진을 추천해요.

1. 촬영 시각으로 사건 나누기
2. 즐겨찾기, 편집 여부, 연속 촬영 수로 규칙 점수 만들기 (기준선)
3. 이미지 임베딩으로 비슷한 사진 정리하고 대표성 보완하기

평가 지표: 사건별 NDCG@k, 실제로 남긴 사진의 재현율@k

## 이어북 월별 대표 사진

잇기에서 확정한 사진이 있는 달은 그 사진을 그대로 써요. 빈 달에는 내 앨범에서 촬영 시각이 있는 사진을 골라요. NIMA 기술 점수는 화질 기준을 통과하는 데만 써요. 통과한 사진 중 미적 점수가 가장 높은 한 장을 추천하고, 동점이면 사진 ID 순서로 골라요. 촬영 시각이 60초 이내이고 pHash가 10자리 이하로 다른 비슷한 컷은 한 묶음으로 봐요. 교체 후보는 서로 다른 묶음에서 최대 두 장을 돌려줘요.

**4.0점은 시연 기준**이에요. `--technical-min`으로 바꿀 수 있고, 출시 기준은 팀원 사진에서 흐린 컷과 야간 사진이 어떻게 분류되는지 검증한 뒤 정해요. 시간 범위와 해시 거리도 실행 옵션으로 조정할 수 있어요.

### 설치와 로컬 실행

저장소 루트에서 Python 3.11 이상으로 실행해요. 가중치는 고정한 Hugging Face 버전에서 내려받아 SHA-256을 확인해요.

```bash
python -m pip install -r ml/picking/requirements.txt
python -m ml.picking.nima
python -m ml.picking ./my-local-photos --year 2026 --input ./yearbook-input.json --output ./yearbook-result.json
python -m unittest ml.picking.test_yearbook
```

입력 JSON을 생략하면 폴더 안의 사진을 EXIF 촬영일로 분류해요. 사진을 모델에 넣는 과정은 로컬에서 실행돼요.

### 앱에서 주고받을 값

`confirmed_months`에는 앱에서 이미 확정한 잇기 사진 ID 하나를 월별로 넘겨요. 그 달의 내 사진은 모델에 넣을 필요가 없어요. `photos`를 전달하면 앨범 전체 대신 앱에서 선택한 사진만 평가해요. 앱의 사진 ID를 그대로 전달하고 `path`에는 사진 폴더 안의 상대 경로를 써요. `captured_at`을 보내지 않으면 사진 EXIF에서 읽어요. 잇기 회고 응답에서 월별로 확정 사진을 고르는 규칙은 앱에서 적용해요.

```json
{
  "confirmed_months": {"2026-06": "shared-photo-01"},
  "photos": [
    {"photo_id": "local-photo-02", "path": "sample.jpg", "captured_at": "2026-07-18T14:00:00+09:00"}
  ]
}
```

결과에는 1~12월의 `month`, `status`, `source`, `photo_id`, `other_photo_ids`가 들어 있어요. `source`가 `linking`이면 잇기에서 승인된 사진을 사용하고, `album`이면 기기 사진 ID로 원본을 찾아요. 입력 폴더 경로나 이미지 데이터는 결과에 포함하지 않아요.

| 상태 | 뜻 |
| --- | --- |
| `confirmed` | 잇기로 확정한 사진을 사용해요. |
| `recommended` | 내 앨범에서 기준을 통과한 사진을 골랐어요. |
| `no_photos` | 그달에 추천을 평가할 사진이 없어요. 개별 파일 오류는 `errors`에서 확인해요. |
| `below_quality_threshold` | 사진은 있었지만 기준을 통과한 사진이 없어요. |

촬영 시각을 끝까지 확인할 수 없는 사진 ID는 `undated_photo_ids`에, 정확히 같은 파일은 `duplicates`에 기록해요. 둘 다 임의로 월별 대표를 채우는 데 쓰지 않아요.

### 모델과 현재 검증 범위

- 기술·미적 점수는 [NIMA LiteRT MobileNet 체크포인트](https://huggingface.co/litert-community/NIMA-LiteRT) 두 개를 사용해요. [원본 모델 프로젝트](https://github.com/idealo/image-quality-assessment)와 변환본은 Apache 2.0으로 표시돼요. 모델을 앱에 배포할 때 라이선스 사본과 해당 고지를 포함해요.
- 앱의 [이어북 화면](../../app/src/screens/YearbookScreen.jsx)은 [EfficientDet-Lite0 INT8](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0)으로 인물컷을 찾고 [NIMA 네이티브 실행기](../../app/src/photos/nima.native.js)로 점수를 매겨요. 화질 기준을 통과한 인물컷이 있으면 그중 미적 점수가 가장 높은 한 장을 골라요. 이 폴더의 Python 실행기는 NIMA 기준선과 pHash 교체 후보를 확인하는 데 사용해요.
- 앱에서 확인하려면 [이어북 사진 추천 확인하기](../../app/README.md#이어북-사진-추천-확인하기)를 참고해요.
