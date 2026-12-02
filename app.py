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


def tr_lower(text):
    return text.replace("İ", "i").replace("I", "ı").lower()


def clean_text(text):
    return " ".join(text.split())


# --- ÇANKAYA GENÇLİK SOFRASI ---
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
    return jsonify([
        get_cankaya_menu(),
    ])


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug, host='0.0.0.0', port=port, threaded=True)
