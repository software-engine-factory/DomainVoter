FROM python:3.12-slim
WORKDIR /app
COPY cfcheck.py .
ENV CF_DATA=/data PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/app/cfcheck.py"]
CMD ["status"]
