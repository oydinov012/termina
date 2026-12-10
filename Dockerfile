FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Ilova root bo'lmagan foydalanuvchi nomidan ishlaydi
RUN groupadd --system --gid 1000 app && useradd --system --uid 1000 --gid app --home /app app

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY --chown=app:app src/ /app/
COPY --chmod=755 docker/entrypoint.sh /entrypoint.sh
RUN mkdir -p /app/staticfiles && chown app:app /app /app/staticfiles

USER app
EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
# Worker va thread soni src/gunicorn.conf.py da (.env dagi GUNICORN_WORKERS)
CMD ["gunicorn", "config.wsgi:application"]
