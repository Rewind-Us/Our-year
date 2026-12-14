"""초대 링크 웹 쪽 (KAN-90).

    GET /.well-known/apple-app-site-association   아이폰이 /i/... 링크를 앱으로 열게 하는 파일
    GET /i/{invite_code}                           앱이 없는 친구가 보는 초대 안내 페이지

앱이 깔려 있으면 아이폰이 /i/... 링크를 바로 앱으로 열어서 이 페이지는 안 보여요(유니버설 링크).
앱이 없으면 이 페이지에서 코드를 복사하고 앱을 설치해요. 가입 마지막 단계에서 앱이 복사한 코드로 초대를 이어 받아요(1.1).
링크를 다시 누르거나 「초대 코드로 참여」에 코드를 넣어도 돼요.
APPLE_TEAM_ID가 비어 있으면 연결 파일은 404라서 링크는 늘 이 페이지로 열려요.
"""

from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends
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
def invite_page(invite_code: str, session: SessionDep) -> HTMLResponse:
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
    head = (
        f'<meta property="og:title" content="{who} 초대했어요.">'
        f'<meta property="og:description" content="같은 날 찍은 사진을 모아 함께한 순간을 찾아봐요.">'
        '<style>.code{margin:20px 0;padding:16px;border:1px solid #EDE7E1;border-radius:12px;text-align:center;'
        'font-size:26px;font-weight:700;letter-spacing:2px}'
        '.cta{display:block;margin:20px 0 8px;padding:14px;text-align:center;border-radius:12px;'
        'background:#C8643B;color:#fff;text-decoration:none;font-weight:600}</style>'
    )
    body = (
        f"<p class=\"meta\">올해 우리는</p><h1>{who} 초대했어요.</h1>"
        "<p>같은 날 찍은 사진을 모아 함께한 순간을 찾아봐요.</p>"
        f'<div class="code">{shown}</div>'
        # 코드를 복사해 두면 앱을 깔고 가입할 때 앱이 클립보드에서 초대를 이어 받아요(1.1, app/src/invite/clipboardInvite.js).
        f'<a class="cta" id="install" href="{store}" data-copy="올해 우리는 초대 코드 {shown}">코드 복사하고 앱 설치하기</a>'
        "<p>앱을 설치하고 가입하면 이 초대로 바로 이어져요. 안 되면 이 링크를 다시 누르거나, 「초대 코드로 참여」에 위 코드를 붙여 넣어 주세요.</p>"
        "<script>document.getElementById('install').addEventListener('click',function(e){"
        "var a=this;if(!navigator.clipboard){return;}e.preventDefault();"
        "navigator.clipboard.writeText(a.dataset.copy).catch(function(){}).finally(function(){location.href=a.href;});"
        "});</script>"
    )
    response = page("올해 우리는 초대", body, head=head, noindex=True)
    response.headers["Cache-Control"] = "no-store"
    return response
