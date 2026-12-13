import time

from app.database import SessionLocal
from app.models import Task


def process_task(task_id: int) -> dict:
    with SessionLocal() as session:
        task = session.get(Task, task_id)

        if task is None:
            raise ValueError(f"Task with ID {task_id} was not found")

        task_title = task.title

    # Simulate background processing.
    time.sleep(3)

    return {
        "task_id": task_id,
        "title": task_title,
        "processed": True,
        "action": "notification_simulated",
    }
