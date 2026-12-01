from slowapi import Limiter
from slowapi.util import get_remote_address

# Key limits by client IP so one caller cannot overwhelm account endpoints.
limiter = Limiter(key_func=get_remote_address)
