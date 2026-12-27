# One customer's MQTT server, as an unprivileged container that writes nothing. Pin the base image by
# digest in production (the appliance's own Dockerfile says how).
ARG PYTHON_IMAGE=python:3.14.11-slim-trixie
FROM ${PYTHON_IMAGE}
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin plugin
COPY mqtt.py server.py ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8080
CMD ["python", "server.py"]
