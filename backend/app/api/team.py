"""Local contributor roster used for task ownership and review planning."""

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import TeamMember
from app.database.session import get_db
from app.schemas import TeamMemberCreate, TeamMemberUpdate
from app.services import audit

router = APIRouter(prefix="/team", tags=["team"])
_GITHUB_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


def _serialize(member: TeamMember) -> dict:
    return {
        "id": member.id,
        "display_name": member.display_name,
        "github_username": member.github_username,
        "email": member.email,
        "role": member.role,
        "created_at": member.created_at.isoformat(),
        "updated_at": member.updated_at.isoformat(),
    }


def _clean_github_username(value: str | None) -> str | None:
    value = (value or "").strip().lstrip("@").lower()
    if not value:
        return None
    if not _GITHUB_LOGIN.fullmatch(value):
        raise HTTPException(status_code=400, detail="Enter a valid GitHub username.")
    return value


@router.get("/members")
def list_members(db: Session = Depends(get_db)) -> dict:
    members = db.execute(select(TeamMember).order_by(TeamMember.display_name.collate("NOCASE"))).scalars().all()
    return {"members": [_serialize(member) for member in members], "total": len(members)}


@router.post("/members", status_code=201)
def create_member(payload: TeamMemberCreate, db: Session = Depends(get_db)) -> dict:
    member = TeamMember(
        display_name=payload.display_name.strip(),
        github_username=_clean_github_username(payload.github_username),
        email=(payload.email or "").strip() or None,
        role=payload.role,
    )
    db.add(member)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That GitHub username is already in the team roster.") from exc
    db.refresh(member)
    audit.record(db, "team.member.add", f"Added {member.display_name} to the local team roster", details={"member_id": member.id, "role": member.role})
    return _serialize(member)


@router.patch("/members/{member_id}")
def update_member(member_id: int, payload: TeamMemberUpdate, db: Session = Depends(get_db)) -> dict:
    member = db.get(TeamMember, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Team member not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "display_name" in changes and changes["display_name"] is not None:
        changes["display_name"] = changes["display_name"].strip()
    if "github_username" in changes:
        changes["github_username"] = _clean_github_username(changes["github_username"])
    if "email" in changes:
        changes["email"] = (changes["email"] or "").strip() or None
    for key, value in changes.items():
        setattr(member, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That GitHub username is already in the team roster.") from exc
    db.refresh(member)
    audit.record(db, "team.member.update", f"Updated {member.display_name} in the local team roster", details={"member_id": member.id, "fields": sorted(changes)})
    return _serialize(member)


@router.delete("/members/{member_id}")
def delete_member(member_id: int, db: Session = Depends(get_db)) -> dict:
    member = db.get(TeamMember, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Team member not found.")
    name = member.display_name
    db.delete(member)
    db.commit()
    audit.record(db, "team.member.remove", f"Removed {name} from the local team roster")
    return {"removed": True}
