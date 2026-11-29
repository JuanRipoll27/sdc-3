from rq import Worker
from dependencies import get_redis_connection

if __name__ == "__main__":
    Worker(["default"], connection=get_redis_connection()).work()
