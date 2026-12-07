"""Projects & project files endpoints with strict user ownership checks."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.productivity import Project, ProjectFile
from app.models.user import User
from app.schemas.all import ProjectCreate, ProjectOut, ProjectUpdate


router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
async def list_projects(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Project).where(Project.user_id == user.id).order_by(Project.updated_at.desc())
        )
    ).scalars().all()
    return [ProjectOut.model_validate(p) for p in rows]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = Project(
        user_id=user.id,
        name=payload.name.strip(),
        description=payload.description,
        color=payload.color,
        context_summary=payload.context_summary,
    )
    db.add(proj)
    await db.commit()
    await db.refresh(proj)
    return ProjectOut.model_validate(proj)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = (
        await db.execute(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    ).scalar_one_or_none()
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(proj, k, v)
    await db.commit()
    await db.refresh(proj)
    return ProjectOut.model_validate(proj)


@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = (
        await db.execute(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    ).scalar_one_or_none()
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await db.delete(proj)
    await db.commit()
    return {"status": "deleted", "id": project_id}


@router.get("/{project_id}/files")
async def list_project_files(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(ProjectFile).where(
                ProjectFile.project_id == project_id, ProjectFile.user_id == user.id
            )
        )
    ).scalars().all()
    return [
        {
            "id": f.id,
            "filename": f.filename,
            "content_type": f.content_type,
            "size_bytes": f.size_bytes,
            "summary": f.summary,
            "created_at": f.created_at,
        }
        for f in rows
    ]
