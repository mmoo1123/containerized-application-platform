
from fastapi import FastAPI, Depends, HTTPException, Query, status
from fastapi.responses import Response

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Task
from app.schemas import TaskCreate, TaskUpdate, TaskRead


app = FastAPI(
    title="Task Management API",
    description="Containerized Task Management Platform",
    version="1.0.0"
)


@app.get("/health/live", tags=["Health"])
def health_live():
    return {
        "status": "ok",
        "service": "task-management-api"
    }


@app.get("/health/ready", tags=["Health"])
def health_ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected"
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )


@app.get("/api/v1/info", tags=["Application"])
def application_info():
    return {
        "application": "Task Management API",
        "version": "1.0.0"
    }


@app.post(
    "/api/v1/tasks",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Tasks"]
)
def create_task(
    payload: TaskCreate,
    db: Session = Depends(get_db)
):

    try:
        task = Task(**payload.model_dump())

        db.add(task)
        db.commit()
        db.refresh(task)

        return task

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to create task"
        )


@app.get(
    "/api/v1/tasks",
    response_model=list[TaskRead],
    tags=["Tasks"]
)
def list_tasks(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db)
):

    statement = (
        select(Task)
        .order_by(Task.id.desc())
        .offset(skip)
        .limit(limit)
    )

    return db.scalars(statement).all()


@app.get(
    "/api/v1/tasks/{task_id}",
    response_model=TaskRead,
    tags=["Tasks"]
)
def get_task(
    task_id: int,
    db: Session = Depends(get_db)
):

    task = db.get(Task, task_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found"
        )

    return task


@app.patch(
    "/api/v1/tasks/{task_id}",
    response_model=TaskRead,
    tags=["Tasks"]
)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    db: Session = Depends(get_db)
):

    task = db.get(Task, task_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found"
        )

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided"
        )

    if changes.get("title", True) is None:
        raise HTTPException(
            status_code=422,
            detail="Title cannot be null"
        )

    if changes.get("is_completed", True) is None:
        raise HTTPException(
            status_code=422,
            detail="is_completed cannot be null"
        )

    try:
        for field, value in changes.items():
            setattr(task, field, value)

        db.commit()
        db.refresh(task)

        return task

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to update task"
        )


@app.delete(
    "/api/v1/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Tasks"]
)
def delete_task(
    task_id: int,
    db: Session = Depends(get_db)
):

    task = db.get(Task, task_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found"
        )

    try:
        db.delete(task)
        db.commit()

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to delete task"
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
