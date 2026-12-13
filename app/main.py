from fastapi import FastAPI, Depends, HTTPException, Query, status
from fastapi.responses import Response

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from redis.exceptions import RedisError

from rq.job import Job
from rq.exceptions import NoSuchJobError
from rq.serializers import JSONSerializer

from app.database import get_db
from app.models import Task
from app.schemas import TaskCreate, TaskUpdate, TaskRead
from app.queue import redis_connection, task_queue
from app.jobs import process_task


app = FastAPI(
    title="Task Management API",
    description="Containerized Task Management Platform",
    version="1.0.0"
)


# --------------------------------------------------
# Health Checks
# --------------------------------------------------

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
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable"
        )

    try:
        redis_connection.ping()
    except RedisError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis unavailable"
        )

    return {
        "status": "ready",
        "database": "connected",
        "redis": "connected"
    }


# --------------------------------------------------
# Application Information
# --------------------------------------------------

@app.get("/api/v1/info", tags=["Application"])
def application_info():
    return {
        "application": "Task Management API",
        "version": "1.0.0"
    }


# --------------------------------------------------
# Task CRUD
# --------------------------------------------------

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
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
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
            status_code=status.HTTP_404_NOT_FOUND,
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
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one field must be provided"
        )

    if changes.get("title", True) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Title cannot be null"
        )

    if changes.get("is_completed", True) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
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
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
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
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    try:
        db.delete(task)
        db.commit()

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete task"
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------
# Background Jobs
# --------------------------------------------------

@app.post(
    "/api/v1/tasks/{task_id}/process",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Background Jobs"]
)
def enqueue_task_processing(
    task_id: int,
    db: Session = Depends(get_db)
):
    task = db.get(Task, task_id)

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    try:
        job = task_queue.enqueue(process_task, task_id)

        return {
            "job_id": job.id,
            "task_id": task_id,
            "status": "queued",
            "queued": True
        }

    except RedisError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to enqueue background job"
        )


@app.get(
    "/api/v1/jobs/{job_id}",
    tags=["Background Jobs"]
)
def get_job_status(job_id: str):
    try:
        job = Job.fetch(
            job_id,
            connection=redis_connection,
            serializer=JSONSerializer
        )

        job_status = job.get_status(refresh=True)
        normalized_status = (
            job_status.value
            if hasattr(job_status, "value")
            else str(job_status)
        )

        response = {
            "job_id": job.id,
            "status": normalized_status
        }

        if normalized_status == "finished":
            response["result"] = job.result

        elif normalized_status == "failed":
            response["error"] = "Background job failed"

        return response

    except NoSuchJobError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found"
        )

    except RedisError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis unavailable"
        )
