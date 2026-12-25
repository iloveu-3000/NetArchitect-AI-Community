FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts --no-fund --no-audit
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY --from=web /web/dist frontend/dist
COPY planner planner
COPY designer designer
COPY enterprise enterprise
COPY examples/office-inventory.csv examples/campus.json examples/
COPY LICENSE ./
RUN mkdir -p /app/data && chown 10001:10001 /app/data
USER 10001:10001
EXPOSE 8060
CMD ["python","-m","uvicorn","enterprise.server:create_app","--factory","--host","0.0.0.0","--port","8060","--no-access-log"]
