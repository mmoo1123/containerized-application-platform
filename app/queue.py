import os

from dotenv import load_dotenv
from redis import Redis
from rq import Queue
from rq.serializers import JSONSerializer

load_dotenv()

REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://127.0.0.1:6379/0",
)

redis_connection = Redis.from_url(
    REDIS_URL,
    socket_connect_timeout=2,
    socket_timeout=5,
)

task_queue = Queue(
    "default",
    connection=redis_connection,
    serializer=JSONSerializer,
    default_timeout=120,
)
