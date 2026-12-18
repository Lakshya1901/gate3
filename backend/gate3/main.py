from functools import lru_cache

from .api import create_app, runtime

app = create_app(lru_cache(maxsize=1)(runtime))
