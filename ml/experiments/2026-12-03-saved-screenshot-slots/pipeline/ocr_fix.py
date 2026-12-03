"""OCR 한두 글자 오인식 보정: 한글 3음절 이상 덩어리에서 헷갈리기 쉬운 받침과 모음을 한 글자만 바꿔 보고,
Kiwi 점수가 기준(GAIN) 이상 좋아질 때만 바꾼다. 사용: python ocr_fix.py in.jsonl GAIN > out.jsonl"""
import json, re, sys
from kiwipiepy import Kiwi
kiwi = Kiwi()
GAIN = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
CONF_J = [set("ㄴㄷㄹㅅㅈㅊㅌㅎ"), set("ㄱㅋㄲ"), set("ㅂㅍ"), set("ㅁㅇ")]
CONF_V = [set("ㅜㅠ"), set("ㅗㅛ"), set("ㅓㅕ"), set("ㅏㅑ"), set("ㅐㅔ")]
cache = {}
def score(w):
    if w not in cache: cache[w] = kiwi.analyze(w, top_n=1)[0][1]
    return cache[w]
def variants(w):
    for i, ch in enumerate(w):
        c = ord(ch) - 0xAC00
        if not 0 <= c < 11172: continue
        cho, jung, jong = c // 588, (c % 588) // 28, c % 28
        for g in CONF_J:
            if JONG[jong] in g:
                for j in g - {JONG[jong]}: yield w[:i] + chr(0xAC00 + cho * 588 + jung * 28 + JONG.index(j)) + w[i + 1:]
        for g in CONF_V:
            if JUNG[jung] in g:
                for v in g - {JUNG[jung]}: yield w[:i] + chr(0xAC00 + cho * 588 + JUNG.index(v) * 28 + jong) + w[i + 1:]
def fix_word(w, rounds=2):
    """한 번에 한 글자씩, 최대 두 글자까지 바꾼다(긴 덩어리에 오인식이 두 군데인 경우)."""
    for _ in range(rounds):
        base = score(w); best, bs = w, base + GAIN
        for v in variants(w):
            s = score(v)
            if s >= bs: best, bs = v, s
        if best == w: break
        w = best
    return w
def fix_text(t, log):
    def rep(m):
        w = m.group(0)
        if len(w) < 3: return w
        f = fix_word(w)
        if f != w: log.append((w, f))
        return f
    return re.sub(r"[가-힣]+", rep, t)
if __name__ == "__main__":
    for l in open(sys.argv[1], encoding="utf-8"):
        r = json.loads(l); log = []
        for z in r["lines"]: z["t"] = fix_text(z["t"], log)
        r["fixes"] = log
        print(json.dumps(r, ensure_ascii=False))
