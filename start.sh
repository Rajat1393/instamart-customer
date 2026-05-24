#!/bin/bash
set -e
flask create-tables
exec gunicorn wsgi_customer:app \
  --workers 2 \
  --bind "0.0.0.0:${PORT:-8080}" \
  --timeout 60 \
  --access-logfile -
