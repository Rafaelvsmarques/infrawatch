FROM python:3.12-slim
WORKDIR /app
RUN addgroup --system app && adduser --system --ingroup app app && mkdir /data && chown app:app /data
COPY infrawatch ./infrawatch
USER app
EXPOSE 8080
CMD ["python", "-m", "infrawatch", "--host", "0.0.0.0", "--db", "/data/infrawatch.sqlite3"]
