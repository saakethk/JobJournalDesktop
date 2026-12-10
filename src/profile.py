""" For recording relevant metrics about a function """

from functools import wraps
import time

def profile(func):

    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            result = func(*args, **kwargs)
        finally:
            print(f"{func.__name__} ran in {time.perf_counter() - start}")
        return result

    return wrapper
