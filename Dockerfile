FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    T550_HTTP_PORT=4535 \
    T550_BRAND_NAME="T550Stream Docker" \
    T550_MUSIC_ROOT="/var/lib/mpd/music"

RUN apt-get update -qq && \
    apt-get install -y --no-install-recommends \
      ca-certificates mpd mpc python3 python3-venv python3-pip alsa-utils tini && \
    rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/lemina-relax/static /var/lib/mpd/music /var/lib/mpd/playlists /var/lib/lemina-relax /etc/lemina-relax

COPY requirements.txt /opt/lemina-relax/requirements.txt
COPY app/*.py /opt/lemina-relax/
COPY app/static/ /opt/lemina-relax/static/
COPY scripts/docker-entrypoint.sh /usr/local/bin/t550stream-entrypoint.sh

RUN chmod +x /usr/local/bin/t550stream-entrypoint.sh /opt/lemina-relax/*.py && \
    python3 -m venv /opt/lemina-relax/venv && \
    /opt/lemina-relax/venv/bin/pip install --no-cache-dir -r /opt/lemina-relax/requirements.txt

EXPOSE 4535

VOLUME ["/var/lib/mpd/music", "/var/lib/lemina-relax", "/etc/lemina-relax"]

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/t550stream-entrypoint.sh"]
