# A literal base keeps older Supervisors from substituting the non-Python base.
FROM ghcr.io/home-assistant/base-python:3.14-alpine3.24-2026.11.0

WORKDIR /opt/litra
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt ./
RUN apk add --no-cache libusb \
    && python3 -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt

COPY litra_bridge ./litra_bridge
COPY LICENSE ./LICENSE

LABEL io.hass.type="addon" \
    org.opencontainers.image.title="Logitech Litra USB" \
    org.opencontainers.image.description="Local USB-to-MQTT bridge for Home Assistant" \
    org.opencontainers.image.licenses="MIT"

CMD ["/command/with-contenv", "python3", "-m", "litra_bridge"]
