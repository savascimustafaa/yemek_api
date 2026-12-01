from datetime import datetime, timedelta, timezone
import os
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from flask import Flask, jsonify
import requests
import urllib3

# Güvenlik uyarılarını kapatıyoruz
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
}

TR_TZ = timezone(timedelta(hours=3))

TURKISH_MONTHS = {
    1: "Ocak",
    2: "Şubat",
    3: "Mart",
    4: "Nisan",
    5: "Mayıs",
    6: "Haziran",
    7: "Temmuz",
    8: "Ağustos",
    9: "Eylül",
    10: "Ekim",
    11: "Kasım",
    12: "Aralık",
}


def get_turkey_now():
    return datetime.now(TR_TZ)


def get_current_date():
    return get_turkey_now().strftime('%d.%m.%Y')


def tr_lower(text):
    return text.replace("İ", "i").replace("I", "ı").lower()


def clean_text(text):
    return " ".join(text.split())


def parse_abb_menu_html(html, now=None):
    if now is None:
        now = get_turkey_now()

    soup = BeautifulSoup(html, 'html.parser')
    today_iso = now.strftime('%Y-%m-%d')
    today_tr_label = f"{now.day} {TURKISH_MONTHS[now.month]}"
    meals = []

    # 1. Öncelik: Kara tahta (gs-tahta) bugünün tarihini gösteriyorsa doğrudan liste elemanlarını al
    tahta = soup.select_one('.gs-tahta')
    if tahta:
        time_tag = tahta.select_one('.gs-tahta-tarih time')
        tahta_date = time_tag.get('datetime', '').strip() if time_tag else ''
        if tahta_date == today_iso:
            for li in tahta.select('.gs-tahta-liste li'):
                item = clean_text(li.get_text(" ", strip=True))
                if item and item not in meals:
                    meals.append(item)

    # 2. Öncelik: Haftalık listede bugünün gün+ay etiketine ("1 Aralık" gibi) tam eşleşme
    if not meals:
        for li in soup.select('.hz-gs-hafta ol li'):
            gun_span = li.select_one('.hz-gs-gun')
            yemekler_span = li.select_one('.hz-gs-yemekler')
            if not gun_span or not yemekler_span:
                continue
            small_tag = gun_span.select_one('small')
            date_label = clean_text(small_tag.get_text(" ", strip=True)) if small_tag else clean_text(gun_span.get_text(" ", strip=True))
            if tr_lower(date_label) == tr_lower(today_tr_label):
                raw_text = yemekler_span.get_text(" ", strip=True)
                for part in raw_text.split('·'):
                    item = clean_text(part)
                    if item and item not in meals:
                        meals.append(item)
                break

    # 3. Yedek: Haftalık menüde bugünü işaretleyen satır (hz-gs-bugun sınıfı)
    if not meals and now.weekday() < 5:
        bugun_li = soup.select_one('.hz-gs-hafta li.hz-gs-bugun')
        if bugun_li:
            yemekler_span = bugun_li.select_one('.hz-gs-yemekler')
            if yemekler_span:
                raw_text = yemekler_span.get_text(" ", strip=True)
                for part in raw_text.split('·'):
                    item = clean_text(part)
                    if item and item not in meals:
                        meals.append(item)

    if not meals:
        if now.weekday() >= 5:
            meals = ["Hafta sonu veya tatil nedeniyle menü bulunamadı."]
        else:
            meals = ["Menü henüz girilmemiş."]

    return meals


# --- 1. ABB GENÇLİK SOFRASI ---
def get_abb_menu():
    try:
        url = 'https://sosyalhizmetler.ankara.bel.tr/hizmetler/genclik-sofralari'
        response = requests.get(url, headers=HEADERS, verify=False, timeout=25)
        if response.status_code != 200:
            print(
                f"ABB HTTP Hatası: status={response.status_code}, "
                f"server={response.headers.get('Server')}, "
                f"cf_mitigated={response.headers.get('cf-mitigated')}",
                flush=True,
            )
            response.raise_for_status()
        response.encoding = 'utf-8'

        now = get_turkey_now()
        meals = parse_abb_menu_html(response.text, now=now)

        return {
            "sourceName": "ABB Gençlik Sofrası",
            "date": now.strftime('%d.%m.%Y'),
            "meals": meals,
        }
    except Exception as e:
        print(f"ABB Menü Hatası: {type(e).__name__}: {e}", flush=True)
        return {
            "sourceName": "ABB Gençlik Sofrası",
            "date": get_current_date(),
            "meals": ["Bağlantı hatası."],
        }


# --- 2. ÇANKAYA GENÇLİK SOFRASI ---
def get_cankaya_menu():
    try:
        url = 'https://www.cankaya.bel.tr/sayfalar/menulerimiz'
        response = requests.get(url, headers=HEADERS, verify=False, timeout=25)
        response.raise_for_status()
        response.encoding = 'utf-8'

        soup = BeautifulSoup(response.text, 'html.parser')
        link = None
        fallback_link = None
        image_exts = ('.jpg', '.jpeg', '.png', '.webp')

        for a in soup.find_all('a', href=True):
            text = tr_lower(clean_text(a.get_text(" ", strip=True)))
            if "gençlik sofrası" in text or "genclik sofrasi" in text:
                full_url = urljoin(url, a['href'].strip())
                if full_url.lower().split('?')[0].endswith(image_exts):
                    link = full_url
                    break
                if fallback_link is None:
                    fallback_link = full_url

        final_link = link or fallback_link
        return {
            "sourceName": "Çankaya Gençlik Sofrası",
            "date": "Haftalık Görsel",
            "meals": [final_link] if final_link else ["Link bulunamadı."],
        }
    except Exception as e:
        print(f"Çankaya Menü Hatası: {type(e).__name__}: {e}", flush=True)
        return {
            "sourceName": "Çankaya Gençlik Sofrası",
            "date": "Haftalık Görsel",
            "meals": ["Bağlantı hatası."],
        }


# --- API UÇ NOKTALARI ---
@app.route('/')
def index():
    return jsonify({
        "status": "ok",
        "endpoints": ["/api/menus"],
    })


@app.route('/api/menus')
def get_menus():
    results = [
        get_abb_menu(),
        get_cankaya_menu(),
    ]
    return jsonify(results)


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    # Threading eklemek çoklu isteklerde uygulamanın kilitlenmesini engeller
    app.run(debug=True, host='0.0.0.0', port=port, threaded=True)
