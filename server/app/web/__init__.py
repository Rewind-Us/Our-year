"""로그인 없이 브라우저로 여는 웹페이지 (KAN-70).

    GET /terms     이용약관
    GET /privacy   개인정보 처리방침
    GET /support   고객 지원(App Store 지원 URL)
    GET /og-image.png  카카오톡, 인스타 DM에 링크를 붙였을 때 뜨는 미리보기 그림(KAN-132)

본문은 같은 폴더의 terms.html, privacy.html이에요. 문서를 고치면 앱 POLICY_VERSION과
서버 CURRENT_POLICY_VERSION(app/me.py)을 같이 올릴지 정해요.
page()는 공유 링크 페이지(KAN-78)도 같은 모양으로 쓰려고 따로 뺐어요.
"""

from html import escape
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter(include_in_schema=False)

_DIR = Path(__file__).parent

_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
       color: #2B2622; background: #FFFFFF; line-height: 1.7; word-break: keep-all; }
main { max-width: 680px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 24px; margin: 0 0 4px; }
h2 { font-size: 17px; margin: 32px 0 8px; }
h3 { font-size: 15px; margin: 20px 0 4px; }
.meta { color: #8A817A; font-size: 13px; margin: 0 0 24px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; margin: 8px 0; }
th, td { border: 1px solid #EDE7E1; padding: 8px; text-align: left; vertical-align: top; }
th { background: #FAF6F2; }
a { color: #C8643B; }
ul { padding-left: 20px; }
footer { margin-top: 48px; color: #8A817A; font-size: 12px; }
"""


def page(title: str, body: str, *, head: str = "", status_code: int = 200, noindex: bool = False) -> HTMLResponse:
    """제목과 본문 HTML로 한 장짜리 페이지를 만들어요. body는 이미 안전한 HTML이어야 해요."""
    robots = '<meta name="robots" content="noindex, nofollow">' if noindex else ""
    html = (
        "<!DOCTYPE html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)}</title>{robots}{head}<style>{_STYLE}</style></head>"
        f"<body><main>{body}<footer>올해 우리는, Rewind Us</footer></main></body></html>"
    )
    return HTMLResponse(html, status_code=status_code, headers={"Cache-Control": "public, max-age=300"})


def _document(name: str) -> str:
    return (_DIR / f"{name}.html").read_text(encoding="utf-8")


@router.get("/terms", response_class=HTMLResponse)
def terms() -> HTMLResponse:
    return page("이용약관, 올해 우리는", _document("terms"))


@router.get("/privacy", response_class=HTMLResponse)
def privacy() -> HTMLResponse:
    return page("개인정보 처리방침, 올해 우리는", _document("privacy"))


@router.get("/support", response_class=HTMLResponse)
def support() -> HTMLResponse:
    return page("고객 지원, 올해 우리는", _document("support"))


@router.get("/og-image.png")
def og_image() -> FileResponse:
    # 앱 시작 화면 그림을 1200x630에 얹은 것이에요. 바꿀 때는 파일만 갈아 끼우면 돼요.
    return FileResponse(_DIR / "og-image.png", media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
