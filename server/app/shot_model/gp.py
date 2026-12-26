"""캡처 모델 gp2-v1(KAN-130)과 d5-v1(같은 구조, 학습 데이터만 다름): 제목 구간을 시작, 끝 따로가 아니라 구간 통째로 점수 매겨요(GlobalPointer).

학습 실험 span_flat.py(TITLE_HEAD=gp, FLAT=space, LAYOUT=0)와 infer_flat.py의 GP 디코딩을 옮겼어요.
- 입력은 n2-v1과 같은 줄(lines.merge_lines)이지만 줄 앞 표시("위 | " 등)를 붙이지 않아요(학습 NOTAG=1). 줄 사이에 [SEP]를 넣지 않고 끝에만 넣어요.
- 구간 점수 s_ij = RoPE(q_i) . RoPE(k_j) / 8, 시작 <= 끝, 토큰 거리 < 24. 시드 다섯 개의 점수(로짓)를 평균해요.
- 숨김: [CLS] 숨김 확률 p_skip >= 설정의 숨김 기준(gp2-v1 0.77, d5-v1 0.51)이거나, 점수가 버전의 구간 점수 기준(GP_MIN_SCORE, D5_MIN_SCORE) 이상인 구간이 없으면(target None) 숨겨요.
  뒤쪽은 서버(Shot.apply_analysis_result, hide_without_title)가 해요. "제목이 없으면 1등 후보" 규칙은 이 버전에서 쓰지 않아요.
- 제목 = 점수 1등 구간(화면당 1개, 실험 이름 GP2 k=1). 후보 = 기준을 넘는 구간 중 겹치고 글자가 서로 포함되는 것을 뺀 뒤 서로 다른 글자 상위 세 개.
- 관심 분야와 행동은 제목 구간의 [시작; 끝; 평균] 표현으로 골라요(그 구간을 상위 20에 둔 모델의 확률 평균).
규칙과 숫자를 바꾸면 학습 때와 달라져 정확도가 떨어져요.
"""

from pathlib import Path

import torch
from torch import nn
from transformers import AutoTokenizer, ElectraConfig, ElectraModel

from app.shot_model.files import MANIFESTS, TOKENIZER_DIR, VERSION_D5, VERSION_GP2
from app.shot_model.flat import encode, pick_spans, span_text
from app.shot_model.result import ACTIONS, CATEGORY_IDS, INTERESTS, MAX_CANDIDATES, SKIP, Prediction

GP_MAX = 24  # 구간의 최대 토큰 수(끝 - 시작 < 24)
GP_D = 64  # q, k 차원
GP_MIN_SCORE = -9.82  # 검증 캡처에서 n2 재현율에 맞춘 구간 점수 기준(12/13, 실험 E2 k=1)
D5_MIN_SCORE = -5.66  # d5-v1: 같은 검증 캡처에서 gp2-v1과 같은 재현율(0.6984)에 맞춘 기준(12/22)
GP_TOP = 20  # 관심 분야, 행동을 계산하는 모델별 상위 구간 수(실험과 같아요)
GP_KEEP = 10  # 중복 제거 뒤 남기는 구간 수(실험 GP_N). 같은 글자가 여러 곳에 있어도 후보 세 개를 채우려고 넉넉히 둬요.


class GPTagger(nn.Module):
    def __init__(self, config: ElectraConfig):
        super().__init__()
        hidden = config.hidden_size
        self.enc = ElectraModel(config)
        self.skip = nn.Sequential(nn.Dropout(0.1), nn.Linear(hidden, len(INTERESTS)))
        self.act = nn.Linear(hidden, len(ACTIONS))
        self.tspan, self.aspan = nn.Linear(hidden, 2), nn.Linear(hidden, 2)
        self.gp = nn.Linear(hidden, 2 * GP_D)
        self.gp_int = nn.Linear(3 * hidden, SKIP)
        self.gp_act = nn.Linear(3 * hidden, len(ACTIONS))

    def forward(self, ids: torch.Tensor):
        """화면 한 장. (토큰 표현, 관심 로짓, 행동 로짓, 활동 시작/끝 로짓)을 돌려줘요."""
        x = self.enc(input_ids=ids[None], attention_mask=torch.ones_like(ids)[None]).last_hidden_state[0]
        return x, self.skip(x[0]), self.act(x[0]), self.aspan(x)


def rope(x: torch.Tensor) -> torch.Tensor:
    """x [토큰, D]에 토큰 번호로 회전 위치를 넣어요."""
    count, dim = x.shape
    inv = 1.0 / (10000 ** (torch.arange(0, dim, 2, dtype=torch.float32) / dim))
    angle = torch.arange(count, dtype=torch.float32)[:, None] * inv[None]
    cos, sin = angle.cos(), angle.sin()
    x1, x2 = x[:, 0::2], x[:, 1::2]
    return torch.stack([x1 * cos - x2 * sin, x1 * sin + x2 * cos], -1).flatten(1)


def pairs(cands: list[int]) -> tuple[list[int], list[int]]:
    """후보 번호 쌍(1 <= i <= j, 토큰 거리 < 24). 후보 0번은 [CLS]라 쓰지 않아요."""
    starts, ends = [], []
    for i in range(1, len(cands)):
        for j in range(i, len(cands)):
            if cands[j] - cands[i] >= GP_MAX:
                break
            starts.append(i)
            ends.append(j)
    return starts, ends


def scores(model: GPTagger, x: torch.Tensor, cands: list[int], ij: tuple[list[int], list[int]]) -> torch.Tensor:
    qk = model.gp(x)
    q, k = rope(qk[:, :GP_D]), rope(qk[:, GP_D:])
    i = torch.tensor([cands[a] for a in ij[0]], dtype=torch.long)
    j = torch.tensor([cands[b] for b in ij[1]], dtype=torch.long)
    return (q[i] * k[j]).sum(-1) / GP_D**0.5


def span_rep(x: torch.Tensor, start: int, end: int) -> torch.Tensor:
    return torch.cat([x[start], x[end], x[start : end + 1].mean(0)], -1)


def _squash(text: str) -> str:
    return "".join(text.split()).lower()


def choose(
    texts: list[str],
    ij: tuple[list[int], list[int]],
    mean: list[float],
    actions: list[int | None],
    limit: int,
    min_score: float | None = None,
):
    """점수 순서로 구간 번호를 골라요(실험 GP_DEDUP=contain).
    토큰이 겹치고 글자가 서로 포함되면 점수 높은 하나만 남겨요. 단 행동이 다르면(같은 대상, 다른 행동) 둘 다 남겨요."""
    min_score = GP_MIN_SCORE if min_score is None else min_score
    order = sorted(range(len(mean)), key=lambda q: -mean[q])
    chosen: list[int] = []
    for q in order:
        if mean[q] < min_score:
            break
        i, j, t = ij[0][q], ij[1][q], _squash(texts[q])
        if any(
            not (j < ij[0][c] or i > ij[1][c])
            and (t in _squash(texts[c]) or _squash(texts[c]) in t)
            and (actions[q] is None or actions[c] is None or actions[q] == actions[c])
            for c in chosen
        ):
            continue
        chosen.append(q)
        if len(chosen) >= limit:
            break
    return chosen


def _mean_probs(span_probs: list[dict], q: int, part: int) -> list[float] | None:
    """구간 q를 상위 20에 둔 모델들의 확률 평균. 그런 모델이 없으면 None이에요."""
    got = [probs[q][part] for probs in span_probs if q in probs]
    return torch.stack(got).mean(0).tolist() if got else None


def _argmax(values: list[float]) -> int:
    return max(range(len(values)), key=values.__getitem__)


class GPModel:
    def __init__(self, model_dir: Path, version: str = VERSION_GP2):
        self.version = version
        base = model_dir / TOKENIZER_DIR
        self._tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
        config = ElectraConfig.from_pretrained(base, local_files_only=True)
        seeds = MANIFESTS[version][2]
        self._models = [self._load(model_dir / seed / "full.pt", config) for seed in seeds]

    @staticmethod
    def _load(path: Path, config: ElectraConfig) -> GPTagger:
        state = torch.load(path, map_location="cpu", weights_only=True)
        model = GPTagger(config)
        model.load_state_dict(state)  # 학습 파일의 출력층이 모두 이 구조와 같아야 해요(빠지거나 남으면 오류).
        return model.eval()

    def min_score(self) -> float:
        return D5_MIN_SCORE if self.version == VERSION_D5 else GP_MIN_SCORE

    @torch.inference_mode()
    def predict(self, lines: list[dict]) -> Prediction:
        """합친 줄(lines.merge_lines)을 다섯 모델에 넣어요. 512토큰을 넘는 뒤쪽 줄은 빠져요."""
        lines = [{"t": line["t"]} for line in lines]  # 학습 NOTAG=1: 줄 앞 표시를 쓰지 않아요.
        ids, positions = encode(self._tokenizer, lines)
        cands = [0] + [i for i, position in enumerate(positions) if position]
        ij = pairs(cands)
        index = torch.tensor(cands)
        interests, actions, starts, ends, logits, span_probs = [], [], [], [], [], []
        for model in self._models:
            x, interest, action, activity = model(torch.tensor(ids))
            interests.append(interest.softmax(-1))
            actions.append(action.softmax(-1))
            starts.append(activity[index, 0].softmax(-1))
            ends.append(activity[index, 1].softmax(-1))
            if ij[0]:
                score = scores(model, x, cands, ij)
                logits.append(score)
                probs = {}
                for q in score.topk(min(GP_TOP, len(score))).indices.tolist():
                    rep = span_rep(x, cands[ij[0][q]], cands[ij[1][q]])
                    probs[q] = (model.gp_int(rep).softmax(-1), model.gp_act(rep).softmax(-1))
                span_probs.append(probs)
        interest = torch.stack(interests).mean(0).tolist()
        action = torch.stack(actions).mean(0).tolist()
        activity, _ = pick_spans(
            lines, positions, cands, torch.stack(starts).mean(0).tolist(), torch.stack(ends).mean(0).tolist()
        )
        chosen: list[int] = []
        texts: list[str] = []
        if logits:
            mean = torch.stack(logits).mean(0).tolist()
            texts = [span_text(lines, positions[cands[i]], positions[cands[j]]) for i, j in zip(*ij, strict=True)]
            min_score = self.min_score()
            span_actions = []
            for q in range(len(mean)):
                probs = _mean_probs(span_probs, q, 1) if mean[q] >= min_score else None
                span_actions.append(_argmax(probs) if probs else None)
            chosen = choose(texts, ij, mean, span_actions, GP_KEEP, min_score)
        # 분야와 행동: 제목 구간의 확률(학습한 구간 분류). 제목이 없으면(숨김) [CLS] 확률이에요.
        best_interest = _mean_probs(span_probs, chosen[0], 0) if chosen else None
        best_action = _mean_probs(span_probs, chosen[0], 1) if chosen else None
        return Prediction(
            target=(texts[chosen[0]] or None) if chosen else None,  # 없으면 서버가 숨겨요(hide_without_title).
            title_candidates=tuple(dict.fromkeys(texts[q] for q in chosen if texts[q]))[:MAX_CANDIDATES],
            activity=activity,
            action_type=ACTIONS[_argmax(best_action or action)],
            category_id=CATEGORY_IDS[INTERESTS[_argmax((best_interest or interest)[:SKIP])]],
            p_skip=min(1.0, max(0.0, interest[SKIP])),
        )
