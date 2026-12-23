"""초대 링크 웹 쪽 (KAN-90).

    GET /.well-known/apple-app-site-association   아이폰이 /i/... 링크를 앱으로 열게 하는 파일
    GET /i/{invite_code}                           앱이 없는 친구가 보는 초대 안내 페이지

앱이 깔려 있으면 아이폰이 /i/... 링크를 바로 앱으로 열어서 이 페이지는 안 보여요(유니버설 링크).
앱이 없으면 버튼 하나(「앱 설치하고 방 들어가기」)만 있는 이 페이지가 열려요. 누르면 코드를 복사하고 App Store로 가요.
가입 마지막 단계에서 앱이 복사한 코드로 초대를 이어 받아요(1.1). 「초대 코드로 참여」에 코드를 넣어도 돼요.
APPLE_TEAM_ID가 비어 있으면 연결 파일은 404라서 링크는 늘 이 페이지로 열려요.
앱이 아이폰 전용이라 안드로이드에서 열면 설치 버튼 대신 「아직 아이폰만 돼요」 안내를 보여 줘요(KAN-132).
"""

from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.models import Profile, Room
from app.rooms import display_invite_code, normalize_invite_code
from app.web import page

router = APIRouter(include_in_schema=False)
SessionDep = Annotated[Session, Depends(get_session)]

BUNDLE_ID = "com.rewindus.ouryear"
INVITE_PATHS = "/i/*"


@router.get("/.well-known/apple-app-site-association")
def apple_app_site_association() -> JSONResponse:
    team_id = (get_settings().apple_team_id or "").strip()
    if not team_id:
        return JSONResponse({"detail": "not_configured"}, status_code=404)
    app_id = f"{team_id}.{BUNDLE_ID}"
    return JSONResponse({
        "applinks": {
            "apps": [],
            "details": [{
                "appIDs": [app_id],
                "components": [{"/": INVITE_PATHS}],
                # iOS 12 이하가 읽는 예전 이름이에요.
                "appID": app_id,
                "paths": [INVITE_PATHS],
            }],
        },
    })


@router.get("/i/{invite_code}", response_class=HTMLResponse)
def invite_page(invite_code: str, request: Request, session: SessionDep) -> HTMLResponse:
    code = normalize_invite_code(invite_code)
    room = session.scalar(select(Room).where(Room.invite_code == code)) if code else None
    if room is None:
        return page(
            "초대 코드를 찾을 수 없어요",
            "<h1>초대 코드를 찾을 수 없어요</h1><p>링크가 잘렸거나 방이 사라졌을 수 있어요. 친구에게 초대 코드를 다시 받아 주세요.</p>",
            status_code=404, noindex=True,
        )
    owner = session.get(Profile, room.created_by)
    who = escape(f"{owner.nickname}님이" if owner and owner.nickname else "친구가")
    shown = escape(display_invite_code(room.invite_code))
    store = escape(get_settings().app_store_url)
    copy_text = escape(f"올해 우리는 초대 코드 {display_invite_code(room.invite_code)}")
    open_app = escape(f"ouryear://invite/{room.invite_code}")
    base = (get_settings().public_base_url or str(request.base_url)).rstrip("/")
    head = (
        f'<meta property="og:title" content="{who} 초대했어요.">'
        f'<meta property="og:description" content="같은 날 찍은 사진을 모아 함께한 순간을 찾아봐요.">'
        '<meta property="og:site_name" content="올해 우리는">'
        f'<meta property="og:image" content="{escape(base)}/og-image.png">'
        '<meta property="og:type" content="website">'
        # 웹 페이지는 거의 안 보이게, 버튼 하나만 둬요(1.1). 앱이 있으면 유니버설 링크로 이 페이지 없이 앱이 열려요.
        '<style>main{min-height:70vh;display:flex;flex-direction:column;justify-content:center;text-align:center}'
        '.who{margin:0 0 20px;color:#8A817A}'
        '.cta{display:block;padding:18px;border-radius:14px;background:#C8643B;color:#fff;text-decoration:none;'
        'font-size:18px;font-weight:700}'
        '.open{display:block;margin-top:10px;padding:14px;border-radius:14px;border:1px solid #C8643B;color:#C8643B;'
        'text-decoration:none;font-size:16px;font-weight:600}'
        '.code{margin-top:14px;color:#8A817A;font-size:13px}</style>'
    )
    # 누르는 순간 초대 코드를 클립보드에 복사하고 App Store로 넘어가요. App Store는 링크 정보를 앱에 넘겨주지 않아서,
    # 앱이 가입 마지막 단계에서 클립보드의 초대 문구를 한 번 읽어 이 방으로 들어가요(app/src/invite/clipboardInvite.js).
    # 카카오톡 같은 앱 안 브라우저는 navigator.clipboard가 없을 수 있어서 execCommand 복사로 한 번 더 시도해요.
    if "android" in request.headers.get("user-agent", "").lower():
        # 설치 버튼을 눌러도 App Store가 열리지 않아요. 친구가 헤매지 않게 사실대로 알려요.
        body = (
            f'<p class="who">{who} 초대했어요.</p>'
            '<h1>올해 우리는 앱은 아직 아이폰만 돼요</h1>'
            '<p>안드로이드 버전은 준비 중이에요. 초대한 친구에게 아이폰 친구와 먼저 해 보라고 알려 주세요.</p>'
            f'<p class="code">초대 코드 {shown}</p>'
        )
        response = page("올해 우리는 초대", body, head=head, noindex=True)
        response.headers["Cache-Control"] = "no-store"
        return response
    body = (
        f'<p class="who">{who} 초대했어요.</p>'
        f'<a class="cta" id="install" href="{store}" data-copy="{copy_text}">앱 설치하고 방 들어가기</a>'
        # 이미 앱이 있는 친구용. 초대 주소가 유니버설 링크가 아닐 때(맥미니 주소, 카카오톡 안 브라우저)도 앱 스킴으로 바로 열어요.
        f'<a class="open" href="{open_app}">앱이 있으면 앱에서 열기</a>'
        f'<p class="code">초대 코드 {shown}</p>'
        "<script>(function(){var a=document.getElementById('install');"
        "function legacy(t){var x=document.createElement('textarea');x.value=t;x.setAttribute('readonly','');"
        "x.style.position='fixed';x.style.opacity='0';document.body.appendChild(x);x.select();x.setSelectionRange(0,999);"
        "try{document.execCommand('copy');}catch(e){}document.body.removeChild(x);}"
        "a.addEventListener('click',function(e){e.preventDefault();var t=a.dataset.copy,go=function(){location.href=a.href;};"
        "legacy(t);"
        "if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(go,go);}else{go();}"
        "});})();</script>"
    )
    response = page("올해 우리는 초대", body, head=head, noindex=True)
    response.headers["Cache-Control"] = "no-store"
    return response
