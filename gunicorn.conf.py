import os

# Render Free Web Service configuration (512 MB RAM limit)
bind = f"0.0.0.0:{os.getenv('PORT', '10000')}"
workers = 1
threads = 2
timeout = 120
graceful_timeout = 30
keepalive = 5

# Avoid loading heavy modules in master before fork
preload_app = False

# Periodically recycle worker to release fragmented memory over long uptimes
max_requests = 200
max_requests_jitter = 20

accesslog = "-"
errorlog = "-"
loglevel = "info"
