#!/usr/bin/env bash
# Serverda bitta buyruq: bash serverga_ornat.sh
# Qayta ishga tushirsa bo'ladi: .env saqlanadi, sayt yangilanadi.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version >/dev/null 2>&1 || { echo "Docker topilmadi. O'rnating: https://docs.docker.com/engine/install/ubuntu/"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker ishlamayapti yoki ruxsat yo'q. sudo bash serverga_ornat.sh deb ko'ring."; exit 1; }
rnd() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
ask() { local v=""; while [ -z "$v" ]; do read -r -p "$1: " v; done; printf -v "$2" '%s' "$v"; }
hide() { local v=""; while [ -z "$v" ]; do read -r -s -p "$1 (ko'rinmaydi): " v; echo; done; case "$v" in *\'*) echo "Apostrof (') bo'lmasin"; exit 1;; esac; printf -v "$2" '%s' "$v"; }

if [ ! -f .env ]; then
  read -r -p "Domen [bug.shats.uz]: " D; D=${D:-bug.shats.uz}
  ask "Bot username (@ siz)" BU; BU=${BU#@}
  hide "Bot tokeni" BT
  echo "Email (kodlar shu orqali boradi). Gmail bo'lsa: smtp.gmail.com va ilova paroli."
  ask "SMTP server" EH; ask "SMTP login (email)" EU; hide "SMTP parol" EP
  hide "Cloudflare Tunnel tokeni" TT
  cat > .env.tmp <<X
SECRET_KEY=$(rnd 60)
FIELD_KEY=$(rnd 44)
ALLOWED_HOSTS=$D
CSRF_TRUSTED_ORIGINS=https://$D
SITE_DOMAIN=$D
BEHIND_PROXY=1
NUM_PROXIES=1
DB_NAME=shats
DB_USER=shats
DB_PASSWORD=$(rnd 32)
EMAIL_HOST='$EH'
EMAIL_PORT=587
EMAIL_USER='$EU'
EMAIL_PASSWORD='$EP'
EMAIL_FROM='SHATS <$EU>'
IDENTITY_KEEP_DAYS=30
BOT_TOKEN='$BT'
BOT_USERNAME=$BU
BOT_SECRET=$(rnd 40)
TUNNEL_TOKEN='$TT'
X
  mv .env.tmp .env
fi
grep -q '^CYBER_KEY=' .env || echo "CYBER_KEY=$(rnd 48)" >> .env  # SHATS CYBER bilan umumiy kalit
sed -i 's#^CYBER_URL=https://yangi\.shats\.uz$#CYBER_URL=https://cyber.shats.uz#' .env
grep -q '^SEO_SOCIAL=' .env || echo "SEO_SOCIAL=https://www.instagram.com/shats_ai/" >> .env
grep -q '^CYBER_URL=' .env || echo "CYBER_URL=https://cyber.shats.uz" >> .env
D=$(grep '^SITE_DOMAIN=' .env | cut -d= -f2)
mkdir -p backups
docker compose build web
docker compose --profile tunnel up -d
echo "Sayt tayyor bo'lishi kutilmoqda..."
for i in $(seq 60); do
  docker compose exec -T web python -c "import urllib.request as u;u.urlopen(u.Request('http://127.0.0.1:8000/',headers={'Host':'$D','X-Forwarded-Proto':'https'}))" >/dev/null 2>&1 && break
  [ "$i" = 60 ] && { echo "Sayt ishga tushmadi:"; docker compose logs --tail 40 web; exit 1; }
  sleep 2
done
if ! docker compose exec -T web python manage.py shell -c "from accounts.models import User;import sys;sys.exit(not User.objects.filter(is_superuser=True).exists())" >/dev/null 2>&1; then
  echo "Administrator hisobini yarating (parol kamida 12 belgi):"
  docker compose exec web python manage.py createsuperuser
fi
docker compose exec -T web python manage.py bot --webhook "https://$D" || echo "Bot ulanmadi. Token va username'ni .env da tekshirib, skriptni qayta ishga tushiring."
echo
echo "Tayyor: https://$D"
echo "MUHIM: .env dagi FIELD_KEY ni boshqa xavfsiz joyga ham yozib qo'ying. U yo'qolsa, pasport ma'lumotlari ochilmaydi."
