"""계정을 지우면 서버에 그 사람 데이터가 하나도 남지 않는지 확인해요(KAN-91).

표 이름을 손으로 적지 않고 app/models.py의 모든 표를 훑어요. 새 표를 만들면 아래 중 하나가 실패해서 알려 줘요.
- docs/data-deletion.md에 새 표가 없음                → 문서에 어떻게 지우는지 적어요.
- test_delete_me_leaves_nothing의 준비에 새 표가 비어 있음 → fill_every_table에서 그 표에도 데이터를 만들어요.
- 계정을 지운 뒤 새 표에 데이터가 남음                    → app/closing.py에 지우는 코드를 더해요.
등장인물은 conftest.py: 우경(방장), 민지(친구), 준호.
"""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import Base
from app.models import Photo
from tests.helpers import FAKE_PNG, JUNHO, join, onboard
from tests.test_candidates import analyzed, candidates, confirm, share_all
from tests.test_closing import register_phone
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photo_times import at, send
from tests.test_photos import upload

ROOT = Path(__file__).resolve().parents[2]
TABLES = {table.name: table for table in Base.metadata.sorted_tables}
PEOPLE = {"wookyung": WOOKYUNG, "minji": MINJI}


def dump(db_sessionmaker) -> dict[str, list[dict]]:
    """모든 표의 모든 줄."""
    with db_sessionmaker() as session:
        return {
            name: [dict(row) for row in session.execute(select(table)).mappings()] for name, table in TABLES.items()
        }


def links(table, *, skip_set_null: bool = False) -> list[tuple[list[str], str, list[str]]]:
    """표의 외래 키. ([내 칸], 가리키는 표, [그 표의 칸])"""
    return [
        (
            [element.parent.name for element in key.elements],
            key.referred_table.name,
            [element.column.name for element in key.elements],
        )
        for key in table.foreign_key_constraints
        if not (skip_set_null and key.ondelete == "SET NULL")
    ]


def rows_about(data, user_id: str) -> dict[str, list[dict]]:
    """user_id가 적힌 줄과, 외래 키로 그 줄에 딸린 줄. 예: 내 방 → 그 방의 후보 → 후보 사진"""
    found = {name: [row for row in rows if user_id in json.dumps(row, default=str)] for name, rows in data.items()}
    for _ in TABLES:  # 여러 다리 건너 딸린 줄까지 찾게 되풀이해요.
        for name, table in TABLES.items():
            for columns, parent, parent_columns in links(table):
                keys = {tuple(row[column] for column in parent_columns) for row in found[parent]}
                found[name] += [
                    row
                    for row in data[name]
                    if row not in found[name] and tuple(row[column] for column in columns) in keys
                ]
    return found


def dangling(data) -> list[str]:
    """가리키던 줄이 없어진 줄. 테스트 SQLite는 외래 키를 확인하지 않아서 직접 찾아요.

    on delete set null인 칸은 실제 DB(PostgreSQL)가 알아서 비우니 빼요(rooms.job_id, candidates.job_id).
    """
    broken = []
    for name, table in TABLES.items():
        for columns, parent, parent_columns in links(table, skip_set_null=True):
            keys = {tuple(row[column] for column in parent_columns) for row in data[parent]}
            for row in data[name]:
                value = tuple(row[column] for column in columns)
                if None not in value and value not in keys:
                    broken.append(f"{name}.{','.join(columns)} → {parent}")
    return broken


@pytest.fixture
def fill_every_table(client, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    """우경과 민지가 앱의 모든 기능을 써서, 두 사람 모두 모든 표에 데이터가 있게 해요. API로만 만들어요."""
    people = {WOOKYUNG: wookyung, MINJI: minji}

    # 방 1, 2: 각자 만든 방에서 회고 카드와 공유 링크까지
    for owner, friend in ((wookyung, minji), (minji, wookyung)):
        recap = client.post("/rooms", headers=owner).json()
        assert join(client, friend, recap).status_code == 200
        analyzed(client, recap, owner, friend)
        share_all(client, owner, recap)
        share_all(client, friend, recap)
        for item in candidates(client, owner, recap)["items"]:
            for headers in (owner, friend):
                assert confirm(client, headers, recap, item["candidate_id"], "same_moment").status_code == 200
        for headers in (owner, friend):
            assert client.post(f"/rooms/{recap['id']}/share-links", headers=headers).status_code in (200, 201)

    # 방 3: 찍은 시각 목록과, 올렸지만 아직 내지 않은 사진
    picking = client.post("/rooms", headers=minji).json()
    assert join(client, wookyung, picking).status_code == 200
    for headers in people.values():
        assert send(client, headers, picking, [at("05-03 19:00")]).status_code == 200
        assert upload(client, headers, picking, client_photo_id="IMG_PICKING").status_code == 201

    # 방 4, 5: 분석 뒤에 친구(준호)가 나가서 "친구가 나간 방" 표시가 남음
    junho = onboard(client, JUNHO, "준호")
    for headers in people.values():
        left = client.post("/rooms", headers=headers).json()
        assert join(client, junho, left).status_code == 200
        analyzed(client, left, headers, junho)
        assert client.post(f"/rooms/{left['id']}/leave", headers=junho).status_code == 200

    # 캡처(분석을 기다리는 중), 버킷리스트, 친구 제안, 우리 버킷리스트, 푸시 토큰
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    get_settings.cache_clear()
    for user_id, headers in people.items():
        shot = client.post(
            "/shots",
            headers=headers,
            data={"client_shot_id": "CAPTURE", "consent": "true", "captured_at": "2026-05-02T10:00:00+09:00"},
            files={"file": ("capture.png", FAKE_PNG, "image/png")},
        )
        assert shot.status_code == 201
        body = {"title": "같이 할 것", "shot_ids": [shot.json()["shot_id"]]}
        item = client.post("/bucket/items", headers=headers, json=body)
        assert item.status_code == 201
        friend_id = WOOKYUNG if user_id == MINJI else MINJI
        proposal = {"friend_id": friend_id, "item_ids": [item.json()["item_id"]]}
        assert client.post("/bucket/proposals", headers=headers, json=proposal).status_code == 201
        register_phone(client, headers, f"ExponentPushToken[{user_id}]")
    assert client.get("/bucket/friends", headers=wookyung).status_code == 200


@pytest.mark.parametrize("leaver", ["minji", "wookyung"])
def test_delete_me_leaves_nothing(client, request, fill_every_table, storage, auth_admin, db_sessionmaker, leaver):
    user_id = PEOPLE[leaver]
    friend_id = MINJI if user_id == WOOKYUNG else WOOKYUNG
    before = dump(db_sessionmaker)
    empty = sorted(name for name, rows in rows_about(before, user_id).items() if not rows)
    assert not empty, f"{empty} 표에 {leaver} 데이터가 없어요. fill_every_table에서 이 표에도 데이터를 만들어 주세요."
    assert dangling(before) == []
    assert any(user_id in path for path in storage.files)
    friend_files = {path for path in storage.files if friend_id in path}

    response = client.request("DELETE", "/me", headers=request.getfixturevalue(leaver))
    assert response.status_code == 200, response.json()

    after = dump(db_sessionmaker)
    left = {
        name: rows
        for name, all_rows in after.items()
        if (rows := [row for row in all_rows if user_id in json.dumps(row, default=str)])
    }
    assert not left, f"{sorted(left)} 표에 지운 사람의 데이터가 남았어요. app/closing.py에 지우는 코드를 더해 주세요."
    assert dangling(after) == []  # 사진, 캡처 같은 부모 줄만 지우고 딸린 줄을 남기지 않았는지
    assert [path for path in storage.files if user_id in path] == []
    assert auth_admin.deleted == [user_id]

    # 친구의 것은 그대로예요. DB에 적힌 사진과 저장소의 파일도 서로 맞아요.
    assert friend_files <= set(storage.files)
    with db_sessionmaker() as session:
        assert all(path in storage.files for path in session.scalars(select(Photo.storage_path)))


def test_everyone_leaving_empties_every_table(
    client, fill_every_table, wookyung, minji, storage, auth_admin, db_sessionmaker
):
    """모두 탈퇴하면 표와 저장소가 모두 비어요. 사용자 ID가 없는 줄(방, 작업, 후보)까지 확인해요."""
    for headers in (wookyung, minji, onboard(client, JUNHO, "준호")):
        assert client.request("DELETE", "/me", headers=headers).status_code == 200

    assert {name: len(rows) for name, rows in dump(db_sessionmaker).items() if rows} == {}
    assert storage.files == {}


def test_every_table_is_in_models_and_document():
    sql = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "server/migrations").glob("*.sql"))
    in_sql = set(re.findall(r"create table (?:if not exists )?(?:public\.)?(\w+)", sql, flags=re.IGNORECASE))
    assert in_sql == set(TABLES), "migrations의 표와 app/models.py의 표가 달라요."

    document = (ROOT / "docs/data-deletion.md").read_text(encoding="utf-8")
    in_document = set(re.findall(r"^\| `(\w+)` \|", document, flags=re.MULTILINE))
    assert in_document == set(TABLES), "docs/data-deletion.md의 표 목록을 맞춰 주세요."
