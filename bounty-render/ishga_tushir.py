#!/usr/bin/env python3
"""Kompyuterda bitta buyruq bilan ishga tushirish: python3 ishga_tushir.py
Birinchi marta bot tokenini so'raydi va .env.local ga yozadi (faqat shu kompyuterda qoladi).
Tokenni almashtirish: python3 ishga_tushir.py --token"""
import getpass, json, os, secrets, shutil, subprocess, sys, urllib.error, urllib.request, venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV, VENV = ROOT / ".env.local", ROOT / "venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
API = os.environ.get("BOT_API", "https://api.telegram.org")


def load():
    if not ENV.exists():
        return {}
    return dict(x.split("=", 1) for x in ENV.read_text().splitlines() if "=" in x and not x.startswith("#"))


def username(token):
    try:
        with urllib.request.urlopen(f"{API}/bot{token}/getMe", timeout=15) as r:
            return json.load(r)["result"]["username"]
    except urllib.error.HTTPError:
        print("Token noto'g'ri. Uni BotFather'dan to'liq nusxalang.")
    except Exception:
        print("Telegramga ulanib bo'lmadi. Internetni tekshiring.")


def ask():
    while True:
        token = getpass.getpass("Bot tokeni (yozganda ko'rinmaydi, botsiz davom etish uchun Enter): ").strip()
        if not token:
            return "", ""
        name = username(token)
        if name:
            print(f"Bot topildi: @{name}")
            return token, name


def main():
    os.chdir(ROOT)
    conf = load()
    if "BOT_TOKEN" not in conf or "--token" in sys.argv:
        token, name = ask()
        conf = {"DEBUG": "1", "SECRET_KEY": conf.get("SECRET_KEY") or secrets.token_urlsafe(50),
                "FIELD_KEY": conf.get("FIELD_KEY") or secrets.token_urlsafe(32), "BOT_TOKEN": token, "BOT_USERNAME": name}
        ENV.touch(mode=0o600)
        ENV.write_text("".join(f"{k}={v}\n" for k, v in conf.items()))
    if not PY.exists():
        print("Kutubxonalar o'rnatilmoqda, bir necha daqiqa kuting...")
        try:
            venv.create(VENV, with_pip=True)
        except (subprocess.CalledProcessError, OSError):
            shutil.rmtree(VENV, ignore_errors=True)
            sys.exit("venv yaratilmadi. Kali yoki Ubuntu'da: sudo apt install python3-venv, keyin qaytadan ishga tushiring.")
    subprocess.run([PY, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)
    run = lambda *a: subprocess.run([PY, "manage.py", *a], check=True)
    run("migrate", "-v0")
    run("createcachetable")
    bot = subprocess.Popen([PY, "manage.py", "bot"]) if conf["BOT_TOKEN"] else None
    print("\nSayt: http://localhost:8000   To'xtatish: Ctrl+C\nEmail kodlari shu oynada chiqadi.\n")
    try:
        subprocess.run([PY, "manage.py", "runserver", "8000"])
    except KeyboardInterrupt:
        pass
    finally:
        if bot:
            bot.terminate()


if __name__ == "__main__":
    main()
