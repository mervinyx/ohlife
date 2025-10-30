# OhLife 日记提醒服务

基于 Django 的邮件式日记应用，提供每日提醒、邮件回复写日记、历史记录查看等功能，并集成 Celery 定时任务。

## 本地开发

1. 创建虚拟环境并安装依赖：
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. 复制 `ohlife/env.example` 为 `ohlife/.env`，根据需要调整配置项。
3. 初始化数据库与静态资源：
   ```bash
   cd ohlife
   python manage.py migrate
   python manage.py createsuperuser  # 可选
   ```
4. 启动服务：
   ```bash
   python manage.py runserver
   celery -A ohlife worker --loglevel=INFO
   celery -A ohlife beat --loglevel=INFO
   ```

## Zeabur 部署

1. **环境变量**：在 Zeabur 仪表盘为 Web、Worker、Beat 服务配置以下变量（示例参考 `ohlife/env.example`）：
   - `DJANGO_SECRET_KEY`
   - `DJANGO_ALLOWED_HOSTS`、`DJANGO_CSRF_TRUSTED_ORIGINS`
   - `MAILGUN_*` 发信与 Webhook 配置
   - `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND`（建议接入 Zeabur Redis）
   - `DATABASE_URL`（建议使用 Zeabur PostgreSQL）
   - `DATABASE_SSL_REQUIRE=1`（PostgreSQL 建议开启）

2. **构建命令**：`pip install -r requirements.txt`。

3. **启动命令（Procfile 已提供）**：
   - `web`: `gunicorn ohlife.wsgi:application --bind 0.0.0.0:${PORT:-8000} --log-file -`
   - `worker`: `celery -A ohlife worker --loglevel=INFO`
   - `beat`: `celery -A ohlife beat --loglevel=INFO`

4. **部署后初始化**（通过 Zeabur “Run Command” 执行）：
   ```bash
   python manage.py migrate
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```

5. **Mailgun 集成**：在 Mailgun 控制台配置 Route，将用户回复转发到 `https://<your-domain>/mailgun/inbound/`；使用 `MAILGUN_WEBHOOK_SIGNING_KEY` 保障安全。

## 其他说明

- 生产环境启用 `CSRF_COOKIE_SECURE`、`SESSION_COOKIE_SECURE`、`SECURE_PROXY_SSL_HEADER` 等安全选项。
- Celery 任务默认为每日 21:00 触发，可通过 `DAILY_PROMPT_HOUR`、`DAILY_PROMPT_MINUTE` 调整。
- 若使用 SQLite 开发，`DATABASE_URL` 可留空，部署到 Zeabur 时需切换到 PostgreSQL。

