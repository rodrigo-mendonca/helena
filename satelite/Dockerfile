# Helena em um servidor, com microfone e caixa USB. Veja docs/outros-comodos.md
FROM python:3.11-slim-bookworm
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libportaudio2 alsa-utils && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --root-user-action=ignore "numpy<3" "sounddevice<1" "livekit<2" "av<19"
WORKDIR /app
COPY helena_sala.py webcam.py container.py ./
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8765
CMD ["python", "container.py"]
