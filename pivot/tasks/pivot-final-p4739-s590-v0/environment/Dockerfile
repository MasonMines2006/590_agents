FROM python:3.12-slim-bookworm

# pytest is only for the verifier. No steam-property library is installed on purpose:
# arms A0-A2 must not be able to compute steam tables from code.
RUN python -m pip install --no-cache-dir pytest==9.1.1

WORKDIR /app
