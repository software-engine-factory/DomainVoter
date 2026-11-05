FROM python:3.12-slim
RUN pip install --no-cache-dir dnspython==2.7.0 aiohttp==3.10.10
WORKDIR /app
COPY fspipe.py ns_rules.json .
ENV FS_DATA=/data PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/app/fspipe.py"]
CMD ["status"]
