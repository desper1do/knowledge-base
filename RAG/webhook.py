from flask import Flask, request, jsonify
import subprocess
import threading
import hmac
import hashlib
import os
import requests

app = Flask(__name__)

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")
RAG_API_URL = os.getenv("RAG_API_URL", "http://localhost:8000")


def _verify_signature(body: bytes, signature: str) -> bool:
    if not WEBHOOK_SECRET:
        return True
    expected = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


def run_git_pull() -> bool:
    try:
        project_root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:" + env.get("PATH", "")
        result = subprocess.run(
            ["git", "pull"],
            capture_output=True,
            text=True,
            cwd=project_root,
            env=env,
            encoding="utf-8",
        )
        print(f"[GIT] {result.stdout}")
        if result.stderr:
            print(f"[GIT ERROR] {result.stderr}")
        return result.returncode == 0
    except Exception as e:
        print(f"[GIT ERROR] {e}")
        return False


def changed_files(commit_data: dict) -> list[str]:
    """Собирает список изменённых файлов из payload GitHub."""
    files = set()
    for commit in commit_data.get("commits", []):
        files.update(commit.get("added", []))
        files.update(commit.get("modified", []))
        files.update(commit.get("removed", []))
    return list(files)


def needs_service_restart(files: list[str]) -> bool:
    """True если изменились Python-файлы RAG (нужен рестарт процесса)."""
    return any(f.startswith("RAG/") and f.endswith(".py") for f in files)


def restart_rag_service() -> bool:
    try:
        sys_env = os.environ.copy()
        sys_env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:" + sys_env.get("PATH", "")
        result = subprocess.run(
            ["systemctl", "restart", "rag-bot.service"],
            capture_output=True, text=True, env=sys_env,
        )
        print(f"[RESTART] код возврата: {result.returncode}")
        if result.stderr:
            print(f"[RESTART] {result.stderr}")
        return result.returncode == 0
    except Exception as e:
        print(f"[RESTART ERROR] {e}")
        return False


def call_api_reload() -> bool:
    """Tells the running api.py to re-index from disk."""
    try:
        response = requests.post(f"{RAG_API_URL}/reload", timeout=15)
        data = response.json()
        print(f"[RELOAD] {data.get('message', data)}")
        return response.status_code == 200
    except Exception as e:
        print(f"[RELOAD ERROR] {e}")
        return False


def handle_update(files: list[str]):
    print("\n" + "=" * 60)
    print("[WEBHOOK] Начало обновления")
    print("=" * 60)

    print("[WEBHOOK] Шаг 1: git pull...")
    if not run_git_pull():
        print("[WEBHOOK] git pull failed")
        return

    has_md = any(f.endswith(".md") for f in files)

    if needs_service_restart(files):
        print("[WEBHOOK] Шаг 2: изменились .py файлы — рестарт сервисов...")
        restart_rag_service()
        if has_md:
            import time
            time.sleep(15)
            print("[WEBHOOK] Шаг 2б: также изменились .md файлы — переиндексация...")
            call_api_reload()
        # Рестарт самого webhook — systemd поднимет его заново с новым кодом
        sys_env2 = os.environ.copy()
        sys_env2["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:" + sys_env2.get("PATH", "")
        subprocess.Popen(["systemctl", "restart", "rag-webhook.service"], env=sys_env2)
    else:
        print("[WEBHOOK] Шаг 2: изменились только документы — переиндексация...")
        if not call_api_reload():
            print("[WEBHOOK] Переиндексация failed")
            return

    print("=" * 60)
    print("[WEBHOOK] Обновление завершено успешно")
    print("=" * 60 + "\n")


@app.route("/webhook", methods=["POST"])
def github_webhook():
    body = request.get_data()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not _verify_signature(body, signature):
        return jsonify({"status": "error", "message": "Invalid signature"}), 401

    try:
        data = request.get_json(force=True)

        if data.get("ref") == "refs/heads/main":
            pusher = data.get("pusher", {}).get("name", "unknown")
            files = changed_files(data)
            print(f"\n[WEBHOOK] Push в main от {pusher}, файлов: {len(files)}")
            thread = threading.Thread(target=handle_update, args=(files,), daemon=True)
            thread.start()
            return jsonify({"status": "ok", "message": "Обновление запущено"}), 200
        else:
            return jsonify({"status": "ignored", "message": f"Игнорируем {data.get('ref')}"}), 200

    except Exception as e:
        print(f"[WEBHOOK ERROR] {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "alive"}), 200


@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "service": "RAG Webhook Server",
        "endpoints": {
            "/webhook": "POST - GitHub webhook endpoint",
            "/health": "GET - Health check",
        },
    }), 200


if __name__ == "__main__":
    port = int(os.getenv("WEBHOOK_PORT", 5001))
    print(f"\n Webhook сервер запущен на порту {port}")
    print(f" Эндпоинт: http://0.0.0.0:{port}/webhook")
    print(f" Health check: http://0.0.0.0:{port}/health\n")
    app.run(host="0.0.0.0", port=port, debug=False)
