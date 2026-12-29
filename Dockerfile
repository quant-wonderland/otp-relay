FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    OTP_BIND=0.0.0.0 \
    OTP_PORT=8787

WORKDIR /app
COPY server/otp_relay.py /app/otp_relay.py
RUN useradd --system --create-home --uid 10001 appuser
USER appuser
EXPOSE 8787
CMD ["python", "/app/otp_relay.py"]
